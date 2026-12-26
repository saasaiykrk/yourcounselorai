"""Builds the sample pages of the practice book: python docs/practice-book/build.py -> samples.html
Then: node docs/practice-book/render.js -> Practice-Book-Samples.pdf (and page PNGs when a folder is given)."""
import re
from pathlib import Path

HERE = Path(__file__).parent


def ic(name, size=30, color="currentColor"):
    svg = (HERE / "icons" / f"{name}.svg").read_text()
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.S)
    svg = re.sub(r'class="[^"]*"', "", svg, count=1)
    return svg.replace('width="24"', f'width="{size}"', 1).replace('height="24"', f'height="{size}"', 1) \
        .replace('stroke="currentColor"', f'stroke="{color}"', 1).strip()


def ul(items, cls=""):
    return f'<ul class="{cls}">' + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


FOOT = """<footer><img src="../../mobile/assets/brand/logo_mark.png"><b>YourCounselor</b>
<span>The Psychologist's Practice Book</span><i>{n}</i></footer>"""


def page(n, title, sub, body, cls=""):
    return f'<section class="page {cls}"><header><h1>{title}</h1><p>{sub}</p></header>' \
           f'<main>{body}</main>{FOOT.format(n=n)}</section>'


# 1 ---------------------------------------------------------------- the whole book on one page
PARTS = [
    ("compass", "Choose your path", "Pick one main way to work and one side way.", ["12 ways to practise", "Find your niche", "Degrees and registration"], "p"),
    ("rocket", "Start", "Small and safe beats big and late.", ["Your first 90 days", "Setting your fee", "First 10 clients"], "k"),
    ("sprout", "Organic marketing", "Teach one useful thing, every week.", ["LinkedIn, Instagram, Google", "Talks and referrals", "A weekly content rhythm"], "g"),
    ("megaphone", "Paid marketing", "Pay to spread only what already works.", ["Search and social ads", "Budget and tracking", "What ads must never say"], "o"),
    ("mic", "What to speak about", "Reach people before the crisis.", ["Job change, performance", "Relationships, parenting", "20 ready talk plans"], "y"),
    ("message-circle", "Enquiry to client", "Be clear, kind and never pushy.", ["The first call", "Fees and consent", "Follow-up without pressure"], "t"),
    ("door-open", "Opportunities", "Go where people already gather.", ["Schools and colleges", "Companies and sports", "Hospitals and NGOs"], "p"),
    ("trending-up", "Scale", "Move from hours to systems.", ["Groups and workshops", "Courses and supervision", "Building a team"], "k"),
    ("shield-check", "Science and safe practice", "Skill and ethics hold it all up.", ["Therapy essentials", "Risk, law and consent", "Your own wellbeing"], "g"),
    ("laptop", "Practise online", "Set up once, then focus on people.", ["The tools you need", "What they cost", "All in one: YourCounselor"], "o"),
]
stages = ["START", "GROW", "MULTIPLY"]
p1 = '<div class="path"><span><b>START</b> Parts 1–2</span><em></em><span><b>GET KNOWN</b> Parts 3–6</span><em></em>' \
     '<span><b>MULTIPLY</b> Parts 7–8</span><em></em><span><b>STAY STRONG</b> Parts 9–10</span></div><div class="g2 master">'
for i, (icn, t, idea, pts, c) in enumerate(PARTS, 1):
    p1 += f'<div class="card {c}"><div class="num">{i}</div><div><h3>{t}</h3><p class="idea">{idea}</p>{ul(pts)}</div>' \
          f'<div class="bigic">{ic(icn, 50)}</div></div>'
p1 += '</div><div class="bar">Skill gets results. Trust gets clients. <b>Systems let you grow without burning out.</b></div>'

