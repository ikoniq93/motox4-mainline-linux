// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * motox4-gnss.c - Native Qualcomm QRTR QMI LOC GNSS client & GeoClue NMEA server
 *
 * Drives the Hexagon MPSS / SDR660 GNSS engine directly over qrtr://0 using
 * libqmi-glib + libqrtr-glib within a single persistent QRTR socket session.
 *
 * Modes:
 *   motox4-gnss [--duration SEC] [--nmea]
 *     Run an interactive GNSS acquisition session, printing live satellite
 *     constellations (GPS, GLONASS, Galileo, BeiDou, SBAS), SNR (dB-Hz),
 *     optional NMEA-0183 sentences, and 3D position fixes.
 *
 *   motox4-gnss --serve [/var/run/gnss-share.sock]
 *     On-demand UNIX domain socket NMEA server compatible with GeoClue
 *     (gnss-share-geoclue): starts the hardware GNSS session when a client
 *     connects and stops it when the last client disconnects.
 */

#include <errno.h>
#include <fcntl.h>
#include <glib.h>
#include <glib-unix.h>
#include <grp.h>
#include <libqmi-glib.h>
#include <libqrtr-glib.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

#define SESSION_ID 1

typedef struct {
    GMainLoop *loop;
    QrtrBus *bus;
    QmiDevice *device;
    QmiClientLoc *loc;
    bool running_session;
    bool show_nmea;
    bool show_coords;
    bool serve_mode;
    int duration_sec;
    const char *sock_path;
    int listen_fd;
    GList *client_fds;
    guint ind_pos_id;
    guint ind_sv_id;
    guint ind_nmea_id;
} AppCtx;

static const char *system_name(QmiLocSystem sys)
{
    switch (sys) {
    case QMI_LOC_SYSTEM_GPS:     return "GPS";
    case QMI_LOC_SYSTEM_GALILEO: return "GAL";
    case QMI_LOC_SYSTEM_SBAS:    return "SBAS";
    case QMI_LOC_SYSTEM_COMPASS: return "BDS";
    case QMI_LOC_SYSTEM_GLONASS: return "GLO";
    default:                     return "GNSS";
    }
}

static void broadcast_nmea(AppCtx *ctx, const char *nmea)
{
    if (!ctx->serve_mode || !nmea)
        return;

    size_t len = strlen(nmea);
    GList *l = ctx->client_fds;
    while (l) {
        GList *next = l->next;
        int cfd = GPOINTER_TO_INT(l->data);
        ssize_t w = send(cfd, nmea, len, MSG_NOSIGNAL);
        if (w < 0 && errno != EAGAIN && errno != EWOULDBLOCK) {
            close(cfd);
            ctx->client_fds = g_list_delete_link(ctx->client_fds, l);
        }
        l = next;
    }
}

static void stop_loc_session(AppCtx *ctx);

static void on_nmea_ind(QmiClientLoc *client,
                        QmiIndicationLocNmeaOutput *output,
                        gpointer user_data)
{
    AppCtx *ctx = user_data;
    const gchar *nmea = NULL;
    (void)client;

    if (!qmi_indication_loc_nmea_output_get_nmea_string(output, &nmea, NULL) || !nmea)
        return;

    if (ctx->show_nmea && !ctx->serve_mode) {
        fputs(nmea, stdout);
        if (nmea[0] && nmea[strlen(nmea) - 1] != '\n')
            fputc('\n', stdout);
        fflush(stdout);
    }

    if (ctx->serve_mode) {
        broadcast_nmea(ctx, nmea);
        if (ctx->client_fds == NULL && ctx->running_session)
            stop_loc_session(ctx);
    }
}

