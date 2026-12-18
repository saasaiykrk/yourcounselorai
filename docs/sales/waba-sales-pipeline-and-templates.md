# YourCounselor: Complete WABA Communication Flow and Sales Pipeline

*Version 1.0, 18 December 2026. Sales and operations document. It covers only messages from YourCounselor to
clinicians (B2B). It holds no clinical content, and no client or case information may ever go into these
messages.*

> Nothing here has been submitted to Meta. Meta decides each template's category and whether it is approved.
> Read the platform constraints in section 9 again against Meta's current documentation before you submit.

---

## 0. Read this first: "cold" WhatsApp messages

**A real cold message on WhatsApp (to a number that never opted in to hear from YourCounselor) is not allowed,
in either category.** WhatsApp Business Policy requires opt-in before any business-initiated template. Numbers
taken from the RCI register, directories, Instagram bios, bought lists or association member lists are not
opt-ins. If we message them:

- recipients block or report us, and the number's **quality rating** falls;
- the messaging limit drops, templates get paused, and in the end the **WABA number gets restricted**;
- under India's DPDP Act 2023, a phone number is personal data, and using it for a new purpose needs consent.

Psychologists in India are a small, connected community and sales grow by word of mouth (see `BRIEF.md`). Being
reported as spam does more harm here than in almost any other market.

**Also: a first-touch sales message is Marketing, not Utility.** It has no operational trigger. Calling it Utility
does not make it Utility. Meta re-categorises such templates, or rejects them, and this hurts the account.

**So the pipeline works like this:**

```
COLD (no consent)          ──►  reach them OFF WhatsApp: webinars, talks at RCI/association events, LinkedIn,
                                 email, Instagram reels (Growth Studio), Meta click-to-WhatsApp ads, referrals
        │ they opt in (form tick box / they message us first / QR / webinar registration)
        ▼
OPTED-IN LEAD              ──►  1 Marketing template (intro), at most 1 nudge, then stop
        │ they reply / tap a button  → 24-hour service window opens (free-form replies allowed)
        ▼
ENGAGED → DEMO → SIGN-UP → FREE MONTHS → PAID  ──►  Utility templates, each triggered by a real event
```

### Opt-in sources that count (log every one of them)

| Source | How the opt-in happens | Notes |
|---|---|---|
| Click-to-WhatsApp ad (Meta) | The clinician taps the ad and sends us the first message | Best channel. Gives a free entry-point window (72 h at the time of writing; check). No template needed for the first reply. |
| Website / landing page form | An unticked checkbox: *"Send me YourCounselor updates and demo details on WhatsApp at this number."* | Store the consent text version and the timestamp. |
| Webinar registration | The same checkbox on the registration form | The registration itself makes webinar reminders Utility. The checkbox covers the later Marketing intro. |
| QR code at events / on slides | `wa.me/<number>?text=Hi, I'd like to know about YourCounselor` | Their first message is the opt-in. |
| Referral by an existing user | The user shares **our** `wa.me` link or landing page; the friend messages us | A user cannot opt in on a friend's behalf. Never ask for friends' numbers. |
| Inbound "Hi" to our number | They messaged us | Reply free-form inside the 24-hour window. |

**Never:** scraped or bought lists, the RCI register, or numbers copied from WhatsApp groups. Also never use the
clinician app's own database (registered users) for promotional messages unless they ticked the marketing opt-in.
Account messages to registered users (verification, plan status) are fine: they are Utility.

---

## 1. Business details and link library

| Item | Value |
|---|---|
| Business name | YourCounselor |
| Industry | SaaS, a clinical consultation aid for registered mental-health professionals (B2B) |
| Product | Android app: de-identified case work-ups, practice library, PDFs with the clinician's name, booking page, calendar, Growth Studio |
| Audience | RCI-registered psychologists first (L2), then counsellors/trainees (L1) and psychiatrists (L3) |
| Plans (launch defaults) | Learn ₹599/mo · ₹4,999/yr · Practice ₹999 · ₹5,999 · BYOK Scale ₹1,999 · ₹14,999 · Scale ₹2,999 · ₹19,999 |
| Free period | Learn free months (90 days by default), start the first time a verified clinician opens the app |
| Template name prefix | `yc_` |

**Link library.** Filled from the repo where the address is already known (source in brackets). None is
invented. `app.yourcounselor.in` is the API, admin and clinicians' booking-page host, and its top-level paths are
clinicians' booking slugs (`growth-studio-kit/PLAN.md`), so **do not put sales short links there**.
`yourcounselor.in` is the marketing website.

