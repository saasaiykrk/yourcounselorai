# Credits: end-to-end test checklist (26 Dec 2026)

Run on the real app and a real database, with a fake payment gateway and a fake AI.
Videos were real files (0:50, 2:10, 2:11, 3:00), edited by the real video worker.

**Result: 42 of 42 passed.**

## Plans and prices
- PASS: Plan prices are Learn ₹599 / ₹3,999 (final prices, 27 Dec 2026), Practice ₹999 / ₹7,999, BYOK Scale ₹1,999 / ₹14,999, and Scale ₹2,999 / ₹23,999.
- PASS: Launch Trial costs ₹599 and gives 4 credits and no reports.
- PASS: The Launch Trial actually gives 4 Growth credits and 0 AI-Guided reports.
- PASS: Anyone can buy a single AI-Guided report. Today's price is ₹199; change it in admin.

## Learn, Practice and no plan
- PASS: These start with 0 credits and get no free daily credits.
- PASS: They are offered 50 credits for ₹500 or 100 for ₹1,000, with no discount.
- PASS: They cannot buy the members' top-up.
- PASS: With no credits, an AI script is refused and the buy options are shown.
- PASS: Buying 50 credits costs ₹500 and adds 50 credits.

## What each action costs
- PASS: AI script: 1 credit.
- PASS: Remake: 1 credit.
- PASS: Free-guide PDF: 1 credit.
- PASS: Opening the PDF again: free.
- PASS: New guide version: 1 credit.
- PASS: "Write these with AI": 1 credit.
- PASS: Pasting your own script: free.

## AI video edits (2 credits a minute)
- PASS: A 0:50 video uses 2 credits.
- PASS: A 2:10 video uses 4 credits (10-second grace).
- PASS: A 2:11 video uses 6 credits.
- PASS: A 3:00 video uses 6 credits.
- PASS: When the phone reads a 2:10 file as 0:50, the server holds the missing credits (4 in all).
- PASS: A failed edit gives back every credit.
- PASS: Videos over 10 minutes are refused before upload.
- PASS: Files over 3 GB are refused.
- PASS: Not enough credits (needs 6, has 3): refused before editing, and nothing is held.
- PASS: Up to 5 new covers per reel; the 6th is refused.

## Scale and BYOK Scale
- PASS: Scale gets 4 free credits a day, and they are used first.
- PASS: Scale is offered 4 credits for ₹39 (up to 5 at once), 50 for ₹449, and 100 for ₹849 (marked best value).
- PASS: 5 top-ups cost ₹195; a 6th in one payment is refused.
- PASS: BYOK Scale gets no free credits until its key is connected, but can still buy credits.
- PASS: Once the key is connected, BYOK Scale gets 2 free credits a day, and its scripts use no credits.

## Admin
- PASS: The admin can change the top-up to 1 credit for ₹15, and the app shows the new price at once.
- PASS: The admin can add Growth credits manually.
- PASS: The admin sees the credits used for each action.

## History and renewal
- PASS: Credit history names what each credit was used for.
- PASS: When a plan ends in 6 days, the "ends soon" notice shows.
- PASS (app test): The renewal pop-up shows from 7 days before, at most once a day, and offers Renew monthly, Renew yearly, or "I'll do it later".

## Found and fixed during testing
- Credit history showed used credits as "+4". It now shows "-4", in the app and in admin.
- On the admin credits-used table, a longer video showed as two actions. It now counts as one video.
- The renewal pop-up said "6 days" when 5 were left. It now counts calendar days, matching the date shown, and says "today" or "tomorrow" near the end.
- The "Top-ups" label on the number box was cut to "To…". The box is now wider.
