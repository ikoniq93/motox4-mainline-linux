#!/usr/bin/env python3
import email

with open("/home/edward/moto-x4-build/cprh-v16/patches/0049.eml", "rb") as f:
    msg = email.message_from_binary_file(f)

for p in msg.walk():
    if p.get_content_type() == "text/plain":
        txt = p.get_payload(decode=True).decode("utf-8", "replace")
        lines = txt.splitlines()
        for i, line in enumerate(lines):
            if "memacc" in line:
                print(f"=== line {i} ===")
                print("\n".join(lines[max(0, i - 10):min(len(lines), i + 25)]))
                print()