| Variable | Meaning | Value / status |
|---|---|---|
| `APP_LINK` | Google Play listing | `https://play.google.com/store/apps/details?id=com.yourcounselor.app` (package id from `mobile/android/app/build.gradle.kts`). For tracking: add `&referrer=utm_source%3Dwhatsapp%26utm_campaign%3D<template>`. Open it once to check the listing is public. |
| `WEB_APP_LINK` | Same app in the browser (for clinicians on a laptop or iPhone) | `https://app.yourcounselor.in/yc-app/` (`app/web_panel.py`) |
| `WEBSITE_LINK` | Marketing website | `https://yourcounselor.in` |
| `PRIVACY_LINK` | Privacy policy (for the opt-in form and the brochure) | `https://app.yourcounselor.in/privacy` |
| `SHORT_LINK_BASE` | Redirects for per-person button links | `https://yourcounselor.in/m/`, `/p/`, `/w/`. **Set these redirects up on the website first** (section 1, last paragraph). |
| `DEMO_BOOKING_LINK` | Calendly / Google appointment page for 20-minute demos | **Supply** |
| `DEMO_MEET_LINK` | Per-demo Google Meet link (dynamic) | Made per booking |
| `PLANS_LINK` | Public plans page | **Supply** |
| `PAYMENT_LINK` | Razorpay / funnel checkout link (dynamic, per order) | Made per order |
| `WEBINAR_LINK` | Per-webinar join link (dynamic) | Made per event |
| `RECORDING_LINK` | Webinar recording page | Per event |
| `SUPPORT_LINK` | Help centre / support form | **Supply** |
| `SUPPORT_PHONE` | Phone number for the call button (static in the template) | **Supply** |
| `BROCHURE_PDF` | One-page product PDF (document header) | **Create** (no clinical claims; see section 8) |

URL buttons: Meta allows a variable only at the **end** of a button URL. For per-person links, the template
holds a fixed base on the marketing site and the variable carries only a short code:

| Base (fixed in template) | Redirects to | Used by |
|---|---|---|
| `https://yourcounselor.in/m/{{1}}` | that demo's Google Meet link | U4, U6, U7, U10 |
| `https://yourcounselor.in/p/{{1}}` | that order's checkout (Razorpay / funnel) | U19, U20 |
| `https://yourcounselor.in/w/{{1}}` | that webinar's join link | W3, W4 |

These redirects don't exist yet. Make them on the website (or the CRM's link shortener on a sub-domain such as
`go.yourcounselor.in`, then change the three bases here) **before** you submit these templates, because Meta checks
the base URL and you cannot change it after approval without a new template.

---

## 2. Sales pipeline (CRM stages)

Set this up in the CRM (GoHighLevel / Interakt / WATI / AiSensy / Zoho, any of these works). One record per
clinician, keyed by WhatsApp number.

| # | Stage | Enters when | Leaves when | Templates fired | Owner · SLA |
|---|---|---|---|---|---|
| 0 | **Prospect (no consent)** | Added from an event, LinkedIn or email | They opt in | **None on WhatsApp.** Email / LinkedIn / in person only | Marketing |
| 1 | **Opted-in lead** | Opt-in logged (source, timestamp, consent text) | They reply, or 2 messages get no answer | M1 → (day 3) M2 | Auto |
| 2 | **Engaged** | They reply or tap a button (window open) | Demo booked / asks for the app link / goes quiet 7 days | U1, U2, U3 | Sales rep · reply in 2 working hours |
| 3 | **Demo booked** | Booking made | Demo held / no-show / cancelled | U4, U5, U6, U7, U8, U9 | Sales rep |
| 4 | **Demo done** | Rep marks it held | Signs up / declines / 14 days with no decision | U11, U12 | Sales rep · follow up within 24 h |
| 5 | **Signed up, verification pending** | Account created in the app | Verified / more information needed | U13, U14 | Ops · verify within 1 working day |
| 6 | **Free months (activated)** | Verified + opened the app (trial row starts) | Pays / free months end | U15, U16, U17 | Success |
| 7 | **Paid customer** | Payment captured (app or funnel webhook) | Plan ends without renewal | U19, U21, U22 | Success |
| 8 | **Lapsed** | Plan or free months ended, unpaid | Pays again | U18 / U23 then stop; M3 once after 30 days, only with marketing opt-in | Success |
| X | **Closed: not interested** | They say no / tap "Not now" | Re-opts in | U25 (optional) | Auto |
| X | **Opted out** | STOP / "Stop promotions" / block | Never, unless they message us again | Suppress **at once** across all tools | Auto |

**CRM fields:** `source`, `utm`, `consent_at`, `consent_text_version`, `marketing_optin (bool)`, `stage`,
`role (psychologist/counsellor/psychiatrist)`, `city`, `language`, `demo_at`, `demo_outcome`, `owner`,
`last_template`, `last_template_at`, `marketing_sends_30d`, `opted_out_at`, `plan`, `plan_ends`.
Store no RCI numbers here; verification stays inside the app.

**Rules for sending:**
- Marketing: at most **1 every 7 days**, at most **3 in total** before a lead goes to email-only nurture.
- Send between 10:00 and 19:00 IST, Monday to Saturday. Never on Sundays or holidays.
- Any STOP reply, a "Stop promotions" tap, a block, or an abusive reply → suppress everywhere at once, and log it.
- Inside an open 24-hour window, reply **free-form**. Templates are only for opening a conversation.
- Check the quality rating every week in WhatsApp Manager. If it shows yellow, stop all Marketing until it is green.

**Metrics to watch each week:** opt-ins by source · M1 reply rate · demo booking rate · show rate · demo →
sign-up · verification time · activation (first report within 7 days) · free months → paid · block rate per template.

