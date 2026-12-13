"""
Free-guide PDF renderer: the 3-page A4 "Mind Manual" (owner's format, 13 December 2026, from the samples
004 SPOT and 005 TIRED; replaces the kit's reference layout).

handout JSON (rules/schemas/handout.schema.json) + the counsellor's Brand Kit →
  page 1  header, category, title, promise, the hero strip, the concept in 60 seconds, why it matters now,
          01 the 4 ideas from the Reel (4th = most important), the one-line takeaway, what's inside;
  page 2  02 the science, honestly rated · 03 where it shows up · 04 spot it in yourself;
  page 3  05 use it: the tool · quick win · worked example (fictional) · 06 keep it handy (pocket card, when to talk
          to a professional) · myth vs fact · reflect · collect next · your next step (QR codes) · disclaimer.
A footer on every page. Content that doesn't fit flows onto another page, which the caller counts (page_fix).

The disclaimer and the crisis line come from the register (app/growth/crisis.py, CLAUDE.md rule 8), never typed here;
on a sensitive topic the crisis line is always in the next-step panel. English and Hinglish (Roman script) only:
ReportLab can't shape Devanagari, so Hindi guides wait for an HTML renderer (PLAN.md conflict 10).
Fonts (app/growth/fonts, all free licences): Inter for text, Charis SIL (a Charter design) for headings.
"""
from __future__ import annotations

import io
import pathlib
import re
import urllib.parse
from xml.sax.saxutils import escape

from . import crisis

FONTS = pathlib.Path(__file__).resolve().parent / "fonts"
LANGUAGES = ("en", "hinglish")
SERIES = "Mind Manual"
PAGE_W, PAGE_H = 595.28, 841.89
ML = 40                     # side margins (pt)
CW = PAGE_W - 2 * ML        # content width
TOP, BOTTOM = PAGE_H - 34, 46
RATINGS = ("contested", "mixed", "promising", "strong")
# YourCounselor brand colours only (owner, 13 December 2026), from mobile/lib/core/theme/app_colors.dart; the
# counsellor's own Brand Kit colours are not used in guides.
YC = {"deep_purple": "#3F0079", "royal_purple": "#6A11BA", "brand_pink": "#E83C7D", "berry": "#C31B6A",
      "ink": "#1E1030", "muted": "#5A5068", "line": "#E6DDF0", "lavender": "#F1ECF7", "pink_tint": "#FCE6EF",
      "pink_on_dark": "#F9C3D8", "bar_off": "#E3DCEC"}
SECTIONS = ("The science, rated", "Where it shows up", "Spot it in yourself", None, "Keep it handy")


class HindiNotSupported(ValueError):
    pass


def e(t) -> str:
    return escape(str(t or ""))


def md(t) -> str:
    """Escaped text with **bold** kept (the only markup the engine may use)."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", e(t))


def wa_link(number: str, text: str) -> str:
    return "https://wa.me/" + number.lstrip("+") + "?text=" + urllib.parse.quote(text)


def links(handout: dict, brand: dict, lead_page_url: str | None = None) -> list[tuple[str, str]]:
    """The next-step panel's QR codes, in order: (label, url). Used by the renderer and checked by tests."""
    kw = handout["keyword"]
    out = [("WhatsApp", wa_link(brand["whatsapp"], f"Hi, I got the {kw} guide and would like to know more."))]
    if brand.get("booking_url"):
        out.append(("Book a session", brand["booking_url"]))
    third = lead_page_url or brand.get("website_url") or (
        "https://instagram.com/" + brand["instagram_handle"] if brand.get("instagram_handle") else None)
    if third:
        out.append(("More free guides", third))
    return out


def message(handout: dict, brand: dict | None = None) -> str:
    """The counsellor's message in the next-step panel: their own for this guide if they wrote one, else the default
    from their Brand Kit (Message on my free guides), else the AI's draft."""
    if handout.get("cta_edited") or not (brand or {}).get("guide_message"):
        return handout["cta_body"].strip()
    return brand["guide_message"].strip()


def panel_body(handout: dict, sensitive: bool, language: str, brand: dict | None = None) -> str:
    """The message, with the crisis line from the register on a sensitive topic (added if the text lacks it)."""
    body = message(handout, brand)
    if sensitive:
        line = crisis.short_line(language)
        if crisis.numbers()["telemanas"][0] not in body:
            body = f"{body} {line}"
    return body


def _fonts():
    from reportlab.lib.fonts import addMapping
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    have = pdfmetrics.getRegisteredFontNames()
    for name, file in (("Inter", "Inter-Regular.ttf"), ("Inter-SemiBold", "Inter-SemiBold.ttf"),
                       ("Inter-Italic", "Inter-Italic.ttf"), ("Serif-Bold", "CharisSIL-Bold.ttf"),
                       ("Serif-Italic", "CharisSIL-Italic.ttf"), ("DJ", "DejaVuSans-Bold.ttf")):
        if name not in have:
            pdfmetrics.registerFont(TTFont(name, str(FONTS / file)))
    addMapping("Inter", 0, 0, "Inter")
    addMapping("Inter", 1, 0, "Inter-SemiBold")
    addMapping("Inter", 0, 1, "Inter-Italic")
    addMapping("Inter", 1, 1, "Inter-SemiBold")


