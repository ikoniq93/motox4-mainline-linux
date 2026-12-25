from pathlib import Path
import subprocess

kdir = Path("/home/edward/moto-x4-build/linux")
subprocess.check_call(["git", "-C", str(kdir), "checkout", "--", "arch/arm64/kernel/head.S", "init/main.c"])

# 1. Stage-1 GREEN bar (rows 0..39) in head.S
head_s = (kdir / "arch/arm64/kernel/head.S").read_text()
target_head = "\tbl\trecord_mmu_state\n\tbl\tpreserve_boot_args\n"
patch_head = target_head + """
\t/* MOTOX4 STAGE-1 PIXEL BAR: rows 0..39 BRIGHT GREEN at 0x9d400000 */
\tmovz\tx2, #0x9d40, lsl #16
\tmovz\tw3, #0xff00
\tmovk\tw3, #0xff00, lsl #16
\tmovz\tw4, #0xa8c0
991:\tstr\tw3, [x2], #4
\tsubs\tw4, w4, #1
\tb.ne\t991b
\tmovz\tx5, #0x9d40, lsl #16
992:\tdc\tcivac, x5
\tadd\tx5, x5, #64
\tcmp\tx5, x2
\tb.lo\t992b
\tdsb\tsy
"""
assert target_head in head_s
(kdir / "arch/arm64/kernel/head.S").write_text(head_s.replace(target_head, patch_head, 1))

# 2. Patch init/main.c
main_c = (kdir / "init/main.c").read_text()