---

## 3. Complete customer lifecycle (template inventory)

Priority: **R** = Required · **O** = Optional · **N/A** = not applicable

### Stage 1: Lead (opted in) and enquiry
| # | Event | Template | Category | Purpose | Priority |
|---|---|---|---|---|---|
| M1 | Opted-in lead, no conversation yet | `yc_lead_intro` | **MARKETING** | First introduction + demo / app options | R |
| M2 | No reply to M1 after 3 days | `yc_lead_intro_followup` | **MARKETING** | One last nudge, then stop | O |
| U1 | Website form / enquiry submitted | `yc_enquiry_received` | UTILITY | Confirms the enquiry and offers next steps | R |
| U2 | They asked for details | `yc_info_requested_details` | UTILITY | Sends the requested product details + brochure | R |

### Stage 3–4: Demo
| # | Event | Template | Category | Purpose | Priority |
|---|---|---|---|---|---|
| U3 | They asked for a demo | `yc_demo_booking_link` | UTILITY | Sends the scheduling link | R |
| U4 | Demo booked | `yc_demo_confirmed` | UTILITY | Date, time, Meet link | R |
| U5 | 24 h before | `yc_demo_reminder_24_hour` | UTILITY | Confirm or reschedule | R |
| U6 | 1 h before | `yc_demo_reminder_1_hour` | UTILITY | Join link | R |
| U7 | Demo moved | `yc_demo_rescheduled` | UTILITY | New time | R |
| U8 | Demo cancelled | `yc_demo_cancelled` | UTILITY | Confirms cancellation + rebook option | R |
| U9 | No-show | `yc_demo_missed` | UTILITY | Rebook | R |
| (U10) | 10 min before | `yc_demo_reminder_10_minute` | UTILITY | Join now | O (U6 is usually enough) |

### Stage 6: After the demo / decision
| # | Event | Template | Category | Purpose | Priority |
|---|---|---|---|---|---|
| U11 | Demo held | `yc_demo_followup_resources` | UTILITY | App link + sign-up steps, as discussed | R |
| U12 | No decision 3 days after the demo | `yc_demo_decision_pending` | UTILITY | Continue / not now / question | R |

### Stage 8: Sign-up and access (onboarding)
| # | Event | Template | Category | Purpose | Priority |
|---|---|---|---|---|---|
| U13 | Account created, registration under review | `yc_account_verification_pending` | UTILITY | Status update | R (only while manual verification is on) |
| U14 | Registration details unclear | `yc_account_info_needed` | UTILITY | Asks them to fix it in the app | R |
| U15 | Verified | `yc_account_verified` | UTILITY | Access ready; free months start when they open the app | R |
| U16 | Verified, no report written after 5 days | `yc_account_setup_help` | UTILITY | Offers a setup walkthrough | O (watch classification) |

### Stage 7: Free months → payment
| # | Event | Template | Category | Purpose | Priority |
|---|---|---|---|---|---|
| U17 | Free months end in 7 days | `yc_trial_ending_7_day` | UTILITY | Date + plans | R |
| U18 | Free months ended | `yc_trial_ended` | UTILITY | What is now locked + plans | R |
| U19 | They asked to pay outside the app | `yc_payment_link_requested` | UTILITY | Payment link for the chosen plan | R |
| U20 | Payment link unpaid after 24 h | `yc_payment_pending` | UTILITY | Reminder | O |
| U21 | Payment captured | `yc_payment_confirmed` | UTILITY | Plan, amount, valid till | R |
| U22 | Payment failed | `yc_payment_failed` | UTILITY | Retry | R |

### Stage 11: Renewal
| # | Event | Template | Category | Purpose | Priority |
|---|---|---|---|---|---|
| U23 | Prepaid plan ends in 7 days | `yc_plan_renewal_7_day` | UTILITY | Renewal date | R |
| U24 | Plan ended | `yc_plan_expired` | UTILITY | Status + renew | R |
| M3 | Lapsed 30+ days, marketing opt-in | `yc_lapsed_winback` | **MARKETING** | Come back | O |

### Stage 10: Support and closure
| # | Event | Template | Category | Purpose | Priority |
|---|---|---|---|---|---|
| U26 | Support request logged (email/form) | `yc_support_request_received` | UTILITY | Acknowledgement | R |
| U27 | Support resolved | `yc_support_request_resolved` | UTILITY | Resolution + reopen | R |
| U25 | Lead said no / closed | `yc_enquiry_closed` | UTILITY | Closes the request politely | O |

### Stage 5: Webinars (main opt-in engine)
| # | Event | Template | Category | Purpose | Priority |
|---|---|---|---|---|---|
| W1 | Registered | `yc_webinar_registered` | UTILITY | Confirmation + date | R if running webinars |
| W2 | 1 day before | `yc_webinar_reminder_1_day` | UTILITY | Reminder | R |
| W3 | 1 h before | `yc_webinar_reminder_1_hour` | UTILITY | Join link | R |
| W4 | Live now | `yc_webinar_live_now` | UTILITY | Join now | O |
| W5 | Recording ready | `yc_webinar_recording_ready` | UTILITY | Recording link | O |

