#!/usr/bin/env python3
"""Psychology and mental health days.

  days.py                  what falls in the next 7 days, and what comes after
  days.py --within 30      a longer look ahead
  days.py --year 2027      the whole year
  days.py --page 2027      a one-page calendar for build.py (send it to a file)
  --from 2027-10-01        pretend today is this date      --main   main days only
"""
import argparse
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parent.parent / "assets/days.json").read_text())
MONTHS = "January February March April May June July August September October November December".split()


def on(rule, year):
    """The date in that year, or None when the organiser has not announced it."""
    if isinstance(rule, str):
        return date(year, *map(int, rule.split("-")))
    if "nth" in rule:
        m, wd, n = rule["nth"]
        first = date(year, m, 1)
        return first + timedelta((wd - first.weekday()) % 7 + 7 * (n - 1) + rule.get("shift", 0))
    if "friday_before" in rule:
        d = date(year, *map(int, rule["friday_before"].split("-"))) - timedelta(1)
        return d - timedelta((d.weekday() - 4) % 7)
    return date(year, *map(int, rule[str(year)].split("-"))) if str(year) in rule else None


def year_list(year, main=False):
    known, unknown = [], []
    for d in DATA["days"]:
        if main and d["level"] > 1:
            continue
        s = on(d["date"], year)
        (known.append((s, s + timedelta(d["length"] - 1), d)) if s else unknown.append(d))
    return sorted(known, key=lambda t: (t[0], t[2]["level"])), unknown


def span(s, e):
    if s == e:
        return f"{s:%a} {s.day} {s:%b %Y}"
    return f"{s.day}{'' if s.month == e.month else ' ' + format(s, '%b')} to {e.day} {e:%b %Y}"


def show(s, e, d):
    star = "*" if d["level"] == 1 else " "
    print(f" {star} {span(s, e)}: {d['name']} [{d['where']}]\n     idea: {d['angle']} | format: {d['format']} | {d['note']}")


def page(year, main):
    known, unknown = year_list(year, main)
    boxes = ""
    for m in range(1, 13):
        rows = "".join(f'<p{" class=top" if d["level"] == 1 else ""}><b>{s.day}{"" if s == e else "–" + str(e.day)}</b><span>{re.sub("International", "Int’l", d["name"])}{" (UK)" if d["where"] == "uk" else ""}</span></p>'
                       for s, e, d in known if s.month == m)
        n = sum(1 for s, e, d in known if s.month == m)
        if n < 5:
            rows += "".join(f'<p class="tip"><b>Post</b><span>{t}</span></p>' for t in DATA["ideas"][m - 1][:5 - n])
        boxes += f'<div class="mon"><h3>{MONTHS[m - 1]}<small>{DATA["focus"][m - 1]}</small></h3>{rows}</div>'
    missing = f' Not announced yet: {", ".join(d["name"] for d in unknown)}.' if unknown else ""
    boxes = boxes.replace("'", "’")
    return f'<page title="Mind Days {year}" sub="Days to remember for psychology and mental health posts">\n<div class="months fill">{boxes}</div>\n' \
           f'<div class="note"><b>Plan each one a week ahead.</b> Pink dates are the main days; “Post” lines are ideas for any day. Look up the year’s theme before you post. On sensitive days, share hope and a helpline: Tele-MANAS 14416 (India, free, 24×7).</div>\n' \
           f'<p class="src">Includes India, UK and worldwide days; not all are official.{missing} Confirm moving dates with the organiser.</p>\n</page>'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--within", type=int, default=7)
    p.add_argument("--from", dest="start", type=date.fromisoformat, default=datetime.now(timezone(timedelta(hours=5, minutes=30))).date())
    p.add_argument("--year", type=int)
    p.add_argument("--page", type=int)
    p.add_argument("--main", action="store_true")
    a = p.parse_args()
    if a.page:
        return print(page(a.page, a.main))
    if a.year:
        known, unknown = year_list(a.year, a.main)
        for t in known:
            show(*t)
        for d in unknown:
            print(f"   date for {a.year} not in the list, look it up: {d['name']}")
        return
    both = [t for y in (a.start.year - 1, a.start.year, a.start.year + 1) for t in year_list(y, a.main)[0]]
    end = a.start + timedelta(a.within)
    now = [t for t in both if t[1] >= a.start and t[0] <= end]
    print(f"Today is {span(a.start, a.start)} (India time). Next {a.within} days:")
    for t in now:
        show(*t)
    if not now:
        print("   nothing in the list")
    later = [t for t in sorted(both, key=lambda t: t[0]) if t[0] > end][:3]
    print("After that: " + "; ".join(f"{d['name']}, {span(s, e)}" for s, e, d in later))
    for y in sorted({a.start.year, end.year}):
        gone = [d["name"] for d in year_list(y, a.main)[1]]
        if gone:
            print(f"Dates announced each year, missing for {y} (look them up): {', '.join(gone)}")


if __name__ == "__main__":
    main()