def render(handout: dict, brand: dict, *, photo: bytes | None = None, language: str = "en", sensitive: bool = False,
           lead_page_url: str | None = None, made_with_yc: bool = True, number: int | None = None,
           others: list[dict] | None = None) -> tuple[bytes, int]:
    """Returns (pdf bytes, page count). `number` is the guide's issue number (Nº); `others` are up to 3 of the
    counsellor's other guides ({number, title, promise}) for "Collect next". Drawn twice: the first pass counts the
    pages for the "1 / 3" footers."""
    if language not in LANGUAGES:
        raise HindiNotSupported("Free guides in Hindi script come in a later update; choose English or Hinglish.")
    args = dict(photo=photo, language=language, sensitive=sensitive, lead_page_url=lead_page_url,
                made_with_yc=made_with_yc, number=number, others=others)
    _, pages = _draw(handout, brand, total=None, **args)
    return _draw(handout, brand, total=pages, **args)


def _draw(h, brand, *, photo, language, sensitive, lead_page_url, made_with_yc, number, others, total):
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import Paragraph

    _fonts()
    hx = {k: colors.HexColor(v) for k, v in YC.items()}
    ink, muted, line_c, panel, white = hx["ink"], hx["muted"], hx["line"], hx["lavender"], colors.white
    P, A, PINK, ROYAL = hx["deep_purple"], hx["berry"], hx["brand_pink"], hx["royal_purple"]
    AL, A_ON_DARK = hx["pink_tint"], hx["pink_on_dark"]
    hex_a, hex_p = YC["berry"], YC["deep_purple"]
    name = brand["display_name"]
    no = f"Nº {number:03d}" if number else ""
    series_no = f"{SERIES} {no}".strip()
    handle = brand.get("instagram_handle")

    def S(size=8.6, leading=None, font="Inter", colour=ink, align=0):
        return ParagraphStyle("s", fontName=font, fontSize=size, leading=leading or size * 1.42, textColor=colour,
                              alignment=align)

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(PAGE_W, PAGE_H))
    c.setTitle(f"{h['title']}: free guide")
    c.setAuthor(name)
    state = {"y": TOP}

    # ---- drawing helpers ------------------------------------------------------------------------------------------
    def para(text, style, x, y, w):
        """Draws a paragraph with its top at y; returns its height."""
        p = Paragraph(text, style)
        _, ht = p.wrap(w, 10_000)
        p.drawOn(c, x, y - ht)
        return ht

    def para_h(text, style, w):
        return Paragraph(text, style).wrap(w, 10_000)[1]

    def caps(text, x, y, colour=A, size=6.6, space=1.5, align="left", font="Inter-SemiBold"):
        text = str(text).upper()
        w = stringWidth(text, font, size) + space * max(len(text) - 1, 0)
        if align == "right":
            x -= w
        elif align == "center":
            x -= w / 2
        t = c.beginText(x, y)
        t.setFont(font, size)
        t.setCharSpace(space)
        t.setFillColor(colour)
        t.textOut(text)
        t.setCharSpace(0)                     # the spacing is text state: never let it leak into later text
        c.drawText(t)
        return w

    def rrect(x, y, w, ht, fill=None, stroke=None, r=5, width=0.8, dash=None):
        """Rounded rectangle with its top-left at (x, y)."""
        c.saveState()
        if fill is not None:
            c.setFillColor(fill)
        if stroke is not None:
            c.setStrokeColor(stroke)
            c.setLineWidth(width)
        if dash:
            c.setDash(*dash)
        c.roundRect(x, y - ht, w, ht, r, stroke=1 if stroke is not None else 0, fill=1 if fill is not None else 0)
        c.restoreState()

    def footer():
        c.saveState()
        c.setStrokeColor(line_c)
        c.setLineWidth(0.5)
        c.line(ML, 34, PAGE_W - ML, 34)
        bits = [name, series_no] + ([f"instagram.com/{handle}"] if handle else []) + \
            ["For education only; not therapy, diagnosis or medical advice"] + \
            (["Made with YourCounselor"] if made_with_yc else [])
        c.setFont("Inter", 6.2)
        c.setFillColor(muted)
        c.drawString(ML, 24, "  ·  ".join(bits)[:190])
        c.setFont("Inter-SemiBold", 6.8)
        c.setFillColor(ink)
        n = c.getPageNumber()
        c.drawRightString(PAGE_W - ML, 24, f"{n} / {total}" if total else str(n))
        c.restoreState()

    def running_head():
        caps(f"{series_no}  ·  {h['title']}", ML, TOP - 4, colour=muted, size=6.4, space=1.6)
        state["y"] = TOP - 24

    def new_page():
        footer()
        c.showPage()
        running_head()

    def need(ht):
        if state["y"] - ht < BOTTOM:
            new_page()

    def section(num, title):
        need(40)
        y = state["y"]
        caps(f"{num:02d}", ML, y - 13, size=7, space=0.6)
        c.setFont("Serif-Bold", 15.5)
        c.setFillColor(P)
        c.drawString(ML + 18, y - 14, title)
        state["y"] = y - 26

    # ---- icons (simple line drawings, centred on cx, cy) ----------------------------------------------------------
    def icon(kind, cx, cy, s=7.0, colour=None, bg=white):
        colour = colour or ink
        c.saveState()
        c.setStrokeColor(colour)
        c.setFillColor(colour)
        c.setLineWidth(1.1)
        c.setLineCap(1)
        c.setLineJoin(1)
        p = c.beginPath()
        if kind == "eye":
            p.moveTo(cx - s, cy)
            p.curveTo(cx - s / 2, cy + s * 0.75, cx + s / 2, cy + s * 0.75, cx + s, cy)
            p.curveTo(cx + s / 2, cy - s * 0.75, cx - s / 2, cy - s * 0.75, cx - s, cy)
            c.drawPath(p)
            c.circle(cx, cy, s * 0.28, stroke=0, fill=1)
        elif kind == "chat":
            c.roundRect(cx - s, cy - s * 0.45, 2 * s, s * 1.3, 2.5)
            p.moveTo(cx - s * 0.5, cy - s * 0.45)
            p.lineTo(cx - s * 0.7, cy - s)
            p.lineTo(cx - s * 0.05, cy - s * 0.45)
            c.drawPath(p)
        elif kind == "mail":
            c.rect(cx - s, cy - s * 0.65, 2 * s, s * 1.3)
            p.moveTo(cx - s, cy + s * 0.65)
            p.lineTo(cx, cy - s * 0.1)
            p.lineTo(cx + s, cy + s * 0.65)
            c.drawPath(p)
        elif kind in ("people", "user"):
            for dx in ((-s * 0.42, s * 0.42) if kind == "people" else (0,)):
                c.circle(cx + dx, cy + s * 0.35, s * 0.3)
                q = c.beginPath()
                q.moveTo(cx + dx - s * 0.55, cy - s * 0.75)
                q.curveTo(cx + dx - s * 0.55, cy - s * 0.05, cx + dx + s * 0.55, cy - s * 0.05, cx + dx + s * 0.55,
                          cy - s * 0.75)
                c.drawPath(q)
        elif kind == "cart":
            p.moveTo(cx - s, cy + s * 0.7)
            p.lineTo(cx - s * 0.6, cy + s * 0.7)
            p.lineTo(cx - s * 0.3, cy - s * 0.3)
            p.lineTo(cx + s * 0.8, cy - s * 0.3)
            p.lineTo(cx + s, cy + s * 0.4)
            p.lineTo(cx - s * 0.5, cy + s * 0.4)
            c.drawPath(p)
            c.circle(cx - s * 0.2, cy - s * 0.7, s * 0.14, stroke=0, fill=1)
            c.circle(cx + s * 0.6, cy - s * 0.7, s * 0.14, stroke=0, fill=1)
        elif kind == "calendar":
            c.roundRect(cx - s * 0.9, cy - s * 0.8, s * 1.8, s * 1.5, 1.5)
            c.line(cx - s * 0.9, cy + s * 0.25, cx + s * 0.9, cy + s * 0.25)
            c.line(cx - s * 0.45, cy + s * 0.9, cx - s * 0.45, cy + s * 0.5)
            c.line(cx + s * 0.45, cy + s * 0.9, cx + s * 0.45, cy + s * 0.5)
            c.rect(cx - s * 0.5, cy - s * 0.5, s * 0.4, s * 0.35, stroke=0, fill=1)
        elif kind == "clock":
            c.circle(cx, cy, s * 0.9)
            c.line(cx, cy, cx, cy + s * 0.55)
            c.line(cx, cy, cx + s * 0.4, cy - s * 0.2)
        elif kind == "heart":
            p.moveTo(cx, cy - s * 0.8)
            p.curveTo(cx - s * 1.2, cy, cx - s * 0.6, cy + s, cx, cy + s * 0.35)
            p.curveTo(cx + s * 0.6, cy + s, cx + s * 1.2, cy, cx, cy - s * 0.8)
            c.drawPath(p)
        elif kind == "phone":
            c.roundRect(cx - s * 0.55, cy - s, s * 1.1, s * 2, 2)
            c.circle(cx, cy - s * 0.7, s * 0.1, stroke=0, fill=1)
        elif kind == "home":
            p.moveTo(cx - s, cy)
            p.lineTo(cx, cy + s * 0.9)
            p.lineTo(cx + s, cy)
            c.drawPath(p)
            c.rect(cx - s * 0.7, cy - s * 0.85, s * 1.4, s * 0.95)
        elif kind == "briefcase":
            c.roundRect(cx - s, cy - s * 0.75, 2 * s, s * 1.3, 2)
            c.roundRect(cx - s * 0.35, cy + s * 0.55, s * 0.7, s * 0.4, 1)
            c.line(cx - s, cy - s * 0.05, cx + s, cy - s * 0.05)
        elif kind == "book":
            p.moveTo(cx, cy - s * 0.7)
            p.lineTo(cx - s, cy - s * 0.5)
            p.lineTo(cx - s, cy + s * 0.75)
            p.lineTo(cx, cy + s * 0.55)
            p.lineTo(cx + s, cy + s * 0.75)
            p.lineTo(cx + s, cy - s * 0.5)
            p.close()
            c.drawPath(p)
            c.line(cx, cy - s * 0.7, cx, cy + s * 0.55)
        elif kind == "moon":
            c.circle(cx, cy, s * 0.85, stroke=0, fill=1)
            c.setFillColor(bg)
            c.circle(cx + s * 0.4, cy + s * 0.3, s * 0.72, stroke=0, fill=1)
        elif kind == "chart":
            for i, bh in enumerate((0.5, 0.9, 1.3)):
                c.rect(cx - s * 0.9 + i * s * 0.62, cy - s * 0.8, s * 0.4, s * bh, stroke=0, fill=1)
            c.setStrokeColor(A)
            c.line(cx - s * 0.9, cy + s * 0.2, cx + s * 0.9, cy + s * 0.9)
        elif kind == "target":
            c.circle(cx, cy, s * 0.9)
            c.circle(cx, cy, s * 0.5)
            c.circle(cx, cy, s * 0.15, stroke=0, fill=1)
        elif kind == "alert":
            p.moveTo(cx, cy + s * 0.9)
            p.lineTo(cx + s, cy - s * 0.8)
            p.lineTo(cx - s, cy - s * 0.8)
            p.close()
            c.drawPath(p)
            c.line(cx, cy + s * 0.3, cx, cy - s * 0.25)
            c.circle(cx, cy - s * 0.52, s * 0.08, stroke=0, fill=1)
        elif kind == "brain":
            c.circle(cx - s * 0.4, cy + s * 0.15, s * 0.6)
            c.circle(cx + s * 0.4, cy + s * 0.15, s * 0.6)
            c.line(cx, cy - s * 0.45, cx, cy - s * 0.9)
        elif kind == "coin":
            c.circle(cx, cy, s * 0.9)
            c.circle(cx, cy, s * 0.55)
        elif kind == "school":
            p.moveTo(cx - s, cy + s * 0.2)
            p.lineTo(cx, cy + s * 0.7)
            p.lineTo(cx + s, cy + s * 0.2)
            p.lineTo(cx, cy - s * 0.3)
            p.close()
            c.drawPath(p)
            c.line(cx - s * 0.55, cy, cx - s * 0.55, cy - s * 0.6)
            c.line(cx + s * 0.55, cy, cx + s * 0.55, cy - s * 0.6)
        elif kind == "sun":
            c.circle(cx, cy, s * 0.45)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (.7, .7), (-.7, .7), (.7, -.7), (-.7, -.7)):
                c.line(cx + dx * s * 0.65, cy + dy * s * 0.65, cx + dx * s * 0.95, cy + dy * s * 0.95)
        else:  # check
            c.setLineWidth(1.6)
            p.moveTo(cx - s * 0.55, cy)
            p.lineTo(cx - s * 0.1, cy - s * 0.45)
            p.lineTo(cx + s * 0.6, cy + s * 0.45)
            c.drawPath(p)
        c.restoreState()

    def qr(url, x, y, size):
        w = QrCodeWidget(url, barFillColor=ink, barBorder=2)
        b = w.getBounds()
        d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
        d.add(w)
        renderPDF.draw(d, c, x, y - size)

    cw2 = (CW - 12) / 2
    wx = ML + cw2 + 12

    def stack(items, style, x, y, w, gap=5):
        total_h = 0
        for it in items:
            total_h += para(it, style, x, y - total_h, w) + gap
        return total_h - gap

    def stack_h(items, style, w, gap=5):
        return sum(para_h(it, style, w) for it in items) + gap * (len(items) - 1)

    myths = [f'<font color="{hex_a}"><b>Myth:</b></font> {e(m["myth"])}<br/>Fact: {e(m["fact"])}' for m in h["myths"]]
    refl = [f'<font name="Serif-Bold" color="{hex_a}" size="10">{k}</font>&nbsp;&nbsp;{e(q)}'
            for k, q in enumerate(h["reflect"], 1)]
    myths_h = max(stack_h(myths, S(7.8, 10.6), cw2), stack_h(refl, S(7.8, 10.6), cw2)) + 12
    myths_done = [False]

    def myths_block():
        need(myths_h + 8)
        y = state["y"]
        caps("Myth vs fact", ML, y, size=6.2)
        caps("Reflect", wx, y, size=6.2)
        stack(myths, S(7.8, 10.6), ML, y - 8, cw2)
        stack(refl, S(7.8, 10.6), wx, y - 8, cw2)
        state["y"] = y - myths_h - 8
        myths_done[0] = True

    # ================================ PAGE 1 =======================================================================
    y = TOP
    x = ML
    if photo:
        c.saveState()
        try:
            pth = c.beginPath()
            pth.circle(ML + 13, y - 13, 13)
            c.clipPath(pth, stroke=0)
            c.drawImage(ImageReader(io.BytesIO(photo)), ML, y - 26, 26, 26, preserveAspectRatio=True, anchor="c")
            x = ML + 33
        except Exception:                      # a bad image never stops the guide
            pass
        c.restoreState()
    c.setFont("Serif-Bold", 14)
    c.setFillColor(P)
    c.drawString(x, y - 11, name)
    meta = " · ".join(str(v) for v in (brand.get("qualification"), brand.get("registration_no"), brand.get("city"),
                                       f"WhatsApp {brand['whatsapp']}" if brand.get("whatsapp") else None) if v)
    c.setFont("Inter", 6.6)
    c.setFillColor(muted)
    c.drawString(x, y - 22, meta[:120])
    caps(f"{SERIES}  ·  {no}" if no else SERIES, PAGE_W - ML, y - 8, colour=muted, size=6.4, space=1.8, align="right")
    c.setFont("Inter-SemiBold", 7.2)
    c.setFillColor(A)
    c.drawRightString(PAGE_W - ML, y - 19, f"FREE GUIDE · You commented “{h['keyword']}”")
    y -= 50

    caps(f"{h['category']}   ·   {h['audience']}", ML, y, size=6.6, space=1.7)
    y -= 8
    c.setFont("Serif-Bold", 30)
    c.setFillColor(P)
    c.drawString(ML, y - 27, h["title"])
    y -= 36
    y -= para(e(h["promise"]), S(12.5, 16, "Serif-Italic", P), ML, y, CW * 0.74)
    c.setFillColor(A)
    c.rect(ML, y - 9, 24, 2, stroke=0, fill=1)
    y -= 20

    # hero strip
    hero, hh = h["hero"], 92
    rrect(ML, y, CW, hh, fill=panel, r=6)
    caps(hero["left_label"], ML + 14, y - 16, colour=muted, size=6.2)
    for i, it in enumerate(hero["items"][:3]):
        cx = ML + 32 + i * 58
        c.setFillColor(white)
        c.setStrokeColor(line_c)
        c.circle(cx, y - 42, 15, stroke=1, fill=1)
        icon(it["icon"], cx, y - 42, 6.5)
        c.setFillColor(A)
        c.circle(cx + 11, y - 31, 2.6, stroke=0, fill=1)
        para(e(it["label"]), S(6.4, 8, colour=muted, align=1), cx - 28, y - 61, 56)
    mid_l, mid_r = ML + 205, ML + 335
    mx = (mid_l + mid_r) / 2
    c.setFont("Inter-SemiBold", 7.2)
    c.setFillColor(A)
    c.drawCentredString(mx, y - 24, hero["bridge_title"])
    c.setFont("Inter", 6.4)
    c.drawCentredString(mx, y - 33, hero["bridge_sub"])
    c.setStrokeColor(A)
    c.setLineWidth(1.2)
    c.line(mid_l, y - 42, mid_r, y - 42)
    pth = c.beginPath()
    pth.moveTo(mid_r + 6, y - 42)
    pth.lineTo(mid_r - 1, y - 38)
    pth.lineTo(mid_r - 1, y - 46)
    pth.close()
    c.setFillColor(A)
    c.drawPath(pth, stroke=0, fill=1)
    rrect(mx - 9, y - 50, 18, 18, fill=white, stroke=line_c, r=3)
    icon(hero["bridge_icon"], mx, y - 59, 5.2)
    caps(hero["right_label"], PAGE_W - ML - 14, y - 16, size=6.2, align="right")
    rx = PAGE_W - ML - 62
    c.setStrokeColor(A)
    c.setFillColor(white)
    c.setLineWidth(1.4)
    c.circle(rx, y - 44, 17, stroke=1, fill=1)
    icon("check", rx, y - 44, 9, colour=A)
    para(e(hero["right_caption"]), S(6.4, 8, colour=muted, align=1), rx - 48, y - 67, 96)
    y -= hh + 16

    # concept + why it matters now
    wn = h.get("why_now") or {}
    has_wn = bool((wn.get("stat") or "").strip() and (wn.get("text") or "").strip())
    lw = CW * 0.63 if has_wn else CW
    caps("The concept in 60 seconds", ML, y, size=6.4)
    top_y = y
    y -= 8
    y -= para(md(h["concept"]["text"]), S(8.9, 12.6), ML, y, lw)
    if (h["concept"].get("simple_bhasha") or "").strip():
        y -= 3
        y -= para(f"Simple bhasha mein: {e(h['concept']['simple_bhasha'])}", S(7.8, 10.6, "Inter-Italic", muted),
                  ML, y, lw)
    if has_wn:
        bx, bw = ML + lw + 16, CW - lw - 16
        bh = 52 + para_h(e(wn["text"]), S(7.2, 9.8), bw - 20)
        rrect(bx, top_y + 6, bw, bh, fill=panel, r=6)
        caps("Why it matters now", bx + 10, top_y - 8, size=6.2)
        c.setFont("Serif-Bold", 26)
        c.setFillColor(P)
        c.drawString(bx + 10, top_y - 36, wn["stat"])
        para(e(wn["text"]), S(7.2, 9.8), bx + 10, top_y - 42, bw - 20)
        y = min(y, top_y + 6 - bh)
    state["y"] = y - 14

    # 01 the 4 ideas
    section(1, "The 4 ideas from the Reel")
    y = state["y"]
    for row in (0, 2):
        bodies, hts = [], []
        for i in (row, row + 1):
            pt = h["points"][i]
            t = f"<b>{e(pt['title'])}</b>"
            b = f"<b>Why:</b> {md(pt['why'])} <b>Try:</b> {md(pt['try'])}"
            th, bh_ = para_h(t, S(8.6, 11.2), cw2 - 48), para_h(b, S(7.6, 10.4), cw2 - 48)
            bodies.append((t, b, th))
            hts.append(th + bh_ + 26)
        ch = max(hts + [62])
        for j, i in enumerate((row, row + 1)):
            cx0 = ML + j * (cw2 + 12)
            star = i == 3
            rrect(cx0, y, cw2, ch, fill=AL if star else white, stroke=A if star else line_c, r=5,
                  width=1 if star else 0.6)
            if star:
                lbl_w = stringWidth("MOST IMPORTANT", "Inter-SemiBold", 5.8) + 1.4 * 13 + 26
                rrect(cx0 + cw2 - lbl_w - 12, y + 6, lbl_w, 12, fill=A, r=6)
                c.setFont("DJ", 6)
                c.setFillColor(white)
                c.drawString(cx0 + cw2 - lbl_w - 5, y - 2.5, "★")
                caps("MOST IMPORTANT", cx0 + cw2 - lbl_w + 6, y - 2.5, colour=white, size=5.8, space=1.4)
            c.setFont("Serif-Bold", 28)
            c.setFillColor(PINK if star else P)
            c.drawString(cx0 + 12, y - 36, str(i + 1))
            t, b, th = bodies[j]
            para(t, S(8.6, 11.2), cx0 + 38, y - 12, cw2 - 48)
            para(b, S(7.6, 10.4), cx0 + 38, y - 16 - th, cw2 - 48)
        y -= ch + 12
    state["y"] = y - 4

    # takeaway
    need(70)
    y = state["y"]
    c.setFont("Serif-Bold", 46)
    c.setFillColor(PINK)
    c.drawString(ML + 6, y - 36, "“")
    th = para(e(h["takeaway"]), S(14, 18, "Serif-Italic", P), ML + 40, y - 4, CW * 0.75)
    caps("The one-line takeaway", ML + 40, y - 14 - th, size=6.2)
    state["y"] = y - th - 34

    # inside this manual
    if state["y"] - 40 > BOTTOM:
        y = BOTTOM + 38
        c.setStrokeColor(line_c)
        c.setLineWidth(0.5)
        c.line(ML, y, PAGE_W - ML, y)
        caps(f"Inside this {SERIES}", ML, y - 13, colour=muted, size=6.2)
        colw = CW / 5
        for i, t in enumerate(SECTIONS):
            t = t or h["tool"]["name"]
            while stringWidth(t, "Inter", 7) > colw - 22:
                t = t[:-2] + "…"
            c.setFont("Serif-Bold", 10)
            c.setFillColor(A)
            c.drawString(ML + i * colw, y - 30, f"{i + 2:02d}")
            c.setFont("Inter", 7)
            c.setFillColor(ink)
            c.drawString(ML + i * colw + 16, y - 29.5, t)
    new_page()

    # ================================ PAGE 2 =======================================================================
    section(2, "The science, honestly rated")
    y = state["y"]
    y -= para("Popular psychology often oversells ideas like this. Here is what the research says about each claim, "
              "rated on a four-step scale: <b>Contested</b>, <b>Mixed</b>, <b>Promising</b> (good studies, few "
              "replications) and <b>Strong</b>.", S(8.2, 11.2, colour=muted), ML, y, CW) + 10
    state["y"] = y
    lw, rx, rw = 168, ML + 184, CW - 184
    for sc in h["science"]:
        claim = f"<b>“{e(sc['claim'])}”</b>"
        ev, ref = e(sc["evidence"]), e(sc.get("reference"))
        ch_ = para_h(claim, S(8.6, 11), lw)
        rh = para_h(ev, S(8.1, 11), rw) + (para_h(ref, S(6.6, 9, colour=muted), rw) + 3 if ref else 0)
        rowh = max(ch_ + 24, rh) + 12
        need(rowh)
        y = state["y"]
        para(claim, S(8.6, 11), ML, y, lw)
        sel = sc["rating"] if sc["rating"] in RATINGS else "mixed"
        seg = (lw - 9) / 4
        for k, r in enumerate(RATINGS):
            on = r == sel
            c.setFillColor((A if r == "contested" else ROYAL) if on else hx["bar_off"])
            c.roundRect(ML + k * (seg + 3), y - ch_ - 10, seg, 4.5, 2, stroke=0, fill=1)
            c.setFont("Inter-SemiBold" if on else "Inter", 5.8)
            c.setFillColor(ink if on else muted)
            c.drawString(ML + k * (seg + 3), y - ch_ - 19, r.capitalize())
        hh_ = para(ev, S(8.1, 11), rx, y, rw)
        if ref:
            para(ref, S(6.6, 9, colour=muted), rx, y - hh_ - 3, rw)
        c.setStrokeColor(line_c)
        c.setLineWidth(0.5)
        c.line(ML, y - rowh + 4, PAGE_W - ML, y - rowh + 4)
        state["y"] = y - rowh - 6
    state["y"] -= 8

    section(3, "Where it shows up")
    for row in (0, 2):
        pair = h["shows_up"][row:row + 2]
        ch = max([para_h(e(s_["text"]), S(8.1, 11), cw2 - 64) + 34 for s_ in pair] + [56])
        need(ch + 10)
        y = state["y"]
        for j, s_ in enumerate(pair):
            cx0 = ML + j * (cw2 + 12)
            rrect(cx0, y, cw2, ch, fill=panel, r=6)
            c.setFillColor(white)
            c.setStrokeColor(line_c)
            c.circle(cx0 + 26, y - ch / 2, 14, stroke=1, fill=1)
            icon(s_["icon"], cx0 + 26, y - ch / 2, 6.5, bg=white)
            caps(s_["label"], cx0 + 52, y - 16, size=6.2)
            para(e(s_["text"]), S(8.1, 11), cx0 + 52, y - 22, cw2 - 64)
        state["y"] = y - ch - 10
    state["y"] -= 8

    section(4, "Spot it in yourself")
    sp = h["spot"]
    need(150)
    y = state["y"]
    para("Tick what feels familiar this week.", S(8.2, 11, colour=muted), ML, y, 300)
    yy = y - 20
    lw = CW * 0.6
    for it in sp["items"]:
        rrect(ML, yy, 9, 9, stroke=ink, r=2, width=0.8)
        yy -= max(para(e(it), S(8.3, 11), ML + 16, yy + 1, lw - 16), 11) + 7
    bx, bw = ML + lw + 14, CW - lw - 14
    box_h = 112
    rrect(bx, y, bw, box_h, stroke=A, r=6, width=0.9)
    th = para(e(sp["write_in_title"]).upper(), S(6.2, 8.4, "Inter-SemiBold", A), bx + 12, y - 12, bw - 24)
    for k in range(3):
        ly = y - 30 - th - k * 24
        c.setFont("Serif-Bold", 11)
        c.setFillColor(A)
        c.drawString(bx + 12, ly, str(k + 1))
        c.setStrokeColor(line_c)
        c.line(bx + 26, ly - 2, bx + bw - 12, ly - 2)
    yy = min(yy, y - box_h) - 8
    note = f"<b>{e(sp['note'])}</b> This is a reflection tool, not a diagnosis."
    nh = para_h(note, S(8, 11), CW - 24) + 16
    rrect(ML, yy, CW, nh, fill=panel, r=5)
    para(note, S(8, 11), ML + 12, yy - 8, CW - 24)
    state["y"] = yy - nh - 18
    if state["y"] - myths_h > BOTTOM:
        myths_block()
    new_page()

    # ================================ PAGE 3 =======================================================================
    tool = h["tool"]
    section(5, f"Use it: {tool['name']}")
    y = state["y"]
    y -= para(e(tool["intro"]), S(8.4, 11.6), ML, y, CW) + 10
    cols = tool["columns"]
    ex = list(tool.get("example") or [])[:len(cols)]
    ex += [""] * (len(cols) - len(ex))
    colw = CW / len(cols)
    rrect(ML, y, CW, 20, fill=P, r=4)
    for k, col in enumerate(cols):
        para(f"<b>{e(col)}</b>", S(7.4, 9.2, colour=white), ML + k * colw + 8, y - 6, colw - 12)
    y -= 20
    exh = max(para_h(e(t), S(7.4, 9.6, "Inter-Italic"), colw - 12) for t in ex) + 10
    c.setFillColor(AL)
    c.rect(ML, y - exh, CW, exh, stroke=0, fill=1)
    for k, t in enumerate(ex):
        para(e(t), S(7.4, 9.6, "Inter-Italic"), ML + k * colw + 8, y - 5, colw - 12)
    y -= exh
    c.setStrokeColor(line_c)
    c.setLineWidth(0.5)
    for _ in range(3):
        y -= 19
        c.line(ML, y, PAGE_W - ML, y)
    for k in range(1, len(cols)):
        c.line(ML + k * colw, y, ML + k * colw, y + 57 + exh)
    y -= 6
    y -= para(e(tool["footnote"]), S(6.8, 9.2, colour=muted), ML, y, CW) + 10
    state["y"] = y

    # quick win + worked example
    qw, we = h["quick_win"], h["worked_example"]
    we_txt = f"<b>{e(we['who'])} (fictional).</b> {e(we['text'])}"
    bh = max(para_h(e(qw["text"]), S(8.6, 12, colour=white), cw2 - 24) + 44,
             para_h(we_txt, S(8, 11.2), cw2 - 24) + 34)
    need(bh + 10)
    y = state["y"]
    rrect(ML, y, cw2, bh, fill=P, r=6)
    caps("5-minute quick win", ML + 12, y - 15, colour=A_ON_DARK, size=6.2)
    para(e(qw["text"]), S(8.6, 12, colour=white), ML + 12, y - 23, cw2 - 24)
    caps(qw["when"], ML + 12, y - bh + 12, colour=A_ON_DARK, size=6, space=1.6)
    rrect(wx, y, cw2, bh, stroke=line_c, r=6, width=0.6)
    caps("Worked example (fictional)", wx + 12, y - 15, colour=muted, size=6.2)
    para(we_txt, S(8, 11.2), wx + 12, y - 23, cw2 - 24)
    state["y"] = y - bh - 12

    # 06 keep it handy
    section(6, "Keep it handy")
    pc, gh = h["pocket_card"], h["get_help"]
    steps = "".join(f'<font name="Serif-Bold" color="{hex_a}">{k}</font>&nbsp;&nbsp;{e(s_)}<br/>'
                    for k, s_ in enumerate(pc["steps"], 1))
    say = f"<i>Say to yourself: “{e(pc['say'])}”</i>"
    signs = "".join(f"•&nbsp;&nbsp;{e(s_)}<br/>" for s_ in gh["signs"])
    lh_ = para_h(steps, S(8.2, 11.6), cw2 - 28) + para_h(say, S(7.8, 10.6, colour=P), cw2 - 28) + 36
    rh_ = para_h(signs, S(8, 10.8), cw2 - 12) + para_h(e(gh["first_session"]), S(7.6, 10.4, colour=muted),
                                                       cw2 - 12) + 30
    bh = max(lh_, rh_)
    need(bh + 10)
    y = state["y"]
    rrect(ML, y, cw2, bh, fill=white, stroke=P, r=8, width=0.9, dash=(3, 2))
    c.setFont("DJ", 9)
    c.setFillColor(muted)
    c.drawString(ML + cw2 - 18, y - 14, "✂")
    c.setFont("Serif-Bold", 11.5)
    c.setFillColor(P)
    c.drawString(ML + 14, y - 18, pc["title"])
    sh = para(steps, S(8.2, 11.6), ML + 14, y - 26, cw2 - 28)
    para(say, S(7.8, 10.6, colour=P), ML + 14, y - 30 - sh, cw2 - 28)
    caps("When to talk to a professional", wx, y - 8, size=6.2)
    sh = para(signs, S(8, 10.8), wx, y - 16, cw2 - 12)
    para(e(gh["first_session"]), S(7.6, 10.4, colour=muted), wx, y - 20 - sh, cw2 - 12)
    state["y"] = y - bh - 14

    if not myths_done[0]:
        myths_block()

    # collect next
    others = [o for o in (others or []) if o.get("title")][:3]
    if others:
        need(60)
        y = state["y"]
        caps(f"Collect next in the {SERIES}", ML, y, colour=muted, size=6.2)
        ow = (CW - 8 * (len(others) - 1)) / len(others)
        hts = []
        for k, o in enumerate(others):
            ox = ML + k * (ow + 8)
            body = e(o.get("promise", ""))[:110] + (f" {SERIES} Nº {int(o['number']):03d}." if o.get("number") else "")
            th = para(f'<font name="Serif-Bold" size="10.5" color="{hex_p}">{e(o["title"])}</font>'
                      f"<br/>{body}", S(7.2, 9.6, colour=muted), ox + 10, y - 10, ow - 14)
            hts.append(th)
            c.setFillColor(A)
            c.rect(ox, y - 10 - th, 2, th, stroke=0, fill=1)
        state["y"] = y - 22 - max(hts)

    # next step panel + disclaimer, kept together
    lk = links(h, brand, lead_page_url)
    body = e(panel_body(h, sensitive, language, brand))
    qs = 52
    tw = CW - 28 - len(lk) * (qs + 10)
    disc = "<b>Disclaimer:</b> " + e(crisis.disclaimer(name, language))
    dh = para_h(disc, S(6.2, 8.2, colour=muted), CW)
    offer_s, body_s = S(13.5, 16.5, "Serif-Bold", white), S(8.2, 11.4, colour=white)
    bh = max(para_h(e(brand["offer"]), offer_s, tw) + para_h(body, body_s, tw) + 52, qs + 34)
    need(bh + dh + 14)
    y = state["y"] - 4
    rrect(ML, y, CW, bh, fill=P, r=8)
    caps("Your next step", ML + 14, y - 16, colour=A_ON_DARK, size=6.2)
    t1 = para(e(brand["offer"]), offer_s, ML + 14, y - 22, tw)
    t2 = para(body, body_s, ML + 14, y - 26 - t1, tw)
    lx, ly = ML + 14, y - 38 - t1 - t2
    for label, url in lk:
        text = {"WhatsApp": f"WhatsApp {brand['whatsapp']}"}.get(label, label)
        w_ = stringWidth(text, "Inter-SemiBold", 7.6)
        c.setFont("Inter-SemiBold", 7.6)
        c.setFillColor(white)
        c.drawString(lx, ly, text)
        c.setStrokeColor(white)
        c.setLineWidth(0.4)
        c.line(lx, ly - 1.5, lx + w_, ly - 1.5)
        c.linkURL(url, (lx, ly - 3, lx + w_, ly + 8), relative=0)
        lx += w_ + 14
    for k, (label, url) in enumerate(lk):
        qx = PAGE_W - ML - 14 - (len(lk) - k) * (qs + 10) + 10
        rrect(qx - 3, y - 12, qs + 6, qs + 6, fill=white, r=3)
        qr(url, qx, y - 15, qs)
        c.linkURL(url, (qx, y - 15 - qs, qx + qs, y - 15), relative=0)
        c.setFont("Inter-SemiBold", 6.2)
        c.setFillColor(white)
        c.drawCentredString(qx + qs / 2, y - 27 - qs, label)
    para(disc, S(6.2, 8.2, colour=muted), ML, y - bh - 8, CW)
    footer()
    c.showPage()
    pages = c.getPageNumber() - 1
    c.save()
    return buf.getvalue(), pages