**Not applicable:** physical delivery and shipping; order fulfilment beyond plan activation; requirement
diagnosis (the demo covers it); and anything that refers to clients or cases.

---

## 4. Marketing templates (opted-in leads only)

These are honestly **MARKETING**. Submit them as Marketing. They cost more per message and are limited in how
many go to each user, so send them sparingly.

### M1 · `yc_lead_intro`
- **Category:** MARKETING · **Language:** en (add `hi` / `en_IN` variants later)
- **Trigger:** A lead opted in (form checkbox, webinar opt-in, QR) and no conversation has started yet.
- **Header:** Image (optional): a clean screenshot of the app's work-up screen with **demo** text only. No real case.
- **Body:**
```
Hi {{1}}, thank you for your interest in YourCounselor.

YourCounselor is a consultation aid built for registered psychologists and counsellors in India. You type a short, de-identified case summary and get a structured work-up (history audit, safety screen, formulation, assessment and therapy options, session plan) to support your own clinical judgement.

Client names and identifiers are removed on your phone before anything is sent, and every reply is safety-checked.

Verified clinicians get {{2}} free to try the practice library. Would you like a 20-minute demo, or the app link?
```
- **Variables:** `{{1}}` = first name or "Doctor" · `{{2}}` = free period text
- **Sample values:** `{{1}}` = Ananya · `{{2}}` = 90 days
- **Footer:** `YourCounselor · for registered professionals`
- **Buttons:** Quick reply `Book a demo` · Quick reply `Send app link` · Marketing opt-out `Stop promotions`
- **Routing:** "Book a demo" → free-form reply with booking link (window open); "Send app link" → free-form with `APP_LINK`; "Stop promotions" → suppress.

### M2 · `yc_lead_intro_followup`
- **Category:** MARKETING · **Trigger:** M1 sent 3 days ago, no reply and no tap. Send only once.
- **Header:** None
- **Body:**
```
Hi {{1}}, just one follow-up on YourCounselor.

If it helps, our team can show you in 20 minutes how a de-identified case becomes a structured work-up you can review and document, so you can decide if it suits your practice.

If now is not the right time, no problem. We won't message again unless you ask.
```
- **Variables:** `{{1}}` = first name · **Sample:** Ananya
- **Footer:** None
- **Buttons:** Quick reply `Book a demo` · Quick reply `Not now` · Marketing opt-out `Stop promotions`
- **Routing:** "Not now" → stage X (closed), no further marketing.

### M3 · `yc_lapsed_winback`
- **Category:** MARKETING · **Trigger:** Plan or free months lapsed 30+ days ago, `marketing_optin = true`, no M3 sent before.
- **Header:** None
- **Body:**
```
Hi {{1}}, it has been a while since you used YourCounselor.

Since then we have added {{2}}. Your account and saved settings are still there if you would like to continue.
```
- **Variables:** `{{1}}` = first name · `{{2}}` = one real, shipped update (no claims) · **Sample:** `{{2}}` = Hindi handouts and the in-app appointment calendar
- **Footer:** None
- **Buttons:** URL `See plans` → `PLANS_LINK` · Marketing opt-out `Stop promotions`
- **Compliance note:** List only features that have shipped. Put no discount in it unless the discount is real and set in /admin.

---

## 5. Utility templates: enquiry and demo

### U1 · `yc_enquiry_received`
- **Category:** UTILITY
- **Trigger:** The clinician submitted the website/landing enquiry form with their WhatsApp number (and the consent box).
- **Purpose:** Confirms we received their enquiry and lets them choose the next step.
- **Header:** None
- **Body:**
```
Hi {{1}}, we have received your enquiry about YourCounselor on {{2}}.

Please choose how you would like to continue: a 20-minute demo with our team, the product details, or the app download link.
```
- **Variables:** `{{1}}` = first name · `{{2}}` = enquiry date
- **Sample:** Ananya · 18 Dec 2026
- **Footer:** `Reply anytime with your question`
- **Buttons:** Quick reply `Book a demo` · Quick reply `Send details` · Quick reply `Send app link`
- **Link:** None in the template; links follow as free-form replies inside the window.

### U2 · `yc_info_requested_details`
- **Category:** UTILITY
- **Trigger:** The clinician tapped "Send details" or asked for information.
- **Header:** Document: `BROCHURE_PDF` (file name `YourCounselor-overview.pdf`)
- **Body:**
```
Hi {{1}}, as requested, here are the YourCounselor details.

The attached overview explains how the app works, how client identifiers are removed on your phone, and the plans. Plans start at {{2}} a month, and verified clinicians get {{3}} free on the Learn plan.

You can download the app or book a short demo below.
```
- **Variables:** `{{1}}` = first name · `{{2}}` = lowest plan price · `{{3}}` = free period
- **Sample:** Ananya · ₹599 · 90 days
- **Footer:** None
- **Buttons:** URL `Download app` → `APP_LINK` (static) · Quick reply `Book a demo`
- **Compliance note:** Pricing is fine because they asked for it. Do not add "limited offer" or "was ₹9,999" wording, or Meta will re-categorise it as Marketing.

