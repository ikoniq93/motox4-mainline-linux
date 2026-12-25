import subprocess, struct

pe = open("/tmp/LinuxLoader.efi", "rb").read()
text = pe[0x1000:0x99000]

def find_refs(s):
    off = pe.find(s)
    print(f"=== Refs to {s!r} (VMA 0x{off:x}) ===")
    page = off & ~0xfff
    poff = off & 0xfff
    for i in range(0, len(text) - 8, 4):
        pc = 0x1000 + i
        insn, insn2 = struct.unpack("<II", text[i:i+8])
        if (insn & 0x9f000000) == 0x90000000: # ADRP
            immlo = (insn >> 29) & 3
            immhi = (insn >> 5) & 0x7ffff
            imm = (immhi << 2) | immlo
            if imm & (1 << 20): imm -= (1 << 21)
            target_page = (pc & ~0xfff) + (imm << 12)
            if target_page == page:
                # check ADD
                if (insn2 & 0xffc00000) == 0x91000000:
                    add_imm = (insn2 >> 10) & 0xfff
                    if add_imm == poff:
                        print(f"  HIT at PC 0x{pc:x}")
                        out = subprocess.check_output(
                            ["aarch64-linux-gnu-objdump", "-d",
                             f"--start-address={hex(max(0x1000, pc-0x80))}",
                             f"--stop-address={hex(pc+0x120)}",
                             "/tmp/LinuxLoader.efi"]).decode()
                        print(out)

find_refs(b"Kernel Load Address: 0x%x")
find_refs(b"Dtb header can get corrupted")
