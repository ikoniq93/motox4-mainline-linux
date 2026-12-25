import subprocess

vmlinux = "/home/edward/moto-x4-build/linux/vmlinux"
nm = subprocess.check_output(["aarch64-linux-gnu-nm", vmlinux]).decode()
for line in nm.splitlines():
    parts = line.split()
    if len(parts) == 3 and parts[2] == "__switch_to":
        addr = int(parts[0], 16)
        pc = addr + 0x100
        print(f"__switch_to = 0x{addr:x}, +0x100 = 0x{pc:x}")
        print("=== addr2line ===")
        print(subprocess.check_output(["aarch64-linux-gnu-addr2line", "-f", "-i", "-e", vmlinux, hex(pc)]).decode())
        print("=== objdump ===")
        print(subprocess.check_output([
            "aarch64-linux-gnu-objdump", "-d",
            f"--start-address={hex(addr)}",
            f"--stop-address={hex(addr + 0x208)}",
            vmlinux
        ]).decode())
        break
