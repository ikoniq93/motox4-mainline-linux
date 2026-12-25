import re

dts = open("/mnt/c/Users/edward/Documents/Antigravity/Linux Port to MotoX4/device-dump/downstream-payton.dts").read()
for name in ["arm,smmu-anoc2@16c0000", "arm,smmu-lpass_q6@5100000", "arm,smmu-mmss@cd00000", "arm,smmu-kgsl@5040000"]:
    m = re.search(re.escape(name) + r"\s*\{(.*?)\n\t\t\};", dts, re.S)
    if not m: continue
    body = m.group(1)
    gi = int(re.search(r"#global-interrupts = <(0x[0-9a-f]+|\d+)>;", body).group(1), 0)
    irqs = re.search(r"interrupts = <(.*?)>;", body).group(1).split()
    total_irqs = len(irqs) // 3
    ctx_irqs = total_irqs - gi
    print(f"{name}: global_irqs={gi}, total_irqs={total_irqs}, context_irqs={ctx_irqs}")
    imp = re.search(r"attach-impl-defs = <(.*?)>;", body)
    if imp:
        vals = [int(x, 0) for x in imp.group(1).split()]
        pairs = list(zip(vals[0::2], vals[1::2]))
        print(f"  attach-impl-defs ({len(pairs)} pairs):", ", ".join(f"0x{r:x}=0x{v:x}" for r, v in pairs[:16]))
