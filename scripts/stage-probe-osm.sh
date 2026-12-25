cat > /tmp/probe_osm.c << 'EOF'
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <sched.h>

static double bench_cpu(int cpu) {
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    sched_setaffinity(0, sizeof(set), &set);
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    volatile uint64_t n = 100000000ULL;
    while (n--) __asm__ volatile("" ::: "memory");
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double dt = (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9;
    return dt;
}

int main(void) {
    printf("CPU0 (perf cluster 0x100) 100M loop: %.4f s\n", bench_cpu(0));
    printf("CPU4 (pwr  cluster 0x000) 100M loop: %.4f s\n", bench_cpu(4));
    int fd = open("/dev/mem", O_RDONLY | O_SYNC);
    if (fd < 0) { perror("/dev/mem"); return 0; }
    uint32_t addrs[] = { 0x179c0000, 0x179c2000, 0x17916000, 0x17816000, 0x179c4000, 0x179c8000 };
    const char *names[] = { "OSM_DOM0 (0x179c0000)", "OSM_DOM1 (0x179c2000)", "PWRCL_PLL (0x17916000)", "PERFCL_PLL (0x17816000)", "CPRH_APC1 (0x179c4000)", "CPRH_APC0 (0x179c8000)" };
    for (int i = 0; i < 6; i++) {
        volatile uint32_t *p = mmap(NULL, 0x1000, PROT_READ, MAP_SHARED, fd, addrs[i]);
        if (p == MAP_FAILED) { perror(names[i]); continue; }
        printf("=== %s ===\n", names[i]);
        printf("  +0x000: %08x %08x %08x %08x\n", p[0], p[1], p[2], p[3]);
        printf("  +0x110: %08x %08x %08x %08x\n", p[0x110/4], p[0x114/4], p[0x118/4], p[0x11c/4]);
        printf("  +0x920: %08x\n", p[0x920/4]);
        munmap((void *)p, 0x1000);
    }
    close(fd);
    return 0;
}
EOF