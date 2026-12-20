"""Export a Markdown revision document (with embedded images) to a clean A4 PDF using Pillow."""

import argparse
import os
import re
from PIL import Image, ImageDraw, ImageFont

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def _pick_font(candidates: list[str], fallback: str) -> str:
    for path in candidates:
        if os.path.isfile(path):
            return path
    return fallback


ZH_FONT_PATH = os.path.join(_SCRIPT_DIR, "fonts", "MaShanZheng-Regular.ttf")
LATIN_REG_PATH = _pick_font(
    [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    ZH_FONT_PATH,
)
LATIN_BOLD_PATH = _pick_font(
    [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    LATIN_REG_PATH,
)
MONO_PATH = _pick_font(
    [
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\consola.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ],
    LATIN_BOLD_PATH,
)

# A4 at 180 DPI (crisp yet reasonable file size)
PAGE_W = 1488
PAGE_H = 2104
MARGIN_X = 92
MARGIN_TOP = 88
MARGIN_BOTTOM = 96
CONTENT_W = PAGE_W - MARGIN_X * 2


class FontPack:
    def __init__(self, size: int, bold: bool = False):
        self.size = size
        self.zh = ImageFont.truetype(ZH_FONT_PATH, int(size * 1.12))
        self.latin = ImageFont.truetype(LATIN_BOLD_PATH if bold else LATIN_REG_PATH, int(size * 0.90))
        self.mono = ImageFont.truetype(MONO_PATH, int(size * 0.86))
        self._notdef = bytes(self.zh.getmask("\uffff"))
        self._latin_notdef = bytes(self.latin.getmask("\uffff"))

    def is_zh_char(self, ch: str) -> bool:
        code = ord(ch)
        if code < 128 or ch in "·①②③④⑤⑥⑦⑧⑨⑩—–•":
            return False
        if ch == "雲":
            return True
        return bytes(self.zh.getmask(ch)) != self._notdef

    def char_advance(self, draw: ImageDraw.ImageDraw, ch: str) -> int:
        if ch == "雲":
            return int(draw.textlength("云", font=self.zh))
        f = self.zh if self.is_zh_char(ch) else self.latin
        return int(round(draw.textlength(ch, font=f)))

    def draw_char(self, draw: ImageDraw.ImageDraw, x: int, y: int, ch: str, color: tuple[int, int, int]) -> int:
        if ch == "雲":
            # Synthesize crisp traditional 雲 by stacking 雨 (top 48%) over 云 (bottom 52%)
            adv = int(draw.textlength("云", font=self.zh))
            top_font = ImageFont.truetype(ZH_FONT_PATH, int(self.size * 0.62))
            bot_font = ImageFont.truetype(ZH_FONT_PATH, int(self.size * 0.68))
            tw = int(draw.textlength("雨", font=top_font))
            bw = int(draw.textlength("云", font=bot_font))
            draw.text((x + (adv - tw) // 2, y - 1), "雨", font=top_font, fill=color)
            draw.text((x + (adv - bw) // 2, y + int(self.size * 0.44)), "云", font=bot_font, fill=color)
            return adv
        if self.is_zh_char(ch):
            draw.text((x, y - int(self.size * 0.06)), ch, font=self.zh, fill=color)
            return int(round(draw.textlength(ch, font=self.zh)))
        else:
            draw.text((x, y + int(self.size * 0.08)), ch, font=self.latin, fill=color)
            return int(round(draw.textlength(ch, font=self.latin)))


def strip_md_inline(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    return text


def wrap_text(draw: ImageDraw.ImageDraw, text: str, fp: FontPack, max_w: int) -> list[str]:
    lines: list[str] = []
    cur = ""
    cur_w = 0
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            cur_w = 0
            continue
        w = fp.char_advance(draw, ch)
        if cur_w + w > max_w and cur:
            lines.append(cur)
            cur = ch
            cur_w = w
        else:
            cur += ch
            cur_w += w
    if cur:
        lines.append(cur)
    return lines or [""]


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    fp: FontPack,
    max_w: int,
    color: tuple[int, int, int],
    line_gap: float = 1.45,
) -> int:
    lines = wrap_text(draw, text, fp, max_w)
    step = int(fp.size * line_gap)
    for line in lines:
        cx = x
        for ch in line:
            cx += fp.draw_char(draw, cx, y, ch, color)
        y += step
    return y


class PDFBuilder:
    def __init__(self) -> None:
        self.pages: list[Image.Image] = []
        self.cur_page: Image.Image | None = None
        self.draw: ImageDraw.ImageDraw | None = None
        self.y = MARGIN_TOP
        self.new_page()

    def new_page(self) -> None:
        self.cur_page = Image.new("RGB", (PAGE_W, PAGE_H), (255, 255, 255))
        self.draw = ImageDraw.Draw(self.cur_page)
        self.pages.append(self.cur_page)
        self.y = MARGIN_TOP

    def ensure_space(self, needed_h: int) -> None:
        if self.y + needed_h > PAGE_H - MARGIN_BOTTOM and self.y > MARGIN_TOP + 20:
            self.new_page()

    def finalize_and_save(self, pdf_path: str) -> None:
        footer_font = FontPack(20)
        total = len(self.pages)
        for idx, page in enumerate(self.pages, start=1):
            d = ImageDraw.Draw(page)
            d.line([(MARGIN_X, PAGE_H - 68), (PAGE_W - MARGIN_X, PAGE_H - 68)], fill=(226, 232, 240), width=2)
            label = f"第 {idx} / {total} 页"
            tw = sum(footer_font.char_advance(d, c) for c in label)
            cx = (PAGE_W - tw) // 2
            for c in label:
                cx += footer_font.draw_char(d, cx, PAGE_H - 54, c, (100, 116, 139))
        os.makedirs(os.path.dirname(os.path.abspath(pdf_path)), exist_ok=True)
        self.pages[0].save(
            pdf_path,
            "PDF",
            save_all=True,
            append_images=self.pages[1:],
            resolution=180.0,
        )


def render_md_to_pdf(md_path: str, pdf_path: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(md_path))
    with open(md_path, "r", encoding="utf-8") as f:
        raw_lines = [line.rstrip("\n") for line in f]

    # Parse into logical blocks (grouping each ### item so heading doesn't get orphaned)
    blocks: list[tuple[str, str]] = []
    for line in raw_lines:
        s = line.strip()
        if not s:
            continue
        if s == "---":
            blocks.append(("hr", ""))
        elif s.startswith("# "):
            blocks.append(("h1", strip_md_inline(s[2:].strip())))
        elif s.startswith("## "):
            blocks.append(("h2", strip_md_inline(s[3:].strip())))
        elif s.startswith("### "):
            blocks.append(("h3", strip_md_inline(s[4:].strip())))
        elif s.startswith("!["):
            m = re.match(r"!\[(.*?)\]\((.*?)\)", s)
            if m:
                blocks.append(("img", m.group(2)))
        elif s.startswith("- "):
            blocks.append(("bullet", strip_md_inline(s[2:].strip())))
        elif re.match(r"^\d+\.\s+", s):
            blocks.append(("subbullet", strip_md_inline(s)))
        else:
            blocks.append(("p", strip_md_inline(s)))

    fp_h1 = FontPack(44, bold=True)
    fp_h2 = FontPack(34, bold=True)
    fp_h3 = FontPack(28, bold=True)
    fp_body = FontPack(24, bold=False)

    pdf = PDFBuilder()

    for i, (kind, content) in enumerate(blocks):
        if kind == "h1":
            pdf.ensure_space(90)
            pdf.draw.rectangle([MARGIN_X, pdf.y, MARGIN_X + 10, pdf.y + 52], fill=(37, 99, 235))
            pdf.y = draw_wrapped(pdf.draw, MARGIN_X + 24, pdf.y, content, fp_h1, CONTENT_W - 24, (15, 23, 42), 1.35)
            pdf.y += 14
        elif kind == "h2":
            pdf.ensure_space(120)
            pdf.y += 14
            pdf.draw.rounded_rectangle([MARGIN_X, pdf.y - 6, PAGE_W - MARGIN_X, pdf.y + 52], radius=8, fill=(239, 246, 255))
            pdf.draw.rectangle([MARGIN_X, pdf.y - 6, MARGIN_X + 8, pdf.y + 52], fill=(37, 99, 235))
            pdf.y = draw_wrapped(pdf.draw, MARGIN_X + 22, pdf.y + 2, content, fp_h2, CONTENT_W - 30, (30, 58, 138), 1.35)
            pdf.y += 18
        elif kind == "h3":
            # Look ahead to keep heading + first bullets together (at least ~220px)
            pdf.ensure_space(260)
            pdf.y += 10
            pdf.draw.rounded_rectangle([MARGIN_X, pdf.y - 6, PAGE_W - MARGIN_X, pdf.y + 42], radius=6, fill=(248, 250, 252))
            pdf.y = draw_wrapped(pdf.draw, MARGIN_X + 12, pdf.y, content, fp_h3, CONTENT_W - 24, (185, 28, 28), 1.4)
            pdf.y += 8
        elif kind == "bullet":
            lines = wrap_text(pdf.draw, content, fp_body, CONTENT_W - 32)
            pdf.ensure_space(len(lines) * int(fp_body.size * 1.45) + 12)
            pdf.draw.ellipse([MARGIN_X + 8, pdf.y + 11, MARGIN_X + 18, pdf.y + 21], fill=(51, 65, 85))
            pdf.y = draw_wrapped(pdf.draw, MARGIN_X + 30, pdf.y, content, fp_body, CONTENT_W - 32, (30, 41, 59), 1.45)
            pdf.y += 6
        elif kind == "subbullet":
            lines = wrap_text(pdf.draw, content, fp_body, CONTENT_W - 60)
            pdf.ensure_space(len(lines) * int(fp_body.size * 1.45) + 10)
            pdf.y = draw_wrapped(pdf.draw, MARGIN_X + 56, pdf.y, content, fp_body, CONTENT_W - 60, (51, 65, 85), 1.45)
            pdf.y += 4
        elif kind == "p":
            lines = wrap_text(pdf.draw, content, fp_body, CONTENT_W)
            pdf.ensure_space(len(lines) * int(fp_body.size * 1.45) + 12)
            pdf.y = draw_wrapped(pdf.draw, MARGIN_X, pdf.y, content, fp_body, CONTENT_W, (30, 41, 59), 1.45)
            pdf.y += 8
        elif kind == "img":
            img_path = os.path.join(base_dir, content)
            if not os.path.isfile(img_path):
                continue
            im = Image.open(img_path).convert("RGB")
            iw, ih = im.size
            max_w = CONTENT_W
            max_h = 560
            scale = min(max_w / iw, max_h / ih)
            nw, nh = int(iw * scale), int(ih * scale)
            pdf.ensure_space(nh + 24)
            im_resized = im.resize((nw, nh), Image.LANCZOS)
            ix = MARGIN_X + (CONTENT_W - nw) // 2
            pdf.cur_page.paste(im_resized, (ix, pdf.y))
            pdf.draw.rectangle([ix - 1, pdf.y - 1, ix + nw, pdf.y + nh], outline=(203, 213, 225), width=2)
            pdf.y += nh + 20
        elif kind == "hr":
            pdf.y += 6
            if pdf.y < PAGE_H - MARGIN_BOTTOM - 20:
                pdf.draw.line([(MARGIN_X, pdf.y), (PAGE_W - MARGIN_X, pdf.y)], fill=(226, 232, 240), width=2)
            pdf.y += 14

    pdf.finalize_and_save(pdf_path)
    print(f"Exported PDF ({len(pdf.pages)} pages): {pdf_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Markdown with images to A4 PDF.")
    parser.add_argument("input", help="Input Markdown file path")
    parser.add_argument("-o", "--output", default=None, help="Output PDF path")
    args = parser.parse_args()
    out = args.output or (os.path.splitext(args.input)[0] + ".pdf")
    render_md_to_pdf(args.input, out)


if __name__ == "__main__":
    main()