static void on_sv_info_ind(QmiClientLoc *client,
                           QmiIndicationLocGnssSvInfoOutput *output,
                           gpointer user_data)
{
    AppCtx *ctx = user_data;
    GArray *list = NULL;
    (void)client;

    if (ctx->serve_mode)
        return;

    if (!qmi_indication_loc_gnss_sv_info_output_get_list(output, &list, NULL) || !list)
        return;

    guint tracked = 0;
    for (guint i = 0; i < list->len; i++) {
        QmiIndicationLocGnssSvInfoOutputListElement *el =
            &g_array_index(list, QmiIndicationLocGnssSvInfoOutputListElement, i);
        if (el->signal_to_noise_ratio_bhz > 0.0f)
            tracked++;
    }

    printf("[SV] visible=%u with_snr=%u:", list->len, tracked);
    for (guint i = 0; i < list->len; i++) {
        QmiIndicationLocGnssSvInfoOutputListElement *el =
            &g_array_index(list, QmiIndicationLocGnssSvInfoOutputListElement, i);
        if (el->signal_to_noise_ratio_bhz > 0.0f || list->len <= 12) {
            printf(" %s#%u(%.1fdB)",
                   system_name(el->system),
                   el->gnss_satellite_id,
                   el->signal_to_noise_ratio_bhz);
        }
    }
    printf("\n");
    fflush(stdout);
}

static void on_position_ind(QmiClientLoc *client,
                            QmiIndicationLocPositionReportOutput *output,
                            gpointer user_data)
{
    AppCtx *ctx = user_data;
    QmiLocSessionStatus status = QMI_LOC_SESSION_STATUS_GENERAL_FAILURE;
    gdouble lat = 0.0, lon = 0.0;
    gfloat alt = 0.0f, unc = 0.0f;
    (void)client;

    if (ctx->serve_mode)
        return;

    qmi_indication_loc_position_report_output_get_session_status(output, &status, NULL);
    gboolean has_lat = qmi_indication_loc_position_report_output_get_latitude(output, &lat, NULL);
    gboolean has_lon = qmi_indication_loc_position_report_output_get_longitude(output, &lon, NULL);
    gboolean has_alt = qmi_indication_loc_position_report_output_get_altitude_from_sealevel(output, &alt, NULL);
    qmi_indication_loc_position_report_output_get_horizontal_uncertainty_circular(output, &unc, NULL);

    if (status == QMI_LOC_SESSION_STATUS_SUCCESS && has_lat && has_lon) {
        if (ctx->show_coords) {
            printf("[FIX] 3D LOCK lat=%.6f lon=%.6f alt=%.1fm unc=%.1fm\n",
                   lat, lon, has_alt ? alt : 0.0f, unc);
        } else {
            printf("[FIX] 3D LOCK achieved! alt=%.1fm horizontal_accuracy=%.1fm (pass --show-coords for lat/lon)\n",
                   has_alt ? alt : 0.0f, unc);
        }
    } else {
        printf("[POS] status=%d (%s)\n",
               (int)status,
               status == QMI_LOC_SESSION_STATUS_IN_PROGRESS ? "acquiring ephemeris" :
               status == QMI_LOC_SESSION_STATUS_SUCCESS ? "fix ready" : "status update");
    }
    fflush(stdout);
}

static void on_start_ready(GObject *source, GAsyncResult *res, gpointer user_data)
{
    AppCtx *ctx = user_data;
    GError *err = NULL;
    QmiMessageLocStartOutput *out =
        qmi_client_loc_start_finish(QMI_CLIENT_LOC(source), res, &err);
    if (!out || !qmi_message_loc_start_output_get_result(out, &err)) {
        fprintf(stderr, "motox4-gnss: loc start failed: %s\n",
                err ? err->message : "unknown");
        g_clear_error(&err);
        if (out)
            qmi_message_loc_start_output_unref(out);
        if (!ctx->serve_mode)
            g_main_loop_quit(ctx->loop);
        return;
    }
    qmi_message_loc_start_output_unref(out);
    ctx->running_session = true;
    if (!ctx->serve_mode) {
        printf("[GNSS] QMI LOC session started on qrtr://0 (1 Hz, GPS+GLO+GAL+BDS, NMEA enabled)\n");
        fflush(stdout);
    }
}

