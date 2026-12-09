"""YourCounselor Growth Studio - handout PDF renderer (reference implementation).

JSON in (handout.schema.json + brand-kit.schema.json) -> branded 2-3 page A4 PDF out.
Layout is locked (see README.md). Only brand and content change.

Usage:
    python3 renderer.py examples/handout-REL-PAUSE.json examples/brand-example.json out.pdf
"""
import io, json, sys, urllib.parse
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle, KeepTogether, CondPageBreak, Image as RLImage)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from xml.sax.saxutils import escape

FONT_DIR = '/usr/share/fonts/truetype/dejavu/'
pdfmetrics.registerFont(TTFont('DJ', FONT_DIR + 'DejaVuSans-Bold.ttf'))  # for the star, cross and box glyphs

W = 174  # content width in mm (A4 210 - 2 x 18)
INK = colors.HexColor('#1F2933'); GREY = colors.HexColor('#52606D'); LINE = colors.HexColor('#CBD2D9')
RED = colors.HexColor('#B42318'); REDL = colors.HexColor('#FDECEA')

DISCLAIMER = ("<b>Disclaimer:</b> Prepared with AI assistance and reviewed by {name}. For general education only; "
              "not therapy, diagnosis or medical advice. If you are in crisis, call Tele-MANAS 14416 or your local "
              "emergency number. Examples are fictional. {name} accepts no liability for how it is used.")


def _tint(hexcol, f):
    """Mix a colour with white (f=0.9 -> very light)."""
    c = colors.HexColor(hexcol)
    return colors.Color(c.red + (1 - c.red) * f, c.green + (1 - c.green) * f, c.blue + (1 - c.blue) * f)


def e(t):
    return escape(str(t or ''))


class Theme:
    def __init__(self, brand):
        self.brand = brand
        self.P1 = colors.HexColor(brand['colour_primary'])
        self.A1 = colors.HexColor(brand['colour_accent'])
        self.L1 = _tint(brand['colour_primary'], 0.9)
        self.AL = _tint(brand['colour_accent'], 0.88)
        self.hex_p = brand['colour_primary']; self.hex_a = brand['colour_accent']
        S = self.S
        self.H1 = S('h1', fontName='Helvetica-Bold', fontSize=21, leading=25, textColor=colors.white)
        self.SUB = S('sub', fontSize=10.5, leading=14.5, textColor=colors.white)
        self.H2 = S('h2', fontName='Helvetica-Bold', fontSize=13.5, leading=17, textColor=self.P1, spaceBefore=9, spaceAfter=5)
        self.P = S('p', spaceAfter=4)
        self.CELL = S('cell', fontSize=9, leading=12); self.CELLB = S('cellb', fontSize=9, leading=12, fontName='Helvetica-Bold')
        self.NUM = S('num', fontName='Helvetica-Bold', fontSize=20, leading=22, textColor=colors.white, alignment=1)
        self.PT = S('pt', fontName='Helvetica-Bold', fontSize=11, leading=14, textColor=self.P1)
        self.B = S('b', leftIndent=12, bulletIndent=2, spaceAfter=2)
        self.BC = S('bc', leftIndent=14, bulletIndent=2, spaceAfter=2, bulletFontName='DJ')
        self.MONO = S('mono', fontName='Courier', fontSize=8.5, leading=11.4)

    @staticmethod
    def S(name, **k):
        base = dict(fontName='Helvetica', fontSize=9.6, leading=13.2, textColor=INK)
        base.update(k)
        return ParagraphStyle(name, **base)


def xbox(flow, bg, border=None, pad=8, width=W):
    t = Table([[flow]], colWidths=[width * mm])
    st = [('BACKGROUND', (0, 0), (-1, -1), bg), ('LEFTPADDING', (0, 0), (-1, -1), pad), ('RIGHTPADDING', (0, 0), (-1, -1), pad),
          ('TOPPADDING', (0, 0), (-1, -1), pad - 2), ('BOTTOMPADDING', (0, 0), (-1, -1), pad - 2)]
    if border:
        st.append(('BOX', (0, 0), (-1, -1), 1, border))
    t.setStyle(TableStyle(st))
    return t


