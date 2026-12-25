#!/usr/bin/env bash
set -euo pipefail
WS="/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4"
BLD="/home/edward/moto-x4-build/rootfs-qcom-builder"

cat > "$BLD/tmp/bench_cpufreq.c" << 'EOF'
#define _GNU_SOURCE
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>

static double bench_cpu(int cpu, uint64_t loops) {
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    sched_setaffinity(0, sizeof(set), &set);
    /* Warmup 20M loops so schedutil / OSM ramps PLL immediately */
    uint64_t warm = 20000000ULL;
    __asm__ volatile(
        "1: subs %0, %0, #1\n\t"
        "   b.ne 1b\n\t"
        : "+r"(warm) :: "cc"
    );
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    __asm__ volatile(
        "1: subs %0, %0, #1\n\t"
        "   b.ne 1b\n\t"
        : "+r"(loops) :: "cc"
    );
    clock_gettime(CLOCK_MONOTONIC, &t1);
    return (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9;
}

int main(void) {
    for (int cpu = 0; cpu < 8; cpu += 4) {
        double dt = bench_cpu(cpu, 200000000ULL);
        printf("CPU%d: 200M subs in %.4f s -> measured clock = %.1f MHz\n",
               cpu, dt, 200.0 / dt);
    }
    return 0;
}
EOF
chroot "$BLD" cc -O2 /tmp/bench_cpufreq.c -o /tmp/bench_cpufreq
cp -f "$BLD/tmp/bench_cpufreq" "$WS/build/bench_cpufreq"
ls -lh "$WS/build/bench_cpufreq"
