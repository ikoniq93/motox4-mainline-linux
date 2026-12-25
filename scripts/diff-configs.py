pmos = set(l.strip() for l in open("/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/build/pmos_sdm660.config") if l.startswith("CONFIG_"))
ours = set(l.strip() for l in open("/home/edward/moto-x4-build/linux/.config") if l.startswith("CONFIG_"))
print("=== In pmos_sdm660.config but NOT in ours ===")
for l in sorted(pmos - ours):
    if not any(k in l for k in ["CLANG", "LLVM", "LLD", "CC_", "AS_IS", "CFI", "LTO", "PAHOLE"]):
        print(" +", l)