### U3 · `yc_demo_booking_link`
- **Category:** UTILITY
- **Trigger:** The clinician asked for a demo (tapped "Book a demo" outside an open window, or asked by email/phone).
- **Header:** None
- **Body:**
```
Hi {{1}}, thank you for requesting a YourCounselor demo.

Please pick a 20-minute slot that suits you using the button below. You will get the meeting link here as soon as it is booked.
```
- **Variables:** `{{1}}` = first name
- **Footer:** `Reply NEED HELP if no slot suits you`
- **Buttons:** URL `Choose a slot` → `DEMO_BOOKING_LINK` (static, or `.../{{1}}` with a lead code for tracking)

### U4 · `yc_demo_confirmed`
- **Category:** UTILITY · **Trigger:** A demo booking is created in the calendar.
- **Header:** None
- **Body:**
```
Hi {{1}}, your YourCounselor demo is confirmed.

Date: {{2}}
Time: {{3}} IST
Duration: 20 minutes on Google Meet

Please join from a laptop or phone. You will not need to share any client information during the demo.
```
- **Variables:** `{{1}}` = first name · `{{2}}` = date · `{{3}}` = time
- **Sample:** Ananya · Monday, 21 Dec 2026 · 4:00 PM
- **Footer:** `We'll remind you before the demo`
- **Buttons:** URL `Join meeting` → `https://yourcounselor.in/m/{{1}}` (short-link code to the Meet link) · Quick reply `Reschedule`

### U5 · `yc_demo_reminder_24_hour`
- **Category:** UTILITY · **Trigger:** 24 h before a confirmed demo (skip it if the booking was made less than 26 h before).
- **Header:** None
- **Body:**
```
Hi {{1}}, this is a reminder of your YourCounselor demo tomorrow, {{2}} at {{3}} IST.

Please confirm that you can attend, or choose Reschedule and we will help you find another time.
```
- **Variables:** `{{1}}` = first name · `{{2}}` = date · `{{3}}` = time
- **Footer:** None
- **Buttons:** Quick reply `Confirm` · Quick reply `Reschedule`
- **Routing:** Confirm → tag `demo_confirmed`. Reschedule → the rep sends the booking link free-form.

### U6 · `yc_demo_reminder_1_hour`
- **Category:** UTILITY · **Trigger:** 1 h before the demo.
- **Header:** None
- **Body:**
```
Hi {{1}}, your YourCounselor demo starts in one hour, at {{2}} IST.

Use the button below to join on Google Meet.
```
- **Variables:** `{{1}}` = first name · `{{2}}` = time
- **Footer:** `Reply NEED HELP if you can't join`
- **Buttons:** URL `Join meeting` → `https://yourcounselor.in/m/{{1}}`

### U10 · `yc_demo_reminder_10_minute` (optional)
Same as U6, with body: `Hi {{1}}, your YourCounselor demo starts in 10 minutes, at {{2}} IST. Our team is ready, so you can join whenever you are set.` Button: URL `Join now`.

### U7 · `yc_demo_rescheduled`
- **Category:** UTILITY · **Trigger:** The booking time was changed in the calendar.
- **Header:** None
- **Body:**
```
Hi {{1}}, your YourCounselor demo has been moved as requested.

New date: {{2}}
New time: {{3}} IST

The meeting link below has been updated.
```
- **Variables:** `{{1}}` name · `{{2}}` new date · `{{3}}` new time
- **Footer:** None
- **Buttons:** URL `Join meeting` → `https://yourcounselor.in/m/{{1}}` · Quick reply `Reschedule`

### U8 · `yc_demo_cancelled`
- **Category:** UTILITY · **Trigger:** The booking was cancelled (by either side).
- **Header:** None
- **Body:**
```
Hi {{1}}, your YourCounselor demo on {{2}} has been cancelled.

If you would still like to see the app, you can book a new time whenever it suits you.
```
- **Variables:** `{{1}}` name · `{{2}}` original date
- **Footer:** None
- **Buttons:** URL `Book again` → `DEMO_BOOKING_LINK`
- **Compliance note:** If **we** cancelled, add a fixed line before the last sentence: "We are sorry for the change."
  Do this as a separate template, `yc_demo_cancelled_by_team`. A variable carrying the explanation would be awkward.

### U9 · `yc_demo_missed`
- **Category:** UTILITY · **Trigger:** The rep marks the demo as a no-show, 15 min after the start time.
- **Header:** None
- **Body:**
```
Hi {{1}}, we were ready for your YourCounselor demo at {{2}} IST today but could not connect with you.

If you would still like a demo, please pick another time below.
```
- **Variables:** `{{1}}` name · `{{2}}` time
- **Footer:** None
- **Buttons:** URL `Choose a new slot` → `DEMO_BOOKING_LINK` · Quick reply `Not interested`

---

## 6. Utility templates: after the demo and onboarding