# 2 ---------------------------------------------------------------- ways to practise
WAYS = [
    ("monitor", "Online private practice", "Individuals and couples", "you like one-to-one work and flexible hours", "Open 6 fixed slots a week", "p"),
    ("building-2", "Clinic or shared room", "Local individuals and families", "you want local trust and referrals", "Rent a room by the hour", "p"),
    ("school", "School or college", "The institution", "you enjoy young people and steady pay", "Offer one free teacher talk", "p"),
    ("briefcase", "Employee wellbeing", "Companies", "you can speak the language of work", "Pitch one 60-minute session", "k"),
    ("trophy", "Sports and performance", "Athletes, academies, artists", "you love goals, focus and pressure", "Meet one local academy coach", "k"),
    ("compass", "Career counselling", "Students, parents, professionals", "you like decisions and planning", "Learn one valid career tool", "k"),
    ("heart-handshake", "Couple and family", "Couples and families", "you stay calm between two sides", "Get specific couple training", "g"),
    ("hospital", "Hospital or rehab", "Hospital or centre", "you want complex cases and a team", "Apply, or offer visiting hours", "g"),
    ("clipboard-check", "Assessment and reports", "Clients, schools, doctors", "you are precise and test-trained", "Master 3 tests, not 30", "g"),
    ("users", "Groups and workshops", "Each participant or a host", "you enjoy a room full of people", "Run one 4-week group", "o"),
    ("mic", "Speaking and content", "Hosts, publishers, brands", "you explain things simply", "Post one idea a week", "o"),
    ("graduation-cap", "Teaching and supervision", "Institutes, junior colleagues", "you have experience to pass on", "Guest lecture once", "o"),
]
p2 = '<div class="g3 ways">'
for i, (icn, t, who, fit, first, c) in enumerate(WAYS, 1):
    p2 += f'<div class="card {c}"><div class="wh">{ic(icn, 34)}<h3>{i}. {t}</h3></div><dl><dt>WHO PAYS</dt><dd>{who}</dd>' \
          f'<dt>FITS IF</dt><dd>{fit}</dd><dt>START BY</dt><dd><b>{first}</b></dd></dl></div>'
p2 += '</div><div class="pick"><div><h3>How to choose</h3></div><div><b>1. Main way</b><p>Pays the bills. Give it most of your week.</p></div>' \
      '<div><b>2. Side way</b><p>Builds your name. Give it a few hours.</p></div>' \
      '<div><b>3. Review</b><p>Every 6 months: keep, grow or drop.</p></div></div>' \
      '<div class="note"><b>Check first:</b> your title and scope depend on your qualification and registration. ' \
      '“Clinical psychologist” needs RCI registration. For other titles, check the current NCAHP rules.</div>'

# 3 ---------------------------------------------------------------- organic vs paid
def col(c, icn, t, tag, blocks):
    s = f'<div class="card {c} vs"><div class="center">{ic(icn, 52)}<h2>{t}</h2><p class="tag">{tag}</p></div>'
    for h, items in blocks:
        s += f"<h4>{h}</h4>" + (ul(items) if isinstance(items, list) else f"<p>{items}</p>")
    return s + "</div>"
p3 = '<div class="g2 vsrow">' + col("g", "sprout", "Organic", "You earn attention with time", [
    ("What is it?", "People find you through useful content, search, talks and referrals."),
    ("Best for:", ["New psychologists with more time than money", "Building trust that lasts"]),
    ("Where to do it:", ["<b>Google Business Profile:</b> be found nearby", "<b>LinkedIn:</b> companies, schools, colleagues", "<b>Instagram and YouTube:</b> the public", "<b>Referrals:</b> doctors, schools, other therapists"]),
    ("Weekly rhythm:", ["1 short video, 1 written post", "5 real conversations", "1 talk or visit every month"]),
    ("Track:", ["Enquiries, not likes", "“How did you hear about me?”"]),
    ("Common mistakes:", ["Posting for colleagues, not clients", "Stopping after three weeks"]),
]) + '<div class="vsb">VS</div>' + col("o", "megaphone", "Paid", "You buy attention with money", [
    ("What is it?", "You pay a platform to show your message to chosen people. Also called inorganic."),
    ("Best for:", ["A clear service with open slots", "Filling a workshop or group by a date"]),
    ("Where to do it:", ["<b>Google Search ads:</b> people already looking", "<b>Instagram and Facebook ads:</b> workshops, guides", "<b>LinkedIn ads:</b> HR and leaders, costs more", "<b>Listings:</b> therapist directories"]),
    ("Before you spend:", ["A clear page and a working booking link", "One offer, one city or language", "A small test budget you can afford to lose"]),
    ("Track:", ["Cost per enquiry", "Cost per first session"]),
    ("Common mistakes:", ["Boosting random posts", "Ads that say “Are you depressed?”"]),
]) + '</div>'
p3 += '<div class="join"><h3>Use them together</h3><div class="steps">' + "".join(
    f'<div><span>{i}</span><p>{t}</p></div>' for i, t in enumerate(
        ["Post organically for 8 weeks", "See which topic brings enquiries", "Put a small budget behind that one", "Keep it only if it pays back"], 1)) + '</div></div>' \
    '<div class="note red"><b>Never, in either one:</b> client stories or testimonials, promises of a cure, fear or shame, ' \
    'or asking clients for reviews. Check your council’s current advertising rules first.</div>'

