"""
Free guides, version 2 (owner, 13 December 2026): 2-page guides in 5 types x 4 looks, in the counsellor's own
branding or the YourCounselor series, with a booking box the counsellor sets up, in English, Hinglish or Hindi.

guide JSON (rules/schemas/guide-<type>.schema.json) + the counsellor's Brand Kit + choices → HTML (Jinja templates
in guide_templates/) → PDF (WeasyPrint, which shapes Devanagari and other Indian scripts correctly).

  Types   cheat_sheet · self_check · workbook · say_cards · myth_fact
  Looks   clean · notebook · calm · bold
  Brand   own (their colours) · yc (YourCounselor series) · mixed (their colours + "YourCounselor Verified")

Every guide has: page 1 "this is me" (hook, the idea, the 4 points from the Reel, the type's main part) and page 2
"here's a way, and I'm here" (the tool, a quick win, when to talk to a professional, the counsellor's own My take,
the booking box, the crisis line and the disclaimer). The crisis line and disclaimer come only from the register
(app/growth/crisis.py; CLAUDE.md rule 8), on every guide. Content that does not fit flows onto a 3rd page, which the
caller counts (guides.page_fix).
"""
from __future__ import annotations

import base64
import colorsys
import pathlib
import re
import urllib.parse
from functools import lru_cache

from . import crisis

HERE = pathlib.Path(__file__).resolve().parent
FONTS = HERE / "fonts"
TEMPLATES = HERE / "guide_templates"

TYPES = ("cheat_sheet", "self_check", "workbook", "say_cards", "myth_fact")
LOOKS = ("clean", "notebook", "calm", "bold")
BRANDING = ("own", "yc", "mixed")
PAGES = 2

TYPE_NAMES = {"cheat_sheet": "Cheat sheet", "self_check": "Self-check", "workbook": "Workbook",
              "say_cards": "What-to-say cards", "myth_fact": "Myth vs fact"}
LOOK_NAMES = {"clean": "Clean", "notebook": "Warm notebook", "calm": "Soft calm", "bold": "Bold magazine"}
# The topic bank's tool type suggests a guide type; the counsellor can change it.
TYPE_FOR_TOOL = {"checklist": "self_check", "worksheet": "workbook", "template": "workbook", "script": "say_cards",
                 "tracker": "workbook", "plan": "cheat_sheet"}

# YourCounselor brand colours (mobile/lib/core/theme/app_colors.dart; a test keeps them in sync).
YC = {"deep_purple": "#3F0079", "royal_purple": "#6A11BA", "brand_pink": "#E83C7D", "berry": "#C31B6A",
      "ink": "#1E1030", "muted": "#5A5068", "line": "#E6DDF0", "lavender": "#F1ECF7", "pink_tint": "#FCE6EF"}
CRISIS_RED = "#8E2A2A"

# Languages: every language a script can be written in (app/growth/languages.py). Owner, 27 Dec 2026: a Marathi
# script's guide came out in English; guides now follow the script's language, and English can always be chosen.
# Languages beyond en/hi/hinglish print their own headings (guide_labels.py) and the register's English crisis line
# and disclaimer until their translations are approved (rule 8).
from . import languages as _languages  # noqa: E402

LANGUAGES = {code: {"name": name, "on": True} for code, name in _languages.NAMES.items()}
NOT_YET = "Guides in {name} aren't available. Choose another language from the list."

