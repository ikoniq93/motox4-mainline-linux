#!/usr/bin/env python3
import re
import email

DTS_PATH = "/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/device-dump/downstream-payton.dts"
with open(DTS_PATH, "r", errors="replace") as f:
    dts = f.read()

for pattern in [
    r"[a-zA-Z0-9_,-]+@17812000\s*\{.*?\n\t\t\};",
    r"[a-zA-Z0-9_,-]+@17912000\s*\{.*?\n\t\t\};",
    r"[a-zA-Z0-9_,-]+@179c0000\s*\{.*?\n\t\};",
    r"[a-zA-Z0-9_,-]+@179c4000\s*\{.*?\n\t\};",
    r"[a-zA-Z0-9_,-]+@179c8000\s*\{.*?\n\t\};",
]:
    print("=========================================")
    for m in re.finditer(pattern, dts, re.S):
        txt = m.group(0)
        print(txt[:4500])
        if len(txt) > 4500:
            print("... [TRUNCATED, total len:", len(txt), "] ...")
            print(txt[-2500:])