def qr(url, color, size=23 * mm):
    w = QrCodeWidget(url, barFillColor=color)
    b = w.getBounds()
    d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
    d.add(w)
    return d


def wa_link(number, text):
    return 'https://wa.me/' + number.lstrip('+') + '?text=' + urllib.parse.quote(text)


def build(handout, brand, out):
    T = Theme(brand)
    name = brand['display_name']
    kw = handout['keyword']
    story = []
    h = lambda x: [CondPageBreak(30 * mm), Paragraph(e(x), T.H2)]

    # 1. Brand header
    photo = brand.get('photo_path')
    left = []
    if photo:
        left = RLImage(photo, width=15 * mm, height=15 * mm)
    who = Paragraph(f'<font color="{T.hex_p}"><b>{e(name)}</b></font><br/><font size="8" color="#52606D">'
                    f'{e(brand.get("qualification"))}{(" • " + e(brand["registration_no"])) if brand.get("registration_no") else ""}'
                    f'{(" • " + e(brand["city"])) if brand.get("city") else ""}</font>', T.S('who', fontSize=13, leading=15))
    tag = Paragraph(f'<font color="{T.hex_a}"><b>FREE GUIDE</b></font><br/><font size="8" color="#52606D">You commented “{e(kw)}”</font>',
                    T.S('fg', fontSize=10, leading=12, alignment=2))
    row = [left or '', who, tag]
    top = Table([row], colWidths=[18 * mm, 106 * mm, 50 * mm])
    top.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
    # 2. Title band
    band = Table([[Paragraph(e(handout['title']), T.H1)], [Paragraph(e(handout['promise']), T.SUB)]], colWidths=[W * mm])
    band.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), T.P1), ('LEFTPADDING', (0, 0), (-1, -1), 12), ('RIGHTPADDING', (0, 0), (-1, -1), 12),
                              ('TOPPADDING', (0, 0), (0, 0), 12), ('BOTTOMPADDING', (0, -1), (-1, -1), 12), ('LINEBELOW', (0, -1), (-1, -1), 4, T.A1)]))
    story += [top, band, Spacer(1, 8)]

    # 3. Why now (optional)
    wn = handout.get('why_now')
    if wn and wn.get('text'):
        story += [xbox(Paragraph(f'<b>Why this matters:</b> {e(wn["text"])} <i>(Source: {e(wn.get("source"))})</i>', T.P), T.L1, T.P1), Spacer(1, 6)]

    # 4. The 4 points
    story += h('The 4 points from the Reel')
    for i, pt in enumerate(handout['points'], 1):
        star = i == 4
        body = [Paragraph(e(pt['title']) + ('  <font name="DJ" color="%s">★ MOST IMPORTANT</font>' % T.hex_a if star else ''), T.PT), Spacer(1, 2),
                Paragraph(f'<b>Why:</b> {e(pt["why"])}', T.CELL), Paragraph(f'<b>How:</b> {e(pt["how"])}', T.CELL),
                Paragraph(f'<b>Example:</b> <i>{e(pt["example"])}</i>', T.CELL)]
        inner = Table([[b] for b in body], colWidths=[(W - 20) * mm])
        inner.setStyle(TableStyle([('LEFTPADDING', (0, 0), (-1, -1), 0), ('TOPPADDING', (0, 0), (-1, -1), 1), ('BOTTOMPADDING', (0, 0), (-1, -1), 1)]))
        t = Table([[Paragraph(str(i), T.NUM), inner]], colWidths=[14 * mm, (W - 14) * mm])
        st = [('BACKGROUND', (0, 0), (0, 0), T.A1 if star else T.P1), ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('VALIGN', (0, 0), (0, 0), 'MIDDLE'),
              ('BACKGROUND', (1, 0), (1, 0), T.AL if star else T.L1), ('LEFTPADDING', (1, 0), (1, 0), 8),
              ('TOPPADDING', (0, 0), (-1, -1), 6), ('BOTTOMPADDING', (0, 0), (-1, -1), 6)]
        if star:
            st.append(('BOX', (0, 0), (-1, -1), 1.2, T.A1))
        t.setStyle(TableStyle(st))
        story += [KeepTogether([t]), Spacer(1, 5)]

    def table(rows, widths, head=True, space=0):
        data = [[Paragraph(e(c), T.CELLB if (head and i == 0) else T.CELL) for c in r] for i, r in enumerate(rows)]
        t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if head else 0)
        st = [('GRID', (0, 0), (-1, -1), 0.5, LINE), ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4)]
        if space:
            st.append(('BOTTOMPADDING', (0, 1), (-1, -1), space))
        if head:
            st.append(('BACKGROUND', (0, 0), (-1, 0), T.L1))
        t.setStyle(TableStyle(st))
        return [t, Spacer(1, 6)]

    # 5. Core tool
    ct = handout['core_tool']
    story += h(ct['heading'])
    if ct.get('intro'):
        story += [Paragraph(e(ct['intro']), T.P)]
    k = ct['kind']
    if k == 'table':
        cols = ct.get('columns') or ['Section', 'My notes']
        widths = ct.get('widths') or ([56, W - 56] if len(cols) == 2 else [W / len(cols)] * len(cols))
        story += table([cols] + ct['rows'], widths, True, ct.get('row_space', 8))
    elif k == 'checklist':
        for g in ct['groups']:
            if g.get('title'):
                story += [Paragraph(f'<b>{e(g["title"])}</b>', T.P)]
            story += [Paragraph(e(i), T.BC, bulletText='☐') for i in g['items']]
            story += [Spacer(1, 3)]
    elif k == 'numbered':
        for i, it in enumerate(ct['items'], 1):
            story += [Paragraph(f'<b>{i}.</b> {e(it)}', T.P), Spacer(1, ct.get('row_space', 14))]
    elif k == 'mono':
        story += [xbox(Paragraph(e(ct['text']).replace('\n', '<br/>'), T.MONO), T.L1, T.P1), Spacer(1, 6)]
    else:
        story += [xbox(Paragraph(e(ct['text']).replace('\n', '<br/>'), T.P), T.L1, T.P1), Spacer(1, 6)]

    # 6. Worked example
    we = handout['worked_example']
    story += h(we['heading'] + ' (fictional)')
    story += table([['Section', 'Example']] + we['rows'], [44, W - 44])

    # 7. 7-day plan
    story += h('Your 7-day action plan') + [Paragraph("Small steps, one a day. Tick each box when it's done.", T.P)]
    story += table([['Day', 'Do this', 'Time', '']] + [[f'Day {i}', d['task'], f'{d["minutes"]} min', ''] for i, d in enumerate(handout['plan7'], 1)], [18, 124, 20, 12])

    # 8. FAQ
    story += h('Questions people ask')
    for qa in handout['faq']:
        story += [KeepTogether([Paragraph(f'<font color="{T.hex_p}"><b>Q. {e(qa["q"])}</b></font>', T.P),
                                Paragraph(e(qa['a']), T.S('fa', leftIndent=10, spaceAfter=6))])]

    # 9-10. Quick win + mistakes
    story += h('5-minute quick win') + [xbox(Paragraph(e(handout['quick_win']), T.P), T.AL, T.A1), Spacer(1, 6)]
    story += h('3 common mistakes') + [xbox(Paragraph('<br/>'.join(f'<font name="DJ" color="#B42318">✗</font>  {e(m)}' for m in handout['mistakes']), T.P), REDL, RED), Spacer(1, 6)]

    # 11. Next-step panel + 13. disclaimer
    wa = wa_link(brand['whatsapp_number'], f'Hi, I got the {kw} guide and would like to know more.')
    third_url = brand.get('lead_page_url') or brand.get('website_url') or ('https://instagram.com/' + brand['instagram_handle'].lstrip('@') if brand.get('instagram_handle') else None)
    cap = T.S('cap', fontSize=8.3, leading=10.5, alignment=1, textColor=T.P1)
    cells_q, cells_c, links = [qr(wa, T.P1)], [Paragraph(f'<b>WhatsApp {e(name.split(",")[0])}</b><br/>{e(brand["whatsapp_number"])}', cap)], [f'<a href="{wa}" color="{T.hex_p}"><u>Chat on WhatsApp</u></a>']
    if brand.get('booking_url'):
        cells_q.append(qr(brand['booking_url'], T.P1)); cells_c.append(Paragraph('<b>Book a session</b><br/>Scan to choose a time', cap))
        links.append(f'<a href="{brand["booking_url"]}" color="{T.hex_p}"><u>Book a session</u></a>')
    if third_url:
        cells_q.append(qr(third_url, T.P1)); cells_c.append(Paragraph('<b>More free guides</b><br/>' + e(third_url.replace('https://', '')), cap))
        links.append(f'<a href="{third_url}" color="{T.hex_p}"><u>More free guides</u></a>')
    n = len(cells_q)
    q = Table([cells_q, cells_c], colWidths=[(W - 6) / n * mm] * n)
    q.setStyle(TableStyle([('ALIGN', (0, 0), (-1, -1), 'CENTER'), ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    head = Paragraph(f'<font color="white"><b>Your next step: {e(brand["offer_text"])}</b></font>', T.S('ch', fontSize=12.5, leading=16))
    body = Paragraph(e(handout['cta_body']), T.S('cb', fontSize=9.4, leading=13))
    lk = Paragraph('   •   '.join(links), T.S('lk', fontSize=9.4, leading=13, alignment=1))
    panel = Table([[head], [body], [q], [lk]], colWidths=[W * mm])
    panel.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), T.P1), ('BACKGROUND', (0, 1), (-1, -1), T.L1), ('BOX', (0, 0), (-1, -1), 1.2, T.P1),
                               ('LEFTPADDING', (0, 0), (-1, -1), 10), ('RIGHTPADDING', (0, 0), (-1, -1), 10), ('TOPPADDING', (0, 0), (-1, -1), 6), ('BOTTOMPADDING', (0, 0), (-1, -1), 6)]))
    disc = Paragraph(DISCLAIMER.format(name=e(name)), T.S('disc', fontSize=6.5, leading=8, textColor=GREY))
    story += [Spacer(1, 2), KeepTogether([panel, Spacer(1, 4), disc])]

    # 12. Footer
    footer_txt = f'{name}  •  WhatsApp {brand["whatsapp_number"]}' + ('  •  Made with YourCounselor' if brand.get('made_with_yc', True) else '')

    def footer(c, doc):
        c.saveState(); c.setStrokeColor(LINE); c.line(18 * mm, 14 * mm, 192 * mm, 14 * mm)
        c.setFillColor(GREY); c.setFont('Helvetica', 7)
        c.drawString(18 * mm, 10 * mm, footer_txt[:120])
        c.drawRightString(192 * mm, 10 * mm, str(doc.page)); c.restoreState()

    d = BaseDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=14 * mm, bottomMargin=18 * mm,
                        title=handout['title'], author=name)
    d.addPageTemplates([PageTemplate(frames=[Frame(18 * mm, 17 * mm, W * mm, 266 * mm, id='f')], onPage=footer)])
    d.build(story)
    return d.page


if __name__ == '__main__':
    h_json, b_json, out = sys.argv[1:4]
    pages = build(json.load(open(h_json)), json.load(open(b_json)), out)
    print(f'{out}: {pages} pages')
    if not 2 <= pages <= 3:
        print('LAYOUT_WARNING: expected 2-3 pages', file=sys.stderr)