inc_target = "#include <linux/io.h>\n"
inc_patch = inc_target + r"""#include <linux/console.h>
#include <linux/font.h>
#include <linux/kallsyms.h>
#include <asm/early_ioremap.h>

/* --- MOTOX4 FAST 64-BIT DIRECT 0x9d400000 EARLY CONSOLE & INITCALL TRACKER --- */
#define MOTOFB_PHYS 0x9d400000ULL
#define MOTOFB_W    1080
#define MOTOFB_H    1920
#define MOTOFB_TOP  132
#define MOTOFB_CW   16
#define MOTOFB_CH   32
#define MOTOFB_COLS (MOTOFB_W / MOTOFB_CW)
#define MOTOFB_ROWS ((MOTOFB_H - MOTOFB_TOP) / MOTOFB_CH)

static u32 __iomem *motofb_base;
static int motofb_cx, motofb_cy;
static DEFINE_RAW_SPINLOCK(motofb_lock);

static void motofb_fill_rows(int y_start, int y_end, u32 color)
{
	u64 c64 = ((u64)color << 32) | color;
	u64 __iomem *p64 = (u64 __iomem *)(motofb_base + y_start * MOTOFB_W);
	int i, n = ((y_end - y_start) * MOTOFB_W) / 2;
	if (!motofb_base)
		return;
	for (i = 0; i < n; i++)
		writeq_relaxed(c64, p64 + i);
}

static void motofb_draw_glyph_at(int px0, int py0, char c, u32 fg, u32 bg)
{
	const unsigned char *glyph;
	int gy, gx;
	u64 fg2 = ((u64)fg << 32) | fg;
	u64 bg2 = ((u64)bg << 32) | bg;

	if ((unsigned char)c < 32 || (unsigned char)c >= 128)
		c = '?';
	glyph = font_data_buf(font_vga_8x16.data) + ((unsigned char)c) * 16;
	for (gy = 0; gy < 16; gy++) {
		unsigned char bits = glyph[gy];
		int py = py0 + gy * 2;
		for (gx = 0; gx < 8; gx++) {
			u64 pix2 = (bits & (0x80 >> gx)) ? fg2 : bg2;
			int px = px0 + gx * 2;
			writeq_relaxed(pix2, (u64 __iomem *)(motofb_base + py * MOTOFB_W + px));
			writeq_relaxed(pix2, (u64 __iomem *)(motofb_base + (py + 1) * MOTOFB_W + px));
		}
	}
}

/* Lockless in-place status banner at y=100..131 (IRQs stay ENABLED, ~15us per call!) */
static void motofb_set_initcall_banner(const char *prefix, initcall_t fn)
{
	char buf[72];
	char sym[KSYM_SYMBOL_LEN];
	int i, len;

	if (!motofb_base)
		return;
	if (fn) {
		sprint_symbol_no_offset(sym, (unsigned long)fn);
		len = scnprintf(buf, sizeof(buf), "%s%-50.50s", prefix, sym);
	} else {
		len = scnprintf(buf, sizeof(buf), "%-66.66s", prefix);
	}
	for (i = 0; i < MOTOFB_COLS; i++) {
		char ch = (i < len) ? buf[i] : ' ';
		motofb_draw_glyph_at(i * MOTOFB_CW, 100, ch, 0xff00ffffU, 0xff002244U);
	}
}

static void motofb_clear_row(int row)
{
	int y0 = MOTOFB_TOP + row * MOTOFB_CH;
	motofb_fill_rows(y0, y0 + MOTOFB_CH, 0xff000000U);
}

static void motofb_scroll(void)
{
	motofb_cy++;
	if (motofb_cy >= MOTOFB_ROWS)
		motofb_cy = 0;
	motofb_clear_row(motofb_cy);
	if (motofb_cy + 1 < MOTOFB_ROWS) {
		int y = MOTOFB_TOP + (motofb_cy + 1) * MOTOFB_CH;
		motofb_fill_rows(y, y + 2, 0xffff3300U);
	}
}

static void motofb_putc(char c)
{
	if (c == '\r')
		return;
	if (c == '\n') {
		motofb_cx = 0;
		motofb_scroll();
		return;
	}
	if (motofb_cx >= MOTOFB_COLS) {
		motofb_cx = 0;
		motofb_scroll();
	}
	motofb_draw_glyph_at(motofb_cx * MOTOFB_CW, MOTOFB_TOP + motofb_cy * MOTOFB_CH,
			     c, 0xffffffffU, 0xff000000U);
	motofb_cx++;
}

static void motofb_console_write(struct console *con, const char *s, unsigned int count)
{
	unsigned long flags;
	unsigned int i;

	if (!motofb_base)
		return;
	raw_spin_lock_irqsave(&motofb_lock, flags);
	for (i = 0; i < count; i++)
		motofb_putc(s[i]);
	raw_spin_unlock_irqrestore(&motofb_lock, flags);
}

static struct console motofb_console = {
	.name  = "motofb",
	.write = motofb_console_write,
	.flags = CON_ENABLED | CON_ANYTIME,
	.index = -1,
};

static void __init motofb_early_blue_bar(void)
{
	u32 __iomem *p = early_ioremap(MOTOFB_PHYS + MOTOFB_W * 40 * 4, MOTOFB_W * 40 * 4);
	if (p) {
		int i;
		for (i = 0; i < MOTOFB_W * 40; i++)
			writel_relaxed(0xff0088ffU, p + i);
		early_iounmap(p, MOTOFB_W * 40 * 4);
	}
}

static void __init motofb_init_console(void)
{
	const char *hello = "MOTO X4 Mainline Linux 7.3.6 motofb live!\n";
	motofb_base = ioremap_wc(MOTOFB_PHYS, MOTOFB_W * MOTOFB_H * 4);
	if (!motofb_base)
		return;
	motofb_fill_rows(80, 90, 0xffffff00U); /* YELLOW bar: start of kernel_init_freeable */
	motofb_clear_row(0);
	register_console(&motofb_console);
	motofb_console_write(&motofb_console, hello, 42);
}
"""
assert inc_target in main_c
main_c = main_c.replace(inc_target, inc_patch, 1)

# Hook setup_arch -> blue bar
sa_target = "\tsetup_arch(&command_line);\n"
assert sa_target in main_c
main_c = main_c.replace(sa_target, sa_target + "\tmotofb_early_blue_bar();\n", 1)

# Hook do_one_initcall -> lockless in-place cyan banner at y=100..131!
doi_target = "int __init_or_module do_one_initcall(initcall_t fn)\n{\n"
assert doi_target in main_c
main_c = main_c.replace(
    doi_target,
    doi_target + "\tif (system_state < SYSTEM_RUNNING)\n\t\tmotofb_set_initcall_banner(\"INITCALL: \", fn);\n",
    1,
)

# Hook kernel_init_freeable start + post-do_basic_setup MAGENTA bar!
kif_target = "static noinline void __init kernel_init_freeable(void)\n{\n"
assert kif_target in main_c
main_c = main_c.replace(kif_target, kif_target + "\tmotofb_init_console();\n", 1)

dbs_target = "\tdo_basic_setup();\n"
assert dbs_target in main_c
main_c = main_c.replace(
    dbs_target,
    dbs_target + "\tmotofb_fill_rows(90, 100, 0xffff00ffU);\n\tmotofb_set_initcall_banner(\"ALL INITCALLS DONE -> LAUNCHING /init\", NULL);\n",
    1,
)

(kdir / "init/main.c").write_text(main_c)
print("Patched head.S and init/main.c with lockless initcall banner & fast 64-bit console!")