### U11 · `yc_demo_followup_resources`
- **Category:** UTILITY · **Trigger:** The rep marks the demo as held. Send within 2 h.
- **Header:** None
- **Body:**
```
Hi {{1}}, thank you for attending the YourCounselor demo today.

As discussed, here is how to get started:
1. Download the app using the button below
2. Sign up with your email and choose your role
3. Add your {{2}} registration number for verification

Once verified, your free months on the Learn plan start the first time you open the app.
```
- **Variables:** `{{1}}` name · `{{2}}` registration body (RCI / NMC / State Medical Council)
- **Sample:** Ananya · RCI
- **Footer:** `Reply NEED HELP if you get stuck`
- **Buttons:** URL `Download app` → `APP_LINK` · Quick reply `Need help`

### U12 · `yc_demo_decision_pending`
- **Category:** UTILITY · **Trigger:** 3 days after the demo, and no sign-up from that number/email. Send only once.
- **Header:** None
- **Body:**
```
Hi {{1}}, we are following up on your YourCounselor demo on {{2}}.

Would you like to go ahead with setting up your account, or do you have any questions we can answer first?
```
- **Variables:** `{{1}}` name · `{{2}}` demo date
- **Footer:** None
- **Buttons:** Quick reply `Set up my account` · Quick reply `I have a question` · Quick reply `Not now`
- **Compliance note:** This relies on a real demo having happened. Never send it to anyone who did not attend.

### U13 · `yc_account_verification_pending`
- **Category:** UTILITY · **Trigger:** A clinician account was created and registration is waiting for manual review (only while verification is on).
- **Header:** None
- **Body:**
```
Hi {{1}}, your YourCounselor account has been created and your registration details are being reviewed.

This usually takes up to {{2}}. We will message you here as soon as your access is ready.
```
- **Variables:** `{{1}}` name · `{{2}}` review time (only if ops really meets it)
- **Sample:** 1 working day
- **Footer:** None
- **Buttons:** None

### U14 · `yc_account_info_needed`
- **Category:** UTILITY · **Trigger:** The reviewer could not verify the registration details entered.
- **Header:** None
- **Body:**
```
Hi {{1}}, we could not verify the registration details on your YourCounselor account.

Please open the app and check that your {{2}} registration number and name match your certificate exactly. We will review it again once updated.
```
- **Variables:** `{{1}}` name · `{{2}}` RCI / NMC / State Medical Council
- **Footer:** `Reply NEED HELP for assistance`
- **Buttons:** Quick reply `Need help`
- **Compliance note:** Never put the registration number itself in the message (CLAUDE.md rule 5: identifier values are never returned).

### U15 · `yc_account_verified`
- **Category:** UTILITY · **Trigger:** The clinician row is verified.
- **Header:** None
- **Body:**
```
Hi {{1}}, your YourCounselor registration has been verified and your account is ready.

Your free months on the Learn plan start the first time you open the app.
```
- **Variables:** `{{1}}` name
- **Footer:** None
- **Buttons:** URL `Open the app` → `APP_LINK`

### U16 · `yc_account_setup_help` (optional)
- **Category:** UTILITY (classification risk: **REVIEW**) · **Trigger:** Verified 5+ days ago, no report and no library use.
- **Header:** None
- **Body:**
```
Hi {{1}}, your YourCounselor account was verified on {{2}}, and setup does not look complete yet.

If you would like, our team can walk you through writing your first de-identified case work-up on a short call.
```
- **Variables:** `{{1}}` name · `{{2}}` verified date
- **Footer:** None
- **Buttons:** Quick reply `Yes, help me` · Quick reply `I'm fine`
- **Compliance note:** Activation nudges sometimes get re-categorised as Marketing. If Meta does that, keep it as Marketing and send it only to users with the opt-in.

---

## 7. Utility templates: free months, payment, renewal, support

### U17 · `yc_trial_ending_7_day`
- **Category:** UTILITY · **Trigger:** The trial row's `ends_at` is 7 days away and there is no paid plan.
- **Header:** None
- **Body:**
```
Hi {{1}}, your free months on YourCounselor end on {{2}}.

To keep using the practice library after that date, please choose a plan in the app or on the plans page.
```
- **Variables:** `{{1}}` name · `{{2}}` end date · **Sample:** 18 Mar 2027
- **Footer:** None
- **Buttons:** URL `View plans` → `PLANS_LINK` · Quick reply `I have a question`

### U18 · `yc_trial_ended`
- **Category:** UTILITY · **Trigger:** The free months ended with no paid plan.
- **Header:** None
- **Body:**
```
Hi {{1}}, your free months on YourCounselor ended on {{2}}, so the practice library is now locked on your account.

Your account and settings are saved. You can choose a plan at any time to continue.
```
- **Variables:** `{{1}}` name · `{{2}}` end date
- **Footer:** None
- **Buttons:** URL `View plans` → `PLANS_LINK`

### U19 · `yc_payment_link_requested`
- **Category:** UTILITY · **Trigger:** The clinician asked to pay outside the app (UPI/funnel), and a checkout for the chosen plan was created.
- **Header:** None
- **Body:**
```
Hi {{1}}, as requested, here is the payment link for your YourCounselor plan.

Plan: {{2}}
Amount: {{3}}

Please pay using the same email you use in the app, so the plan is added to your account automatically.
```
- **Variables:** `{{1}}` name · `{{2}}` plan and period · `{{3}}` amount
- **Sample:** Practice, yearly · ₹5,999
- **Footer:** None
- **Buttons:** URL `Pay now` → `https://yourcounselor.in/p/{{1}}` (short code to the checkout)
- **Note:** The funnel webhook (`/v1/webhooks/purchase`) grants the plan by **proven email**. Say so, or support tickets will pile up.