# 4 ---------------------------------------------------------------- job change
venn = f"""<svg viewBox="0 0 520 430" class="venn"><g style="mix-blend-mode:multiply">
<circle cx="180" cy="150" r="135" fill="#F9C6DA" style="mix-blend-mode:multiply"/><circle cx="340" cy="150" r="135" fill="#D9C2F3" style="mix-blend-mode:multiply"/><circle cx="260" cy="280" r="135" fill="#FFE3A6" style="mix-blend-mode:multiply"/></g>
<g text-anchor="middle" font-family="Pop"><g font-weight="800" font-size="25"><text x="133" y="100">PUSH</text><text x="387" y="100">PULL</text><text x="260" y="352">FEAR</text></g>
<g font-size="15.5"><text x="125" y="125">What am I</text><text x="125" y="145">moving from?</text><text x="395" y="125">What do I</text><text x="395" y="145">really want?</text>
<text x="260" y="374">What is deciding</text><text x="260" y="393">for me?</text></g>
<g font-weight="800" font-size="18" fill="#3F0079"><text x="260" y="190">A clear</text><text x="260" y="212">choice</text></g></g></svg>"""
p4 = f"""<div class="hook"><small>OPEN WITH</small>“Are you leaving the job, or escaping the feeling?”</div>
<div class="jc"><div class="card w"><h3>The one picture to draw</h3>{venn}</div>
<div class="stack"><div class="card p"><h3>Say these 3 points</h3><ol>
<li><b>Name the push.</b> Is it the work, the boss, the pay or exhaustion? Each needs a different answer.</li>
<li><b>Name the pull.</b> “Anything but this” is not a direction.</li>
<li><b>Notice the fear.</b> Fear can keep you stuck, or make you jump too fast.</li></ol></div>
<div class="card y"><h3>Ask the audience</h3>{ul(["If the pay stayed the same, would you still go?", "What would make you stay one more year?", "Who else does this decision affect?"])}</div></div></div>
<div class="g2 jc2"><div class="card g"><h3>Where counselling helps</h3>{ul(["Sorting feelings from facts", "Matching work with values", "Handling family pressure", "Coping with the wait, or a rejection"])}</div>
<div class="card"><table><tr><th class="bad">Don’t say</th><th class="good">Say</th></tr>
<tr><td>“You need therapy.”</td><td>“Talking it through can help.”</td></tr>
<tr><td>“Quit. Follow your passion.”</td><td>“Let’s look at your options.”</td></tr>
<tr><td>“I’ll find you the right job.”</td><td>“I’ll help you think clearly.”</td></tr></table></div></div>
<h3 class="mid">One topic, four ways to use it</h3><div class="g4">
<div class="card k">{ic("smartphone")}<b>Reel, 45 seconds</b><p>Hook, 3 points, “Save this before you resign.”</p></div>
<div class="card p">{ic("file-text")}<b>LinkedIn post</b><p>One question from above, then your view in 6 lines.</p></div>
<div class="card y">{ic("mic")}<b>Talk, 20 minutes</b><p>Draw the circles. The audience fills in their own.</p></div>
<div class="card g">{ic("presentation")}<b>Workshop, 60 minutes</b><p>For colleges and alumni groups: talk, pairs, plan.</p></div></div>
<div class="note"><b>Look deeper if you hear:</b> low mood most days, panic, poor sleep for weeks, bullying or harassment, or thoughts of self-harm.
That is no longer a career talk. Assess or refer. In crisis in India: Tele-MANAS 14416 (free, 24×7).</div>"""

# 5 ---------------------------------------------------------------- first 90 days
def phase(c, days, name, goal, left, right):
    return f'<div class="phase {c}"><div class="card w"><h4>Do this</h4>{ul(left, "tick")}</div><div class="drum"><small>{days}</small><b>{name}</b><span>{goal}</span></div>' \
           f'<div class="card w"><h4>Done when</h4>{ul(right)}</div></div>'