# The fixed words on every guide (app mechanics, not clinical content). Hindi and Hinglish: please have a native
# speaker check these before wide use.
LABELS = {
    "en": {"free_guide": "FREE GUIDE", "you_commented": "You commented", "ideas": "The 4 ideas from the Reel",
           "most_important": "Most important", "my_take": "My take", "quick_win": "5-minute quick win",
           "get_help": "Talk to a professional if", "first_session": "Your first session",
           "book": "Book a session", "book_here": "Book here", "scan": "Scan to book", "or_whatsapp": "or WhatsApp",
           "free": "Free", "paid": "Paid", "minute_session": "{m}-minute session", "online": "Online (video)",
           "in_person": "In person", "both": "Online or in person", "default_line": "Want to talk it through? I'm here.",
           "signs": "The signs", "steps": "What to do", "say_no": "Words you can use", "tonight": "Try tonight",
           "rarely": "Rarely", "sometimes": "Sometimes", "often": "Often", "count": "Count your “Often” ticks",
           "not_diagnosis": "This is a reflection tool, not a diagnosis. Only a qualified professional can assess you.",
           "drains": "Where is my energy going?", "changes": "Small changes for the next 2 weeks",
           "plan": "My plan for this week", "reflect": "Reflect", "try_saying": "Try saying", "avoid": "Avoid",
           "own_words": "My own words", "myth": "Myth", "fact": "Fact", "helps": "What actually helps",
           "exercise": "Exercise", "made_with": "Made with YourCounselor", "series_yc": "YourCounselor Mind Series",
           "verified": "YourCounselor Verified Counsellor", "page": "page", "of": "of", "disclaimer": "Disclaimer",
           "example": "Example", "fictional": "fictional", "shows_up": "Where you'll notice it",
           "edu": "For education only; not therapy, diagnosis or medical advice", "cut": "Cut out and keep"},
    "hinglish": {"free_guide": "FREE GUIDE", "you_commented": "Aapne comment kiya", "ideas": "Reel ke 4 points",
                 "most_important": "Sabse zaroori", "my_take": "Meri baat", "quick_win": "5 minute ka quick win",
                 "get_help": "Professional se baat karein agar", "first_session": "Pehla session kaisa hota hai",
                 "book": "Session book karein", "book_here": "Yahan book karein", "scan": "Scan karke book karein",
                 "or_whatsapp": "ya WhatsApp karein", "free": "Free", "paid": "Paid",
                 "minute_session": "{m} minute ka session", "online": "Online (video)", "in_person": "Milkar",
                 "both": "Online ya milkar", "default_line": "Baat karni hai? Main yahan hoon.",
                 "signs": "Signs", "steps": "Kya karein", "say_no": "Yeh bol sakte hain", "tonight": "Aaj raat try karein",
                 "rarely": "Kabhi kabhi nahi", "sometimes": "Kabhi kabhi", "often": "Aksar",
                 "count": "“Aksar” wale ticks ginein",
                 "not_diagnosis": "Yeh sirf reflection ke liye hai, diagnosis nahi. Assessment sirf qualified professional kar sakte hain.",
                 "drains": "Meri energy kahan ja rahi hai?", "changes": "Agle 2 hafte ke chhote badlav",
                 "plan": "Is hafte ka mera plan", "reflect": "Sochiye", "try_saying": "Aise bolkar dekhein",
                 "avoid": "Na karein", "own_words": "Mere apne shabd", "myth": "Myth", "fact": "Sach",
                 "helps": "Asal mein kya madad karta hai", "exercise": "Exercise", "made_with": "Made with YourCounselor",
                 "series_yc": "YourCounselor Mind Series", "verified": "YourCounselor Verified Counsellor",
                 "page": "page", "of": "/", "disclaimer": "Disclaimer",
                 "example": "Example", "fictional": "kalpanik", "shows_up": "Yeh kahan dikhta hai",
           "edu": "Sirf jaankari ke liye; therapy, diagnosis ya medical advice nahi", "cut": "Kaatkar rakh lein"},
    "hi": {"free_guide": "मुफ़्त गाइड", "you_commented": "आपने कमेंट किया", "ideas": "रील के 4 पॉइंट",
           "most_important": "सबसे ज़रूरी", "my_take": "मेरी बात", "quick_win": "5 मिनट का छोटा कदम",
           "get_help": "किसी प्रोफ़ेशनल से बात करें अगर", "first_session": "पहला सेशन कैसा होता है",
           "book": "सेशन बुक करें", "book_here": "यहाँ बुक करें", "scan": "स्कैन करके बुक करें",
           "or_whatsapp": "या व्हाट्सऐप करें", "free": "मुफ़्त", "paid": "सशुल्क", "minute_session": "{m} मिनट का सेशन",
           "online": "ऑनलाइन (वीडियो)", "in_person": "आमने-सामने", "both": "ऑनलाइन या आमने-सामने",
           "default_line": "बात करनी है? मैं यहाँ हूँ।", "signs": "संकेत", "steps": "क्या करें",
           "say_no": "ये शब्द काम आएँगे", "tonight": "आज रात आज़माएँ", "rarely": "कभी नहीं", "sometimes": "कभी-कभी",
           "often": "अक्सर", "count": "“अक्सर” वाले टिक गिनें",
           "not_diagnosis": "यह सिर्फ़ सोचने के लिए है, निदान (डायग्नोसिस) नहीं। आकलन केवल योग्य प्रोफ़ेशनल ही कर सकते हैं।",
           "drains": "मेरी ऊर्जा कहाँ जा रही है?", "changes": "अगले 2 हफ़्तों के छोटे बदलाव", "plan": "इस हफ़्ते की मेरी योजना",
           "reflect": "सोचिए", "try_saying": "ऐसे कहकर देखें", "avoid": "ऐसा न करें", "own_words": "मेरे अपने शब्द",
           "myth": "भ्रम", "fact": "सच", "helps": "असल में क्या मदद करता है", "exercise": "अभ्यास",
           "made_with": "Made with YourCounselor", "series_yc": "YourCounselor Mind Series",
           "verified": "YourCounselor Verified Counsellor", "page": "पेज", "of": "/", "disclaimer": "अस्वीकरण",
           "example": "उदाहरण", "fictional": "काल्पनिक", "shows_up": "यह कहाँ दिखता है",
           "edu": "केवल जानकारी के लिए; थेरेपी, निदान या चिकित्सा सलाह नहीं", "cut": "काटकर रख लें"},
}


