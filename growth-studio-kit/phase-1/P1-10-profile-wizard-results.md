# P1-10 Profile Wizard + Results Loop

## A. Profile Wizard (first 15 minutes)
- Counsellor uploads a **screenshot of their Instagram profile** (no login, no API).
- `skills/insights-reader.md` (mode `ig_profile`) extracts: handle, name field, bio text, link, follower/following/posts counts, highlights present, profile photo type (face/logo/none), grid consistency notes.
- `skills/profile-wizard.md` returns: score /100 with 8 criteria, top 3 fixes, **3 bios** (Aggressive, Clean, Premium; ≤ 150 characters each, counted), name-field suggestion with a searchable keyword (e.g. "Meera | Couples Therapist Pune"), link-in-bio = their lead page, 3 highlight ideas, profile-photo tips.
- Never invents credentials or results; uses only Brand Kit facts.
- Screenshot deleted after reading.

## B. Results Loop (weekly)
- Entry options: type numbers (views, likes, comments, keyword comments, saves, shares, follows, DMs, leads, consultations) **or** upload Reel Insights screenshots (`insights-reader` mode `reel_insights`).
- Dashboard: per Reel and per hook family; funnel **keyword comments → DMs → guide downloads (lead page) → consultations → clients**. Lead-page numbers are automatic.
- `skills/next-hook-advisor.md`: compares hook families and topics after at least 6 Reels; suggests next week's mix; one variable at a time; never claims a winner from 1 outlier.

## Acceptance checks
- [ ] Bios are ≤ 150 characters (server counts, rejects longer).
- [ ] Screenshot parse gives numbers matching the image in 9/10 test images; low confidence asks the user to confirm.
- [ ] Advisor refuses to conclude with fewer than 6 Reels of data and says why.

## Claude Code prompt
```
Implement P1-10 from growth-studio-kit/phase-1/P1-10-profile-wizard-results.md using skills/profile-
wizard.md, skills/insights-reader.md and skills/next-hook-advisor.md. Screenshots are deleted after
parsing. Build the Flutter Profile Wizard and Results screens.
```