p5 = phase("c1", "Days 1–30", "SET UP", "Be ready for one client", [
    "Check registration and scope", "Choose one niche and one main way", "Set your fee and cancellation rule", "Write consent and privacy forms", "Find a supervisor"],
    ["You can say who you help in one sentence", "A stranger can book you without calling", "You know who to call in a crisis"]) + \
  phase("c2", "Days 31–60", "BE SEEN", "Start real conversations", [
    "Complete your Google and LinkedIn profiles", "Post twice a week on one theme", "Meet 5 doctors, schools or HR people", "Give one free talk", "Tell colleagues what you do"],
    ["8 posts are live", "10 people know who to refer", "Your first enquiries have come in"]) + \
  phase("c3", "Days 61–90", "SETTLE", "Keep what works", [
    "Ask each enquiry how they found you", "Drop the weakest channel", "Take every new case to supervision", "Offer one paid workshop or group", "Block rest time in your calendar"],
    ["You know your best source of clients", "Notes are done the same day", "You have a plan for the next 90 days"])
p5 += f"""<div class="g2 ninety"><div class="card p"><h3>{ic("clock", 26)} A balanced week</h3>
<div class="week"><i style="flex:40;background:#6A11BA">Clients</i><i style="flex:25;background:#C31B6A">Being seen</i><i style="flex:15;background:#1F6B3A">Learn</i><i style="flex:12;background:#8A4B08">Admin</i><i style="flex:8;background:#3B2A55">Rest</i></div>
<p>An example split. In month one “Clients” will be small, so use that time to be seen.</p></div>
<div class="card y"><h3>{ic("target", 26)} Find your own fee</h3><p class="formula">(monthly living cost + practice cost + tax + savings) ÷ sessions you can do well</p>
<p>Compare the answer with fees near you. Keep a few lower-fee slots if you can.</p></div></div>
<div class="bar">Ten good conversations are worth more than <b>a thousand followers.</b></div>"""

# 6 ---------------------------------------------------------------- what you need online
TOOLS = [
    ("globe", "Website", "A home you own: who you help, fees, contact", "One-page site or booking page", "Domain about ₹800–1,500 a year. Hosting about ₹2,000–5,000 a year. Freelancer build ₹15,000 and up"),
    ("map-pin", "Google profile", "People nearby can find you", "Google Business Profile", "Free"),
    ("calendar-check", "Booking", "Clients choose a time, no back and forth", "Calendly, Cal.com", "Free basic plan. Calendly paid from $10 a month"),
    ("video", "Video calls", "Private, stable sessions", "Google Meet, Zoom", "Free basic plans. Zoom Pro about ₹1,240–1,380 a month"),
    ("credit-card", "Payments", "Get paid before the session, with a receipt", "UPI, Razorpay", "Razorpay about 2% + GST a payment"),
    ("bell", "Email and reminders", "Fewer missed sessions, a work identity", "Google Workspace, WhatsApp Business", "Workspace about ₹270–325 a month + GST. WhatsApp Business app free"),
    ("file-lock", "Forms and notes", "Consent, records and privacy", "A secure notes tool, locked and backed up", "Varies"),
    ("smartphone", "Content tools", "Stay visible every week", "Canva, a video editor", "Free basic plans"),
]
journey = [("search", "Finds you"), ("globe", "Reads your page"), ("calendar-check", "Books"), ("credit-card", "Pays"), ("bell", "Gets a reminder"), ("video", "Meets you"), ("file-lock", "Notes kept safe")]
p6 = '<div class="journey">' + "".join(f'<div><span>{ic(a, 34, "#fff")}</span><b>{b}</b></div>' for a, b in journey) + '</div>'
p6 += '<table class="tools"><tr><th>You need</th><th>Why</th><th>Examples</th><th>Rough cost</th></tr>' + "".join(
    f'<tr class="r{i % 4}"><td><div>{ic(a, 30)}<b>{t}</b></div></td><td>{w}</td><td>{e}</td><td>{c}</td></tr>' for i, (a, t, w, e, c) in enumerate(TOOLS)) + '</table>'
p6 += '<div class="g3 levels">' + "".join(f'<div class="card {c}"><h3>{t}</h3><p>{d}</p></div>' for c, t, d in [
    ("g", "Week 1: go lean", "Google profile, free booking link, free video call, UPI. Almost no cost."),
    ("y", "Month 3: look settled", "Your own domain, a one-page website, work email, online payments."),
    ("k", "Month 12: grow", "A fuller website, a team calendar, proper records software, small ads.")]) + '</div>'
