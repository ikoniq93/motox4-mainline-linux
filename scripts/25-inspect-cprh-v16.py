#!/usr/bin/env python3
import mailbox
import email

MBOX_PATH = "/home/edward/moto-x4-build/cprh-v16/t.mbox"
PATCH_DIR = "/home/edward/moto-x4-build/cprh-v16/patches"

mb = mailbox.mbox(MBOX_PATH)
for msg in mb:
    s = str(msg.get("Subject", ""))
    if "00/70]" in s and not s.lower().startswith("re:"):
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                print("=== COVER LETTER ===")
                print(part.get_payload(decode=True).decode("utf-8", "replace"))

for n in (33, 50, 67, 68, 69):
    with open(f"{PATCH_DIR}/{n:04d}.eml", "rb") as f:
        msg = email.message_from_binary_file(f)
    print(f"\n==================== PATCH {n:02d}/70 ====================")
    for part in msg.walk():
        if part.get_content_type() == "text/plain":
            print(part.get_payload(decode=True).decode("utf-8", "replace"))