### U20 · `yc_payment_pending` (optional)
- **Category:** UTILITY · **Trigger:** The U19 link is still unpaid after 24 h. Send once.
- **Body:**
```
Hi {{1}}, the payment for your YourCounselor {{2}} plan is still pending.

If you would still like to go ahead, you can complete it using the button below.
```
- **Footer:** `Reply NEED HELP if the payment failed`
- **Buttons:** URL `Complete payment` → `https://yourcounselor.in/p/{{1}}`

### U21 · `yc_payment_confirmed`
- **Category:** UTILITY · **Trigger:** The payment is **captured** (Razorpay webhook or funnel webhook `applied`). Never send it on "authorized".
- **Header:** None
- **Body:**
```
Hi {{1}}, we have received your payment of {{2}}. Thank you.

Plan: {{3}}
Valid until: {{4}}

Your plan is now active on your YourCounselor account.
```
- **Variables:** `{{1}}` name · `{{2}}` amount · `{{3}}` plan · `{{4}}` end date
- **Sample:** ₹5,999 · Practice (yearly) · 18 Dec 2027
- **Footer:** None
- **Buttons:** URL `Open the app` → `APP_LINK`
- **Note:** For a funnel sale that is still `pending` (no matching account), use a separate template
  `yc_payment_received_signup_pending`: "...your plan will start as soon as you sign up with {{2}}", where `{{2}}` is the masked email only (`an***@gmail.com`).

### U22 · `yc_payment_failed`
- **Category:** UTILITY · **Trigger:** A `payment.failed` event for an order this clinician started.
- **Body:**
```
Hi {{1}}, your payment of {{2}} for the YourCounselor {{3}} plan did not go through, and no amount has been taken for this attempt.

You can try again in the app. If money was deducted, it is usually reversed by your bank automatically.
```
- **Footer:** `Reply NEED HELP for assistance`
- **Buttons:** Quick reply `Need help`
- **Compliance note:** Keep "no amount has been taken" only if the failure event really means that for your gateway setup. Check with Razorpay's docs.

### U23 · `yc_plan_renewal_7_day`
- **Category:** UTILITY · **Trigger:** A prepaid plan ends in 7 days (the app reminds too; send WhatsApp only if they have not renewed in the app).
- **Body:**
```
Hi {{1}}, your YourCounselor {{2}} plan ends on {{3}}.

Plans are prepaid, so it will not renew by itself. If you renew early, the new period is added after the current one.
```
- **Buttons:** URL `Renew plan` → `PLANS_LINK`

### U24 · `yc_plan_expired`
- **Category:** UTILITY · **Trigger:** The plan end date has passed, with no renewal.
- **Body:**
```
Hi {{1}}, your YourCounselor {{2}} plan ended on {{3}}.

Your account and settings are saved. Features from your plan are locked until you renew.
```
- **Buttons:** URL `Renew plan` → `PLANS_LINK`

### U26 · `yc_support_request_received`
- **Category:** UTILITY · **Trigger:** A support request was logged by email or form (not for WhatsApp chats; reply to those free-form).
- **Body:**
```
Hi {{1}}, we have received your support request about {{2}}.

Our team will reply here. Please do not share any client names or case details in this chat.
```
- **Variables:** `{{2}}` = short topic chosen from a fixed list (Login, Payment, Verification, App issue, Other). **Never free text from the user.**
- **Buttons:** None

### U27 · `yc_support_request_resolved`
- **Category:** UTILITY · **Trigger:** The agent marks the ticket resolved.
- **Body:**
```
Hi {{1}}, your support request about {{2}} has been marked as resolved.

If the issue is still there, choose Still need help and we will reopen it.
```
- **Buttons:** Quick reply `Still need help` · Quick reply `All good`

### U25 · `yc_enquiry_closed` (optional)
- **Category:** UTILITY · **Trigger:** The lead tapped "Not now" / "Not interested", or the rep closed the record after the agreed follow-ups.
- **Body:**
```
Hi {{1}}, we have closed your YourCounselor enquiry for now, as discussed.

You can message us here anytime if you would like a demo or the app link later.
```
- **Buttons:** None

---

## 8. Utility templates: webinars

### W1 · `yc_webinar_registered`
- **Category:** UTILITY · **Trigger:** A webinar registration form was submitted.
- **Header:** Image (optional): the webinar's title card
- **Body:**
```
Hi {{1}}, your registration for "{{2}}" is confirmed.

Date: {{3}}
Time: {{4}} IST

We will send the joining link here before the session starts.
```
- **Variables:** name · webinar title · date · time
- **Sample:** Ananya · Structured case formulation in 20 minutes · Sat, 9 Jan 2027 · 11:00 AM
- **Buttons:** None (or Quick reply `Add a question`)

