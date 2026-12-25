#!/usr/bin/env python3
import re

DTS_PATH = "/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/device-dump/downstream-payton.dts"
with open(DTS_PATH, "r", errors="replace") as f:
    dts = f.read()

for addr in ("179c8000", "179c4000"):
    idx = dts.find(f"cprh-ctrl@{addr}")
    end = dts.find("\n\t\t};", idx)
    block = dts[idx:end + 5]
    print(f"================ cprh-ctrl@{addr} ================")
    for line in block.splitlines():
        s = line.strip()
        if any(k in s for k in [
            "regulator-name", "cpr-fuse-", "cpr-ro-sel", "cpr-init-voltage",
            "cpr-quot", "cpr-speed-bin", "cpr-fusing-rev", "reference-voltage",
            "ceiling-voltage", "floor-voltage", "closed-loop-voltage",
            "open-loop-voltage", "max-freq", "corner-fmax", "sensor",
            "bypass", "thread", "controller-id", "count-", "step-quot"
        ]):
            print(" ", s)