from .guide_labels import EXTRA_LABELS as _EXTRA_LABELS  # noqa: E402

LABELS.update(_EXTRA_LABELS)

class LanguageNotAvailable(ValueError):
    pass


# ---- colours ---------------------------------------------------------------------------------------------------------
def _rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _hex(rgb) -> str:
    return "#" + "".join(f"{round(max(0, min(1, v)) * 255):02X}" for v in rgb)


def _lum(rgb) -> float:
    def ch(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(_rgb(a)), _lum(_rgb(b))), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def readable_on_white(h: str, target: float = 4.5) -> str:
    """The colour, darkened (same hue) until text in it reads on white at WCAG AA. Never fails: warns by adjusting."""
    r, g, b = _rgb(h)
    hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
    while contrast(_hex(colorsys.hls_to_rgb(hh, ll, ss)), "#FFFFFF") < target and ll > 0.02:
        ll -= 0.02
    return _hex(colorsys.hls_to_rgb(hh, ll, ss))


def mix(h: str, other: str, f: float) -> str:
    a, b = _rgb(h), _rgb(other)
    return _hex(tuple(x + (y - x) * f for x, y in zip(a, b)))


def palette(brand: dict, branding: str) -> dict:
    """CSS colours for one guide. Own and mixed use the counsellor's two colours, made safe for text; yc uses ours."""
    if branding == "yc" or not brand.get("colour_primary") or not brand.get("colour_accent"):
        p, a, a_text = YC["deep_purple"], YC["brand_pink"], YC["berry"]
    else:
        p = readable_on_white(brand["colour_primary"])
        a = brand["colour_accent"].upper()
        a_text = readable_on_white(a)
    on_p = "#FFFFFF"
    return {"p": p, "a": a, "a_text": a_text, "on_p": on_p, "p_soft": mix(p, "#FFFFFF", 0.9),
            "p_line": mix(p, "#FFFFFF", 0.75), "a_soft": mix(a, "#FFFFFF", 0.85), "a_on_p": mix(a, "#FFFFFF", 0.3),
            "ink": YC["ink"], "muted": YC["muted"], "crisis": CRISIS_RED}


# ---- links and QR codes ----------------------------------------------------------------------------------------------
def wa_link(number: str, text: str) -> str:
    return "https://wa.me/" + re.sub(r"\D", "", number) + "?text=" + urllib.parse.quote(text)


def with_source(url: str, keyword: str) -> str:
    """The booking link with the guide it came from, so the counsellor can see which guides bring bookings."""
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}src=guide-{keyword.lower()}"


def qr_svg(url: str, colour: str) -> str:
    import segno
    import io
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="svg", dark=colour, light=None, border=1, xmldecl=False, svgns=True,
                                   scale=4)
    return "data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode()