### W2 · `yc_webinar_reminder_1_day`
```
Hi {{1}}, this is a reminder that "{{2}}" is tomorrow at {{3}} IST.

The joining link will be sent here one hour before the session.
```
Buttons: Quick reply `I'll attend` · Quick reply `Can't make it`

### W3 · `yc_webinar_reminder_1_hour`
```
Hi {{1}}, "{{2}}" starts in one hour, at {{3}} IST.

Use the button below to join.
```
Buttons: URL `Join webinar` → `https://yourcounselor.in/w/{{1}}`

### W4 · `yc_webinar_live_now` (optional)
```
Hi {{1}}, "{{2}}" has just started. You can still join using the button below.
```
Buttons: URL `Join now` → `https://yourcounselor.in/w/{{1}}`

### W5 · `yc_webinar_recording_ready` (optional)
- **Header:** Video (optional), a short clip from the session
```
Hi {{1}}, the recording of "{{2}}" is now available for registered participants.

You can watch it until {{3}} using the button below.
```
Buttons: URL `Watch recording` → `RECORDING_LINK`
- **Compliance note:** Keep the pitch out of W1–W5. The sales offer belongs **inside** the webinar, not in these
  templates. Only someone who opted in to marketing gets M1 afterwards.

---

## 9. Validation

**Structural checks this document did** (Meta's limits as I last knew them; **re-check before submitting**:
body 1,024 characters, text header 60, footer 60, button label 25, up to 10 buttons in total, at most 2 URL
buttons and 1 phone button, URL variable only at the end):

| Check | Result |
|---|---|
| Names: lowercase, underscores, `yc_` prefix, unique | PASS |
| No body starts or ends with a variable; no two variables side by side | PASS |
| Every variable defined, with sample values | PASS (give Meta sample values for every one when you submit) |
| Bodies well under 1,024 characters; footers and button labels under 60/25 | PASS (estimated by eye; the tool will count exactly) |
| No invented URLs; every link is a named variable or a placeholder for your own domain | PASS |
| Headers only where they help (brochure doc, webinar image/video, optional M1 image) | PASS |
| Replies (CONFIRM, NEED HELP, Reschedule) imply only actions the team can really handle | **REVIEW**: wire each quick reply to a CRM action or a person before going live |
| U1–U27, W1–W5 have a real operational trigger | PASS, **as long as** each is sent only on its stated trigger |
| U16 activation nudge | **REVIEW**: may be re-categorised as Marketing |
| U2 shows prices | **REVIEW**: fine because they asked for it; keep promotional wording out |
| M1–M3 submitted as Marketing, sent only to marketing opt-ins | PASS (correct category; approval still up to Meta) |
| Current Meta limits, pricing, free-entry-point window and per-user marketing caps | **REVIEW**: verify against current Meta docs |
| No client or case information, no clinical claims ("diagnose", "detect", "treat" are never used) | PASS |

**Content rules for anyone editing these templates:**
1. The product is a **consultation and documentation aid**. Never write "diagnoses", "AI therapist", "replaces
   supervision" or "100% accurate".
2. Never put client details, case text or registration numbers into any message or variable.
3. No crisis numbers in sales messages. If a clinician's message mentions a client in danger, a human answers, and
   any number given comes only from `skill/clinical-assist/references/crisis-resources.md`.
4. No artificial urgency ("only 2 seats left", "offer ends tonight") unless it is true and the template is Marketing.

---

## 10. Gap check

| Event | Status |
|---|---|
| Initial request / opt-in | Covered (M1, U1; CTWA needs no template) |
| Acknowledgement | Covered (U1) |
| Requirement clarification | Not applicable as a template: done free-form and in the demo |
| Booking | Covered (U3) |
| Confirmation | Covered (U4) |
| Reminders | Covered (U5, U6, optional U10) |
| Rescheduling | Covered (U7) |
| Cancellation | Covered (U8; add `yc_demo_cancelled_by_team`) |
| No-show | Covered (U9) |
| Decision follow-up | Covered (U12) |
| Sign-up / access | Covered (U11, U13–U15) |
| Payment request / pending / confirmed / failed | Covered (U19–U22; add `yc_payment_received_signup_pending`) |
| Access to resources | Covered (U2 brochure, W5 recording) |
| Support / resolution | Covered (U26, U27) |
| Renewal / expiry | Covered (U17, U18, U23, U24) |
| Closure | Covered (U25) |
| Refund confirmation | **Missing (optional):** add `yc_refund_processed` if refunds are common |
| Hindi / regional language variants | **Missing:** submit `hi` versions of M1, U4–U6 and U11 once English is approved |

## 11. Launch order

1. Get the **link library** filled in and the brochure PDF made.
2. Set up the CRM stages and fields, and the opt-in checkbox on every form (log the consent text version).
3. Submit the Utility templates first, starting with the demo flow (U3–U9, U11, U12), then onboarding and payment.
4. Run a **click-to-WhatsApp ad + webinar** to collect opt-ins (no templates needed for the first reply).
5. Submit M1 and M2 as Marketing. Send to a small batch (around 50) first, check the block rate and quality rating, then widen.
