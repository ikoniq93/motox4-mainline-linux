#!/usr/bin/env python3
import urllib.request
import gzip
import mailbox
import os
import re

OUT_DIR = "/home/edward/moto-x4-build/cprh-v16"
os.makedirs(OUT_DIR, exist_ok=True)
MBOX_GZ = os.path.join(OUT_DIR, "t.mbox.gz")
MBOX_PATH = os.path.join(OUT_DIR, "t.mbox")

url = "https://lore.kernel.org/all/20261219-cpr3-gfx-v16-68-34de6f321794@oss.qualcomm.com/t.mbox.gz"
print(f"Fetching {url} ...")
req = urllib.request.Request(url, headers={"User-Agent": "motox4-mainline-dev/1.0"})
with urllib.request.urlopen(req, timeout=60) as resp:
    data = resp.read()

with open(MBOX_GZ, "wb") as f:
    f.write(data)

raw_mbox = gzip.decompress(data)
with open(MBOX_PATH, "wb") as f:
    f.write(raw_mbox)

print(f"Saved {len(raw_mbox)} bytes to {MBOX_PATH}")

mb = mailbox.mbox(MBOX_PATH)
patches = {}
for idx, msg in enumerate(mb):
    subj = str(msg.get("Subject", "")).replace("\n", " ").replace("\r", "")
    subj = re.sub(r"\s+", " ", subj).strip()
    m = re.search(r"\[PATCH[^\]]*?\s+(\d+)/70\]\s*(.*)", subj)
    if m:
        num = int(m.group(1))
        title = m.group(2)
        # Keep only actual patch emails (not replies starting with Re:)
        if not subj.lower().startswith("re:"):
            patches[num] = (subj, msg.as_bytes())

print(f"Extracted {len(patches)} numbered messages out of 70:")
patches_dir = os.path.join(OUT_DIR, "patches")
os.makedirs(patches_dir, exist_ok=True)
for num in sorted(patches.keys()):
    subj, raw = patches[num]
    print(f"  {num:02d}/70: {subj}")
    if num > 0:
        pfile = os.path.join(patches_dir, f"{num:04d}.eml")
        with open(pfile, "wb") as pf:
            pf.write(raw)
