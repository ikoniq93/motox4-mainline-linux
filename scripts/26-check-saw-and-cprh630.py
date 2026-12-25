#!/usr/bin/env python3
import urllib.request
import xml.etree.ElementTree as ET
import email

# 1. Search lore.kernel.org for SAW / SPM patches by Dmitry Baryshkov
for q in ["sdm660-gold-saw2", "saw2+baryshkov+sdm660", "spm+saw+baryshkov"]:
    url = f"https://lore.kernel.org/all/?q={q}&x=A"
    req = urllib.request.Request(url, headers={"User-Agent": "motox4-mainline-dev/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall("atom:entry", ns)
        print(f"=== Query '{q}': {len(entries)} entries ===")
        for e in entries[:15]:
            title = e.find("atom:title", ns).text
            link = e.find("atom:link", ns).attrib.get("href")
            updated = e.find("atom:updated", ns).text
            print(f"  [{updated}] {title}\n    {link}")
    except Exception as ex:
        print(f"Query {q} error: {ex}")

# 2. Print sdm630 section of PATCH 32/70
with open("/home/edward/moto-x4-build/cprh-v16/patches/0032.eml", "rb") as f:
    msg = email.message_from_binary_file(f)
for part in msg.walk():
    if part.get_content_type() == "text/plain":
        txt = part.get_payload(decode=True).decode("utf-8", "replace")
        idx = txt.find("sdm630")
        print("\n=== PATCH 32/70 (sdm630 excerpt) ===")
        lines = txt.splitlines()
        for i, line in enumerate(lines):
            if "sdm630" in line:
                start = max(0, i - 15)
                end = min(len(lines), i + 220)
                print("\n".join(f"{j}: {lines[j]}" for j in range(start, end)))
                break
