import subprocess

data = open("/tmp/abl_fv.bin", "rb").read()
# Find PE32+ (MZ) inside UEFI FV containing "Ramdisk Load Address: 0x%x"
target = data.find(b"Ramdisk Load Address: 0x%x")
mz = data.rfind(b"MZ", 0, target)
print(f"LinuxLoader.efi PE at 0x{mz:x}, string at +0x{target - mz:x}")
pe = data[mz:]
open("/tmp/LinuxLoader.efi", "wb").write(pe)