def booking(guide: dict, brand: dict, booking_url: str | None, language: str, message: str | None = None) -> dict:
    """The booking box: the counsellor's line, free or paid, length, price, where; the link and its QR (their
    YourCounselor booking page when they have one, else their own booking link, else WhatsApp)."""
    lab = LABELS[language]
    kw = guide["keyword"]
    wa = wa_link(brand["whatsapp"], f"Hi, I got the {kw} guide and would like to know more.") if brand.get("whatsapp") else None
    url = booking_url or brand.get("booking_url")
    target = with_source(url, kw) if url else wa
    minutes = int(brand.get("session_minutes") or 15)
    kind = brand.get("session_kind") or "free"
    offer = (lab["free"] if kind == "free" else lab["paid"]) + " " + lab["minute_session"].format(m=minutes)
    if kind == "paid" and brand.get("session_price"):
        offer += f" · ₹{int(brand['session_price']):,}"
    return {"line": message or brand.get("guide_message") or lab["default_line"], "offer": offer,
            "mode": lab.get(brand.get("session_mode") or "online", lab["online"]), "url": target,
            "url_text": (url or "").replace("https://", "").split("?")[0], "whatsapp": brand.get("whatsapp"),
            "wa_url": wa, "is_booking": bool(url)}


def safety(brand: dict, language: str, sensitive: bool) -> dict:
    """From the register only (CLAUDE.md rule 8): the crisis line (every guide) and the disclaimer."""
    lang = language if language in ("en", "hi", "hinglish") else "en"
    country = brand.get("country")
    return {"crisis_line": crisis.short_line(lang, country),
            "disclaimer": crisis.disclaimer(brand.get("display_name", ""), lang, country),
            "sensitive": sensitive}