static void start_loc_session(AppCtx *ctx)
{
    if (!ctx->loc || ctx->running_session)
        return;

    QmiMessageLocStartInput *in = qmi_message_loc_start_input_new();
    qmi_message_loc_start_input_set_session_id(in, SESSION_ID, NULL);
    qmi_message_loc_start_input_set_fix_recurrence_type(
        in, QMI_LOC_FIX_RECURRENCE_TYPE_REQUEST_PERIODIC_FIXES, NULL);
    qmi_message_loc_start_input_set_intermediate_report_state(
        in, QMI_LOC_INTERMEDIATE_REPORT_STATE_ENABLE, NULL);
    qmi_message_loc_start_input_set_minimum_interval_between_position_reports(
        in, 1000, NULL);

    qmi_client_loc_start(ctx->loc, in, 10, NULL, on_start_ready, ctx);
    qmi_message_loc_start_input_unref(in);
}

static void on_stop_ready(GObject *source, GAsyncResult *res, gpointer user_data)
{
    AppCtx *ctx = user_data;
    QmiMessageLocStopOutput *out =
        qmi_client_loc_stop_finish(QMI_CLIENT_LOC(source), res, NULL);
    if (out)
        qmi_message_loc_stop_output_unref(out);
    ctx->running_session = false;
    if (!ctx->serve_mode)
        g_main_loop_quit(ctx->loop);
}

static void stop_loc_session(AppCtx *ctx)
{
    if (!ctx->loc || !ctx->running_session) {
        if (!ctx->serve_mode)
            g_main_loop_quit(ctx->loop);
        return;
    }
    QmiMessageLocStopInput *in = qmi_message_loc_stop_input_new();
    qmi_message_loc_stop_input_set_session_id(in, SESSION_ID, NULL);
    qmi_client_loc_stop(ctx->loc, in, 5, NULL, on_stop_ready, ctx);
    qmi_message_loc_stop_input_unref(in);
}

static gboolean on_accept_client(gint fd, GIOCondition cond, gpointer user_data)
{
    AppCtx *ctx = user_data;
    (void)cond;

    int cfd = accept(fd, NULL, NULL);
    if (cfd >= 0) {
        int flags = fcntl(cfd, F_GETFL, 0);
        if (flags >= 0)
            fcntl(cfd, F_SETFL, flags | O_NONBLOCK);
        ctx->client_fds = g_list_append(ctx->client_fds, GINT_TO_POINTER(cfd));
        if (!ctx->running_session)
            start_loc_session(ctx);
    }
    return G_SOURCE_CONTINUE;
}

static int setup_unix_server(AppCtx *ctx)
{
    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, ctx->sock_path, sizeof(addr.sun_path) - 1);

    unlink(ctx->sock_path);
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) {
        perror("socket(AF_UNIX)");
        return -1;
    }
    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("bind(AF_UNIX)");
        close(fd);
        return -1;
    }

    struct group *grp = getgrnam("geoclue");
    if (grp)
        (void)chown(ctx->sock_path, 0, grp->gr_gid);
    chmod(ctx->sock_path, 0660);

    if (listen(fd, 8) < 0) {
        perror("listen(AF_UNIX)");
        close(fd);
        return -1;
    }

    ctx->listen_fd = fd;
    g_unix_fd_add(fd, G_IO_IN, on_accept_client, ctx);
    printf("[GNSS] Serving NMEA on %s (on-demand QMI LOC qrtr://0)\n", ctx->sock_path);
    fflush(stdout);
    return 0;
}

static gboolean on_duration_timeout(gpointer user_data)
{
    AppCtx *ctx = user_data;
    stop_loc_session(ctx);
    return G_SOURCE_REMOVE;
}

static void on_reg_events_ready(GObject *source, GAsyncResult *res, gpointer user_data)
{
    AppCtx *ctx = user_data;
    GError *err = NULL;
    QmiMessageLocRegisterEventsOutput *out =
        qmi_client_loc_register_events_finish(QMI_CLIENT_LOC(source), res, &err);
    if (!out || !qmi_message_loc_register_events_output_get_result(out, &err)) {
        fprintf(stderr, "motox4-gnss: register_events warning: %s\n",
                err ? err->message : "unknown");
        g_clear_error(&err);
    }
    if (out)
        qmi_message_loc_register_events_output_unref(out);

    if (ctx->serve_mode) {
        if (setup_unix_server(ctx) < 0)
            g_main_loop_quit(ctx->loop);
    } else {
        start_loc_session(ctx);
        if (ctx->duration_sec > 0)
            g_timeout_add_seconds((guint)ctx->duration_sec, on_duration_timeout, ctx);
    }
}

