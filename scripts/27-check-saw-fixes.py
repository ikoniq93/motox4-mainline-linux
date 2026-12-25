#!/usr/bin/env python3
import urllib.request
import gzip
import mailbox
import os
import re

OUT_DIR = "/home/edward/moto-x4-build/saw-fixes"
os.makedirs(OUT_DIR, exist_ok=True)
url = "https://lore.kernel.org/all/20261019-fix-qcom-saw-v1-0-9c7ba3fc2493@oss.qualcomm.com/t.mbox.gz"
req = urllib.request.Request(url, headers={"User-Agent": "motox4-mainline-dev/1.0"})
with urllib.request.urlopen(req, timeout=30) as resp:
    raw = gzip.decompress(resp.read())

mbox_path = os.path.join(OUT_DIR, "t.mbox")
with open(mbox_path, "wb") as f:
    f.write(raw)

mb = mailbox.mbox(mbox_path)
for msg in mb:
    subj = str(msg.get("Subject", "")).replace("\n", " ")
    if not subj.lower().startswith("re:"):
        print("=== SAW SERIES:", subj)
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                print(part.get_payload(decode=True).decode("utf-8", "replace"))