p6 += '<div class="note"><b>Prices are approximate</b> (checked December 2026, mostly from public guides) and change often. ' \
      'Check each company’s own page before you pay. Free plans have limits, so read their privacy terms before using them with clients.</div>'

# 7 ---------------------------------------------------------------- separate tools or one app
Y, N = f'<span class="yes">{ic("check", 24, "#1F6B3A")}</span>', f'<span class="no">{ic("x", 24, "#9A3412")}</span>'
ROWS = [
    ("A page with your name, photo and links", "Website builder", Y, "Your booking page"),
    ("Clients pick a free time", "Calendly or similar", Y, "Booking page and calendar"),
    ("Video link for each session", "Meet or Zoom", Y, "Google Meet, through your Google account"),
    ("Confirmation and reminder emails", "Booking tool", Y, "Sent for each booking"),
    ("Reel scripts, teleprompter, editing", "Canva, editor, writer", Y, "Growth Studio"),
    ("Client handouts with your name", "Design them yourself", Y, "Practice library and PDFs"),
    ("A second view on a case", "Books, supervisor", Y, "Case support. It does not replace supervision"),
    ("Collecting client fees", "UPI, Razorpay", N, "Use your own UPI or payment link"),
    ("Your own domain and full website", "Domain and hosting", N, "Add later if you need it"),
    ("Paid ads", "Google, Meta, LinkedIn", N, "Run them on each platform"),
]
p7 = '<div class="g2 ab"><div class="card y"><h2>Path A: separate tools</h2><p>Choose the best tool for each job and connect them.</p>' + \
     ul(["Full control and your own website", "Swap any part when you like", "More logins, bills and setup time"]) + \
     '</div><div class="card p"><h2>Path B: one app</h2><p>YourCounselor puts most of the daily work in one place.</p>' + \
     ul(["Booking, content and handouts together", "Made for psychologists and counsellors", "Some things still sit outside it"]) + '</div></div>'
p7 += '<table class="cmp"><tr><th>The job</th><th>Separate tools</th><th colspan="2">YourCounselor</th></tr>' + "".join(
    f'<tr><td><b>{a}</b></td><td>{b}</td><td class="m">{c}</td><td>{d}</td></tr>' for a, b, c, d in ROWS) + '</table>'
p7 += '<h3 class="mid">Start with YourCounselor in 5 steps</h3><div class="steps five">' + "".join(
    f'<div><span>{i}</span><p>{t}</p></div>' for i, t in enumerate(
        ["Sign up and get your registration verified", "Add your photo, bio and working hours", "Connect Google for Meet links", "Share your booking link everywhere", "Make your first reel in Growth Studio"], 1)) + '</div>'
p7 += '<div class="note"><b>Good to know:</b> YourCounselor publishes this book, so compare for yourself. What you get depends on the plan. ' \
      'Current plans and prices are shown in the app.</div><div class="bar">The best setup is <b>the one you will actually use every week.</b></div>'