# ---- rendering -------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _env():
    import jinja2
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(TEMPLATES)), autoescape=True,
                             trim_blocks=True, lstrip_blocks=True)
    env.filters["md"] = lambda t: jinja2.utils.markupsafe.Markup(
        re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", str(jinja2.utils.markupsafe.escape(t or ""))))
    return env


def _safe_css(css: str):
    """Our own fixed CSS (font names and bundled file paths, no user text): not HTML-escaped, or the quotes become
    &#39; and no bundled font loads (26 Dec 2026: Hindi came out as empty boxes on the server)."""
    import jinja2
    return jinja2.utils.markupsafe.Markup(css)


# The other writing systems (Marathi uses Devanagari). Every font stack in guide.css ends with these, so each letter
# is drawn by the font that has it.
_SCRIPT_FONTS = (("Noto Sans Gujarati", "NotoSansGujarati"), ("Noto Sans Bengali", "NotoSansBengali"),
                 ("Noto Sans Tamil", "NotoSansTamil"), ("Noto Sans Telugu", "NotoSansTelugu"),
                 ("Noto Sans Kannada", "NotoSansKannada"), ("Noto Sans Malayalam", "NotoSansMalayalam"),
                 ("Noto Sans Gurmukhi", "NotoSansGurmukhi"), ("Noto Sans Oriya", "NotoSansOriya"),
                 ("Noto Sans Arabic", "NotoSansArabic"))
SCRIPT_STACK = ", ".join(f"'YC {fam}'" for fam, _ in _SCRIPT_FONTS)


def _font_faces() -> str:
    faces = [("Inter", "Inter-Regular", 400, "normal"), ("Inter", "Inter-SemiBold", 600, "normal"),
             ("Inter", "Inter-Italic", 400, "italic"), ("Poppins", "Poppins-Regular", 400, "normal"),
             ("Poppins", "Poppins-SemiBold", 600, "normal"), ("Poppins", "Poppins-ExtraBold", 800, "normal"),
             ("Kalam", "Kalam-Regular", 400, "normal"), ("Kalam", "Kalam-Bold", 700, "normal"),
             ("Fraunces", "Fraunces-Bold", 700, "normal"), ("Nunito", "Nunito-ExtraBold", 800, "normal"),
             ("Nunito Sans", "NunitoSans-Regular", 400, "normal"), ("Nunito Sans", "NunitoSans-SemiBold", 600, "normal"),
             ("Nunito Sans", "NunitoSans-Bold", 700, "normal"),
             ("Noto Sans Devanagari", "NotoSansDevanagari-Regular", 400, "normal"),
             ("Noto Sans Devanagari", "NotoSansDevanagari-SemiBold", 600, "normal"),
             ("Noto Sans Devanagari", "NotoSansDevanagari-Bold", 700, "normal"),
             ("Noto Serif Devanagari", "NotoSerifDevanagari-Bold", 700, "normal"),
             *[(fam, f"{file}-{wname}", w, "normal") for fam, file in _SCRIPT_FONTS
               for wname, w in (("Regular", 400), ("Bold", 700))]]
    # Private family names ("YC …"): a system font with the same name can never be used instead of ours,
    # so guides lay out the same on every machine.
    return "\n".join(f"@font-face {{ font-family: 'YC {fam}'; src: url('{(FONTS / (f + '.ttf')).as_uri()}'); "
                     f"font-weight: {w}; font-style: {s}; }}" for fam, f, w, s in faces)


def html(guide: dict, brand: dict, *, guide_type: str, look: str, branding: str, language: str,
         booking_url: str | None = None, photo: bytes | None = None, photo_type: str | None = None,
         sensitive: bool = False, message: str | None = None, made_with_yc: bool = True, fit: int = 0) -> str:
    """`fit` 0 = the designed layout; 1 and 2 = slightly more compact steps (see render())."""
    if guide_type not in TYPES or look not in LOOKS or branding not in BRANDING:
        raise ValueError("unknown guide type, look or branding")
    lang = LANGUAGES.get(language)
    if not lang or not lang["on"]:
        raise LanguageNotAvailable(NOT_YET.format(name=(lang or {"name": language})["name"]))
    pal = palette(brand, branding)
    book = booking(guide, brand, booking_url, language, message)
    photo_uri = (f"data:{photo_type or 'image/jpeg'};base64," + base64.b64encode(photo).decode()) if photo else None
    name = brand.get("display_name", "")
    initials = "".join(w[0] for w in re.sub(r"^(Dr|Ms|Mr|Mrs)\.?\s+", "", name).split()[:2]).upper()
    series = (brand.get("series_name") or "").strip() or (LABELS[language]["series_yc"] if branding == "yc" else
                                                          f"{LABELS[language]['free_guide'].title()}")
    return _env().get_template(f"{guide_type}.html").render(
        g=guide, b=brand, L=LABELS[language], lang=language, look=look, branding=branding, pal=pal, book=book,
        qr=qr_svg(book["url"], pal["p"]) if book["url"] else None, photo=photo_uri, initials=initials,
        series=series, safe=safety(brand, language, sensitive), font_faces=_safe_css(_font_faces()), made_with_yc=made_with_yc,
        script_fonts=_safe_css(SCRIPT_STACK), rtl=_languages.rtl(language),
        nonlatin=language not in ("en", "hinglish", "de", "fr"),
        fit=max(0, min(FIT_STEPS, fit)),
        meta=" · ".join(str(v) for v in (brand.get("qualification"), brand.get("registration_no"), brand.get("city")) if v))


def _local_only(url: str, *args, **kwargs):
    """The PDF engine may read only our bundled fonts and embedded images: never the network or other files."""
    from weasyprint import default_url_fetcher
    if url.startswith("data:") or (url.startswith("file://") and url[7:].startswith(str(FONTS))):
        return default_url_fetcher(url, *args, **kwargs)
    raise ValueError("blocked")


FIT_STEPS = 2


def render(guide: dict, brand: dict, **kw) -> tuple[bytes, int]:
    """Returns (pdf bytes, page count). A guide that runs past 2 pages (text measures a little differently between
    servers, and AI text varies in length) is drawn again up to two steps more compact; only if it still does not fit
    does the caller ask the AI to shorten it (guides.page_fix)."""
    from weasyprint import HTML
    for fit in range(FIT_STEPS + 1):
        doc = HTML(string=html(guide, brand, **kw, fit=fit), base_url=str(TEMPLATES), url_fetcher=_local_only).render()
        if len(doc.pages) <= PAGES:
            break
    return doc.write_pdf(), len(doc.pages)