static void on_set_nmea_ready(GObject *source, GAsyncResult *res, gpointer user_data)
{
    AppCtx *ctx = user_data;
    QmiMessageLocSetNmeaTypesOutput *out =
        qmi_client_loc_set_nmea_types_finish(QMI_CLIENT_LOC(source), res, NULL);
    if (out)
        qmi_message_loc_set_nmea_types_output_unref(out);

    QmiMessageLocRegisterEventsInput *reg = qmi_message_loc_register_events_input_new();
    qmi_message_loc_register_events_input_set_event_registration_mask(
        reg,
        QMI_LOC_EVENT_REGISTRATION_FLAG_POSITION_REPORT |
        QMI_LOC_EVENT_REGISTRATION_FLAG_GNSS_SATELLITE_INFO |
        QMI_LOC_EVENT_REGISTRATION_FLAG_NMEA,
        NULL);
    qmi_client_loc_register_events(ctx->loc, reg, 10, NULL, on_reg_events_ready, ctx);
    qmi_message_loc_register_events_input_unref(reg);
}

static void on_unlock_ready(GObject *source, GAsyncResult *res, gpointer user_data)
{
    AppCtx *ctx = user_data;
    QmiMessageLocSetEngineLockOutput *out =
        qmi_client_loc_set_engine_lock_finish(QMI_CLIENT_LOC(source), res, NULL);
    if (out)
        qmi_message_loc_set_engine_lock_output_unref(out);

    QmiMessageLocSetNmeaTypesInput *nmea_in = qmi_message_loc_set_nmea_types_input_new();
    qmi_message_loc_set_nmea_types_input_set_nmea_types(
        nmea_in, QMI_LOC_NMEA_TYPE_ALL, NULL);
    qmi_client_loc_set_nmea_types(ctx->loc, nmea_in, 10, NULL, on_set_nmea_ready, ctx);
    qmi_message_loc_set_nmea_types_input_unref(nmea_in);
}

static void on_alloc_loc_ready(GObject *source, GAsyncResult *res, gpointer user_data)
{
    AppCtx *ctx = user_data;
    GError *err = NULL;
    QmiClient *client =
        qmi_device_allocate_client_finish(QMI_DEVICE(source), res, &err);
    if (!client) {
        fprintf(stderr, "motox4-gnss: failed to allocate QMI LOC client: %s\n",
                err ? err->message : "unknown");
        g_clear_error(&err);
        g_main_loop_quit(ctx->loop);
        return;
    }

    ctx->loc = QMI_CLIENT_LOC(client);
    ctx->ind_pos_id = g_signal_connect(ctx->loc, "position-report",
                                       G_CALLBACK(on_position_ind), ctx);
    ctx->ind_sv_id = g_signal_connect(ctx->loc, "gnss-sv-info",
                                      G_CALLBACK(on_sv_info_ind), ctx);
    ctx->ind_nmea_id = g_signal_connect(ctx->loc, "nmea",
                                        G_CALLBACK(on_nmea_ind), ctx);

    QmiMessageLocSetEngineLockInput *lock_in = qmi_message_loc_set_engine_lock_input_new();
    qmi_message_loc_set_engine_lock_input_set_lock_type(
        lock_in, QMI_LOC_LOCK_TYPE_NONE, NULL);
    qmi_client_loc_set_engine_lock(ctx->loc, lock_in, 10, NULL, on_unlock_ready, ctx);
    qmi_message_loc_set_engine_lock_input_unref(lock_in);
}

static void on_device_open_ready(GObject *source, GAsyncResult *res, gpointer user_data)
{
    AppCtx *ctx = user_data;
    GError *err = NULL;
    if (!qmi_device_open_finish(QMI_DEVICE(source), res, &err)) {
        fprintf(stderr, "motox4-gnss: failed to open QMI device: %s\n",
                err ? err->message : "unknown");
        g_clear_error(&err);
        g_main_loop_quit(ctx->loop);
        return;
    }

    qmi_device_allocate_client(ctx->device, QMI_SERVICE_LOC, QMI_CID_NONE,
                               10, NULL, on_alloc_loc_ready, ctx);
}