CSS = """
@font-face{font-family:Pop;src:url(../../app/growth/fonts/Poppins-Regular.ttf);font-weight:400}
@font-face{font-family:Pop;src:url(../../app/growth/fonts/Poppins-SemiBold.ttf);font-weight:600}
@font-face{font-family:Pop;src:url(../../app/growth/fonts/Poppins-ExtraBold.ttf);font-weight:800}
@font-face{font-family:Fra;src:url(../../app/growth/fonts/Fraunces-Bold.ttf)}
@page{size:1000px 1250px;margin:0}*{box-sizing:border-box;margin:0}
body{font:400 16px/1.35 Pop;color:#1E1030;-webkit-print-color-adjust:exact}b{font-weight:600}
.page{width:1000px;height:1250px;background:#FBF8FE;position:relative;padding:26px 26px 78px;display:flex;flex-direction:column;break-after:page;overflow:hidden}
.page:before{content:"";position:absolute;left:0;top:0;right:0;height:10px;background:linear-gradient(90deg,#3F0079,#8C0FD0 55%,#E83C7D)}
header{text-align:center;margin:6px 0 14px}h1{font:64px/1.04 Fra;color:#2A0052;letter-spacing:-1px}header p{font-size:21px;color:#5A5068;margin-top:5px}
main{flex:1;display:flex;flex-direction:column;gap:13px;min-height:0}
footer{position:absolute;left:0;right:0;bottom:0;height:60px;background:#3F0079;color:#fff;display:flex;align-items:center;padding:0 26px;gap:12px;font-size:19px}
footer img{height:42px;background:#fff;border-radius:50%;padding:5px}footer span{margin-left:auto;font-size:16px;opacity:.9}footer i{font-style:normal;font-weight:800;margin-left:14px}
.card{border:2.5px solid #D9CCE8;border-radius:13px;padding:13px 16px;background:#fff}
.p{background:#F0E6FB;border-color:#B48BE0}.k{background:#FDE7F0;border-color:#EE92B7}.g{background:#E5F5EA;border-color:#7CC596}
.o{background:#FFEDDD;border-color:#F2AE72}.y{background:#FFF6DA;border-color:#EBC75A}.t{background:#E0F3F6;border-color:#79C2CE}
h2{font-weight:800;font-size:27px}h3{font-weight:800;font-size:21px;line-height:1.2}h4{font-weight:800;font-size:18px;margin:11px 0 3px}
ul,ol{padding-left:20px}li{margin:3px 0}.center{text-align:center}
.g2{display:grid;grid-template-columns:1fr 1fr;gap:13px}.g3{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.g4{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.bar{background:#2A0052;color:#fff;border-radius:12px;text-align:center;padding:13px;font-size:20px}
.note{border:2px dashed #B48BE0;border-radius:12px;padding:10px 15px;font-size:15.5px;background:#fff}.note.red{border-color:#C31B6A}
.mid{text-align:center}
.path{display:flex;align-items:center;justify-content:space-between;font-size:16px}.path span{background:#6A11BA;color:#fff;border-radius:30px;padding:9px 18px}.path b{font-weight:800}.path em{flex:1;border-top:4px dotted #B48BE0;margin:0 6px}
.master{flex:1;grid-auto-rows:1fr}.master .card{padding:6px 14px;display:grid;grid-template-columns:50px 1fr 54px;gap:12px;align-items:center}
.num{font:46px/1 Fra;color:#6A11BA;text-align:center}.idea{font-weight:600;color:#8A1450;margin:3px 0 5px;font-size:16px}.bigic{color:#3F0079}.master li{margin:1px 0}
.ways{flex:1;grid-auto-rows:1fr;gap:9px}.ways .card{padding:9px 12px}.wh{display:flex;gap:10px;align-items:center;color:#3F0079;margin-bottom:5px}.wh svg{flex:none}.wh h3{font-size:19px}
dl{display:grid;grid-template-columns:74px 1fr;gap:7px 9px;font-size:15.5px;line-height:1.28}dt{font-weight:800;font-size:12.5px;padding-top:2px;text-align:right;color:#5A5068}dd{margin:0}
.pick{display:grid;grid-template-columns:150px 1fr 1fr 1fr;gap:16px;align-items:center;background:#2A0052;color:#fff;border-radius:12px;padding:13px 18px}
.vsrow{position:relative;flex:1}.vs li,.vs p{font-size:17.5px}.vs li{margin:4.5px 0}.vs h4{margin-top:13px;font-size:19px}.vs .tag{font-weight:600;color:#5A5068}.vs h2{font:40px/1.1 Fra}
.vsb{position:absolute;left:50%;top:44px;transform:translateX(-50%) rotate(-7deg);background:#C31B6A;color:#fff;font-weight:800;font-size:27px;border-radius:12px;padding:8px 13px;border:4px solid #fff}
.join{border:2.5px solid #B48BE0;background:#fff;border-radius:13px;padding:11px 16px;display:flex;align-items:center;gap:16px}.join h3{width:120px}
.steps{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;flex:1}.steps.five{grid-template-columns:repeat(5,1fr);flex:none}
.steps div{text-align:center}.steps span{display:inline-block;width:36px;height:36px;line-height:36px;border-radius:50%;background:#6A11BA;color:#fff;font-weight:800;font-size:19px}.steps p{margin-top:4px;font-size:15.5px;line-height:1.25}
.hook{background:#2A0052;color:#fff;font:33px/1.2 Fra;text-align:center;border-radius:14px;padding:13px 18px 17px}.hook small{display:block;font:600 14px Pop;letter-spacing:2px;color:#F9C6DA;margin-bottom:3px}
.jc{display:grid;grid-template-columns:1fr 1fr;gap:13px;flex:1}.jc .w{display:flex;flex-direction:column}.jc .w h3{text-align:center}.venn{width:100%;flex:1;min-height:0}.stack{display:flex;flex-direction:column;gap:13px}.stack .card{flex:1}.stack .p{flex:1.35}.stack h3{margin-bottom:7px}.stack li{font-size:17.5px;margin:6px 0}.jc2 .g li{font-size:17.5px;margin:6px 0}
.jc2 .card{padding:12px 15px}table{border-collapse:collapse;width:100%}.jc2 td,.jc2 th{padding:6px 8px;text-align:left;font-size:15.5px;border-bottom:1.5px solid #E6DDF0;width:50%}.jc2 tr:last-child td{border:0}
.bad{background:#B3261E;color:#fff}.good{background:#1F6B3A;color:#fff}.g4 .card{font-size:15.5px;padding:11px 13px}.g4 svg{display:block;margin-bottom:4px;color:#3F0079}.g4 b{font-weight:800}
.phase{display:grid;grid-template-columns:1fr 270px 1fr;flex:1;align-items:stretch}.phase .w{border-color:#2A0052;border-width:2px;padding:9px 20px;display:flex;flex-direction:column;justify-content:center}.phase h4{margin:0 0 3px}
.phase .w:first-child{padding-right:14px}.drum{margin:-2px -9px;border-radius:135px/34px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;z-index:1;position:relative;padding-top:30px}
.drum:before{content:"";position:absolute;top:0;left:0;right:0;height:64px;border-radius:50%;background:#ffffffa0}.drum b{font-weight:800;font-size:33px}.drum small{font-size:18px;font-weight:600}.drum span{font-size:16px}
.c1 .drum{background:#F4A3C2}.c2 .drum{background:#F6CF62}.c3 .drum{background:#83CE9D}
.ninety h3 svg{vertical-align:-5px}.week{display:flex;margin:9px 0;border-radius:8px;overflow:hidden}.week i{font:600 12.5px Pop;color:#fff;text-align:center;padding:9px 0;white-space:nowrap}.formula{font-weight:600;background:#fff;border-radius:8px;padding:8px 11px;margin:8px 0}
.journey{display:flex;justify-content:space-between;position:relative;padding:2px 8px}.journey:before{content:"";position:absolute;left:60px;right:60px;top:33px;border-top:5px dotted #B48BE0}.journey div{text-align:center;width:128px;position:relative;font-size:15.5px}.journey span{display:flex;width:64px;height:64px;border-radius:50%;background:#6A11BA;margin:0 auto 5px;align-items:center;justify-content:center;border:4px solid #fff}
.tools{flex:1}.tools th,.cmp th{background:#2A0052;color:#fff;text-align:left;padding:9px 12px;font-weight:600}.tools td{padding:7px 12px;font-size:15.5px;line-height:1.28;border-bottom:3px solid #FBF8FE}.tools td div{display:flex;gap:10px;align-items:center;font-size:17px;width:172px}.tools svg{flex:none;color:#3F0079}
.r0{background:#F0E6FB}.r1{background:#FDE7F0}.r2{background:#FFF6DA}.r3{background:#E5F5EA}.levels h3{font-size:19px;margin-bottom:4px}
.cmp{flex:1;background:#fff}.cmp td{padding:6px 12px;border-bottom:1.5px solid #E6DDF0;font-size:15.5px;line-height:1.25}.cmp td:nth-child(1){width:33%}.cmp td:nth-child(2){width:22%;background:#FFF6DA}.cmp .m{width:44px;padding:0 0 0 10px;background:#F0E6FB}.cmp td:last-child{background:#F0E6FB}.cmp svg{display:block}.ab h2{font-size:24px}.ab p{margin:3px 0}
"""
pages = [
    page(1, "Practice Book on One Page", "How a new psychologist starts, gets known and grows", p1),
    page(2, "12 Ways to Practise", "Who pays, who it fits and how to begin", p2),
    page(3, "Organic vs Paid Marketing", "Two ways to be found, and when to use each", p3),
    page(4, "Job Change", "How to speak about it, so people come before the crisis", p4),
    page(5, "Your First 90 Days", "From qualified to practising, step by step", p5),
    page(6, "Your Online Practice Kit", "Follow the client’s journey and add one tool for each step", p6),
    page(7, "Separate Tools or One App?", "Two good ways to run an online practice", p7),
]
(HERE / "samples.html").write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><title>The Psychologist\'s Practice Book: sample pages</title><style>{CSS}</style><body>{"".join(pages)}</body></html>')
