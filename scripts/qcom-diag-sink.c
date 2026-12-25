#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/rpmsg.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

static int open_mpss_ctrl(void) {
    DIR *d = opendir("/sys/class/rpmsg");
    if (!d) return -1;
    struct dirent *de;
    char linkbuf[512], path[128], devpath[64];
    while ((de = readdir(d)) != NULL) {
        if (strncmp(de->d_name, "rpmsg_ctrl", 10) != 0) continue;
        snprintf(path, sizeof(path), "/sys/class/rpmsg/%s", de->d_name);
        ssize_t n = readlink(path, linkbuf, sizeof(linkbuf) - 1);
        if (n <= 0) continue;
        linkbuf[n] = '\0';
        if (strstr(linkbuf, "4080000.remoteproc") != NULL) {
            snprintf(devpath, sizeof(devpath), "/dev/%s", de->d_name);
            closedir(d);
            return open(devpath, O_RDWR | O_CLOEXEC);
        }
    }
    closedir(d);
    return -1;
}

static int find_diag_ept_dev(char *out, size_t outsz) {
    DIR *d = opendir("/sys/class/rpmsg");
    if (!d) return -1;
    struct dirent *de;
    char namepath[160], buf[64];
    while ((de = readdir(d)) != NULL) {
        if (strncmp(de->d_name, "rpmsg", 5) != 0 || strncmp(de->d_name, "rpmsg_ctrl", 10) == 0)
            continue;
        snprintf(namepath, sizeof(namepath), "/sys/class/rpmsg/%s/name", de->d_name);
        int fd = open(namepath, O_RDONLY);
        if (fd < 0) continue;
        ssize_t n = read(fd, buf, sizeof(buf) - 1);
        close(fd);
        if (n > 0) {
            buf[n] = '\0';
            if (strncmp(buf, "DIAG_CMD", 8) == 0) {
                snprintf(out, outsz, "/dev/%s", de->d_name);
                closedir(d);
                return 0;
            }
        }
    }
    closedir(d);
    return -1;
}

int main(void) {
    unsigned char discard[16384];
    for (;;) {
        char eptdev[64] = {0};
        if (find_diag_ept_dev(eptdev, sizeof(eptdev)) < 0) {
            int cfd = open_mpss_ctrl();
            if (cfd >= 0) {
                struct rpmsg_endpoint_info ept;
                memset(&ept, 0, sizeof(ept));
                strncpy(ept.name, "DIAG_CMD", sizeof(ept.name) - 1);
                ept.src = RPMSG_ADDR_ANY;
                ept.dst = RPMSG_ADDR_ANY;
                ioctl(cfd, RPMSG_CREATE_EPT_IOCTL, &ept);
                close(cfd);
                usleep(200000);
                find_diag_ept_dev(eptdev, sizeof(eptdev));
            }
        }
        if (eptdev[0]) {
            int fd = open(eptdev, O_RDWR);
            if (fd >= 0) {
                fprintf(stderr, "[qcom-diag-sink] draining %s\n", eptdev);
                for (;;) {
                    ssize_t r = read(fd, discard, sizeof(discard));
                    if (r < 0) {
                        if (errno == EINTR || errno == EAGAIN) continue;
                        break;
                    }
                }
                close(fd);
            }
        }
        sleep(1);
    }
    return 0;
}