static void on_device_new_ready(GObject *source, GAsyncResult *res, gpointer user_data)
{
    AppCtx *ctx = user_data;
    GError *err = NULL;
    (void)source;

    ctx->device = qmi_device_new_from_node_finish(res, &err);
    if (!ctx->device) {
        fprintf(stderr, "motox4-gnss: failed to create QMI device: %s\n",
                err ? err->message : "unknown");
        g_clear_error(&err);
        g_main_loop_quit(ctx->loop);
        return;
    }

    qmi_device_open(ctx->device, QMI_DEVICE_OPEN_FLAGS_NONE,
                    10, NULL, on_device_open_ready, ctx);
}

static void on_qrtr_bus_ready(GObject *source, GAsyncResult *res, gpointer user_data)
{
    AppCtx *ctx = user_data;
    GError *err = NULL;
    (void)source;

    ctx->bus = qrtr_bus_new_finish(res, &err);
    if (!ctx->bus) {
        fprintf(stderr, "motox4-gnss: failed to open QRTR bus: %s\n",
                err ? err->message : "unknown");
        g_clear_error(&err);
        g_main_loop_quit(ctx->loop);
        return;
    }

    QrtrNode *node = qrtr_bus_peek_node(ctx->bus, 0);
    if (!node) {
        fprintf(stderr, "motox4-gnss: QRTR node 0 (MPSS) not found\n");
        g_main_loop_quit(ctx->loop);
        return;
    }

    qmi_device_new_from_node(node, NULL, on_device_new_ready, ctx);
}

static gboolean on_sigint(gpointer user_data)
{
    AppCtx *ctx = user_data;
    if (ctx->serve_mode) {
        ctx->serve_mode = false;
        stop_loc_session(ctx);
    } else {
        stop_loc_session(ctx);
    }
    return G_SOURCE_REMOVE;
}

int main(int argc, char **argv)
{
    AppCtx ctx;
    memset(&ctx, 0, sizeof(ctx));
    ctx.listen_fd = -1;
    ctx.duration_sec = 20;
    ctx.sock_path = "/var/run/gnss-share.sock";

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--nmea") == 0) {
            ctx.show_nmea = true;
        } else if (strcmp(argv[i], "--show-coords") == 0) {
            ctx.show_coords = true;
        } else if (strcmp(argv[i], "--duration") == 0 && i + 1 < argc) {
            ctx.duration_sec = atoi(argv[++i]);
        } else if (strcmp(argv[i], "--serve") == 0) {
            ctx.serve_mode = true;
            if (i + 1 < argc && argv[i + 1][0] != '-')
                ctx.sock_path = argv[++i];
        } else if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {
            printf("Usage: %s [--duration SEC] [--nmea] [--show-coords] | [--serve [SOCK_PATH]]\n", argv[0]);
            return 0;
        }
    }

    ctx.loop = g_main_loop_new(NULL, FALSE);
    g_unix_signal_add(SIGINT, on_sigint, &ctx);
    g_unix_signal_add(SIGTERM, on_sigint, &ctx);

    qrtr_bus_new(2000, NULL, on_qrtr_bus_ready, &ctx);
    g_main_loop_run(ctx.loop);

    if (ctx.listen_fd >= 0) {
        close(ctx.listen_fd);
        unlink(ctx.sock_path);
    }
    for (GList *l = ctx.client_fds; l; l = l->next)
        close(GPOINTER_TO_INT(l->data));
    g_list_free(ctx.client_fds);

    if (ctx.loc && ctx.device)
        qmi_device_release_client(ctx.device, QMI_CLIENT(ctx.loc),
                                  QMI_DEVICE_RELEASE_CLIENT_FLAGS_RELEASE_CID,
                                  2, NULL, NULL, NULL);
    if (ctx.loc)
        g_object_unref(ctx.loc);
    if (ctx.device)
        g_object_unref(ctx.device);
    if (ctx.bus)
        g_object_unref(ctx.bus);
    g_main_loop_unref(ctx.loop);
    return 0;
}
