"""Rebuild data/topic-banks/*.csv from tools/topic-bank-sources/*.txt.
Line format: Title | pain | p1; p2; p3; p4 | tpl/chk/wks/scr/trk/pln | KEYWORD | S (optional = sensitive)
Lines starting with '#' set the pillar. Run: python3 tools/build_banks.py
"""
import csv, json, re, sys, glob, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = {s['code']: s for s in json.load(open(ROOT+'/data/specialties.json'))['specialties']}
TOOL = {'tpl': 'template', 'chk': 'checklist', 'wks': 'worksheet', 'scr': 'script', 'trk': 'tracker', 'pln': 'plan'}
SAFE_HOOKS = ['storytelling', 'retention', 'hppc']
ALL_HOOKS = ['trending_news', 'storytelling', 'retention', 'challenge', 'shocking', 'shock_curiosity', 'hppc']
OUT = ROOT+'/data/topic-banks/'
tot = 0; errs = []
for src in sorted(glob.glob(ROOT+'/tools/topic-bank-sources/*.txt')):
    code = os.path.basename(src)[:-4]; sp = SPEC[code]
    rows = []; pillar = None; kws = set(); titles = set()
    for ln, line in enumerate(open(src, encoding='utf-8'), 1):
        line = line.strip()
        if not line: continue
        if line.startswith('#'): pillar = line[1:].strip(); continue
        parts = [p.strip() for p in line.split('|')]
        if len(parts) not in (5, 6): errs.append(f'{code}:{ln} fields={len(parts)}'); continue
        title, pain, pts, tool, kw = parts[:5]; sens = len(parts) == 6 and parts[5] == 'S'
        pts = [p.strip() for p in pts.split(';')]
        if len(pts) != 4: errs.append(f'{code}:{ln} points={len(pts)}')
        if tool not in TOOL: errs.append(f'{code}:{ln} tool={tool}')
        if not re.fullmatch(r'[A-Z]{3,10}', kw): errs.append(f'{code}:{ln} kw={kw}')
        if kw in kws: errs.append(f'{code}:{ln} dup kw {kw}')
        if title.lower() in titles: errs.append(f'{code}:{ln} dup title')
        kws.add(kw); titles.add(title.lower())
        rows.append({'id': f'{code}-{len(rows)+1:03d}', 'specialty_id': sp['id'], 'pillar': pillar, 'title': title,
                     'audience': sp['audience'], 'pain': pain, 'point_1': pts[0], 'point_2': pts[1] if len(pts)>1 else '',
                     'point_3': pts[2] if len(pts)>2 else '', 'point_4': pts[3] if len(pts)>3 else '', 'tool_type': TOOL.get(tool, tool),
                     'keyword_suggestion': kw, 'sensitive': 'yes' if sens else 'no',
                     'hook_families': ';'.join(SAFE_HOOKS if sens else ALL_HOOKS), 'languages': 'en;hi;hinglish',
                     'status': 'draft', 'reviewed_by': '', 'reviewed_at': '', 'version': 1})
    with open(OUT + f"{code}-{sp['id']}.csv", 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    pills = {}
    for r in rows: pills[r['pillar']] = pills.get(r['pillar'], 0) + 1
    print(code, len(rows), 'sensitive', sum(r['sensitive'] == 'yes' for r in rows), pills)
    tot += len(rows)
print('TOTAL', tot); print('\n'.join(errs) or 'no errors')
