#!/usr/bin/env bash
set -euo pipefail
WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BLD="/home/edward/moto-x4-build/rootfs-qcom-builder"

cat > "$BLD/tmp/probe_osm.c" << 'EOF'
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

static double bench_cpu(int cpu) {
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    sched_setaffinity(0, sizeof(set), &set);
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    uint64_t loops = 200000000ULL;
    __asm__ volatile(
        "1: subs %0, %0, #1\n\t"
        "   b.ne 1b\n\t"
        : "+r"(loops) :: "cc"
    );
    clock_gettime(CLOCK_MONOTONIC, &t1);
    return (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9;
}

int main(void) {
    double t0 = bench_cpu(0);
    double t4 = bench_cpu(4);
    printf("CPU0 (perf cluster 0x100): 200M subs in %.4f s (~%.1f MHz @ 1 ipc)\n", t0, 200.0 / t0);
    printf("CPU4 (pwr  cluster 0x000): 200M subs in %.4f s (~%.1f MHz @ 1 ipc)\n", t4, 200.0 / t4);
    int fd = open("/dev/mem", O_RDONLY | O_SYNC);
    if (fd < 0) { perror("/dev/mem"); return 0; }
    uint32_t addrs[] = { 0x179c0000, 0x179c1000, 0x179c2000, 0x17916000, 0x17816000, 0x179c4000, 0x179c8000 };
    const char *names[] = { "OSM_0x179c0000", "OSM_0x179c1000", "OSM_0x179c2000", "PWRCL_PLL_0x17916000", "PERFCL_PLL_0x17816000", "CPRH_APC1_0x179c4000", "CPRH_APC0_0x179c8000" };
    for (int i = 0; i < 7; i++) {
        volatile uint32_t *p = mmap(NULL, 0x1000, PROT_READ, MAP_SHARED, fd, addrs[i]);
        if (p == MAP_FAILED) { perror(names[i]); continue; }
        printf("=== %s ===\n", names[i]);
        printf("  +0x000: %08x %08x %08x %08x\n", p[0], p[1], p[2], p[3]);
        printf("  +0x110: %08x %08x %08x %08x\n", p[0x110/4], p[0x114/4], p[0x118/4], p[0x11c/4]);
        printf("  +0x150: %08x %08x %08x %08x\n", p[0x150/4], p[0x154/4], p[0x158/4], p[0x15c/4]);
        printf("  +0x700: %08x %08x %08x %08x\n", p[0x700/4], p[0x704/4], p[0x708/4], p[0x70c/4]);
        printf("  +0x920: %08x\n", p[0x920/4]);
        munmap((void *)p, 0x1000);
    }
    close(fd);
    return 0;
}
EOF
chroot "$BLD" cc -O2 /tmp/probe_osm.c -o /tmp/probe_osm
cp -f "$BLD/tmp/probe_osm" "$WS/build/probe_osm"
