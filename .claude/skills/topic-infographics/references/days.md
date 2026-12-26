# Psychology days: highlight them a week ahead

`assets/days.json` holds 57 days (dates checked December 2026). `scripts/days.py` works out when each one falls.

## Every time the skill runs
For someone who works in psychology or wellbeing, or a page on such a topic, run this before anything else:

```bash
python3 <skill>/scripts/days.py
```

If a day falls in the next 7 days, **open your reply with it**, before the topic they asked about:

> **Coming this week: World Sleep Day, Friday 19 March (in 4 days).** I can make a page for it: "Fix the night by changing the day", as a timeline. Want it? Now, your topic...

- Two lines at most, then get on with what they asked. Don't make them answer it first.
- Several days in one week: name the main one (`*`) and list the rest in one line.
- Nothing this week: say nothing, unless a main day is within 14 days and they asked what to post.
- Mention a day once in a chat, not in every reply.
- Don't use it for unrelated work (a cash-flow page for a shop).

The skill cannot wake itself up. If they want the reminder without asking, and a scheduling tool is available, offer a weekly task (Monday morning) that runs `days.py --within 7` and sends the days with one ready idea each. Set it up only after they say yes.

## Other requests
- "What's coming?" → `days.py --within 30`, given as a short table: date, day, idea, format.
- "Give me the calendar" → `days.py --page 2027 > calendar.html`, then `build.py` as usual. `--main` for the main days only.
- "Make the pages for next month" → one page a day, main days first, different formats.

## Making a page for a day
1. **Check the date and the year's theme** with a search on the organiser's own site. Themes change yearly and many calendar sites copy old ones. If no theme is announced, don't invent one.
2. Pick one narrow idea, not the whole subject. The list gives an idea and a format; change them if you have better.
3. Start with the `day` block (date, name, one question). No "Happy ___ Day" for illness, loss or violence.
4. The page must still be useful the day after.
5. Send it at least 2 days before, with a short caption.
6. Say honestly what the day is. Some are informal or proposed (see `note` in the list); World Students' Day is Indian, not a UN day.

## Sensitive days
Suicide prevention, suicide loss, self-injury, eating disorders, violence, PTSD:
- No methods, places, notes, numbers of attempts, or body weights and measurements. No graphic or dramatic pictures.
- Never call suicide an escape, a solution, or the result of one cause. Say "died by suicide".
- Lead with what helps, how to ask, and that people do recover. Always print a checked helpline.
- For any sign of suicide the page says three things: stay with the person, call the helpline, and the emergency number if they are in danger now.
- For violence: safety first. Never advise confronting the abuser or couple sessions.

## Keeping the list right
Dates stored by year (`{"2027": "02-25"}`) are announced by the organiser each time; the script names the ones missing for a year. Look them up, add the new year, and correct anything that moved. Time to Talk Day, for example, moved to 25 February in 2027 while many calendars still showed 4 February.
