# Crisis resources register — India
**Single source of truth.** Every other file points here instead of carrying its own list.

| Field | Value |
|---|---|
| Owner | **Clinical Safety Officer, Fabeminds Counselling Services** — *name to be assigned* |
| Deputy (covers leave / urgent change) | *to be assigned* |
| Last desk check | 2026-09-24 — secondary public sources (news, university and government-portal mirrors); **no live call test yet** |
| Next scheduled review | **2027-09-24** (annual), or sooner on any trigger below |
| Review cadence | Annual full review + event-triggered checks |

## Current entries
| Service | Number(s) | Scope | Status at last check | Notes |
|---|---|---|---|---|
| Emergency Response Support System (ERSS) | **112** | Police, fire, ambulance; all emergencies | Active | Also receives integrated child and women helpline routing in many states |
| Tele-MANAS (MoHFW national tele-mental-health) | **14416** · **1-800-891-4416** | 24×7, free, ~20 languages, routes to state cell | Active | Use as the primary mental-health crisis line |
| Child Helpline | **1098** | Children in distress; adults calling on a child's behalf | Active; integrated with ERSS-112 in states | Now run under Mission Vatsalya (WCD), not the former NGO "CHILDLINE" — use the name **Child Helpline 1098** |
| Women Helpline | **181** | Women affected by violence; links to One Stop Centres | Active; integrated with ERSS-112 in states | — |
| ~~KIRAN 1800-599-0019~~ | — | — | **Do not list** | Merged into Tele-MANAS (announced Feb 2024) and slated for phase-out; route to Tele-MANAS instead |

## Output rule for the skill
Give the numbers above as written. Add "(numbers verified to [last check date]; confirm local pathway)" only in documents that leave the chat (reports, handouts, app screens). Never add a number that is not in this register.

## Other countries (Growth Studio content of counsellors outside India)
Added 2026-12-25 at the owner's request, so a counsellor's reels, captions and guides show their own country's
crisis line instead of Tele-MANAS. Not used by the clinical assistant (India only). **Reviewed by a clinician on 2026-12-25** (owner's confirmation);
goes live when the PR carries the `clinician-reviewed` label. India above stays the default and is unchanged. Each row
was taken from the service's or government's public information on 2026-12-25 (desk check, no live call).
Bahrain, Kuwait and Oman: public sources disagree on a national mental-health line, so only the emergency number
is listed until one is confirmed on the ministry's own site.

| Country | Code | Emergency | Crisis line | Crisis number(s) | Hours | Source to verify |
|---|---|---|---|---|---|---|
| United Kingdom | GB | **999** | Samaritans | **116 123** | 24×7, free | samaritans.org |
| United States | US | **911** | 988 Suicide & Crisis Lifeline | **988** | 24×7 | 988lifeline.org |
| Canada | CA | **911** | 9-8-8 Suicide Crisis Helpline | **988** | 24×7 | 988.ca |
| Australia | AU | **000** | Lifeline | **13 11 14** | 24×7 | lifeline.org.au |
| Singapore | SG | **995** | Samaritans of Singapore (SOS) | **1767** | 24×7 | sos.org.sg |
| Germany | DE | **112** | TelefonSeelsorge | **0800 111 0 111** · **0800 111 0 222** | 24×7, free | telefonseelsorge.de |
| France | FR | **112** | 3114 Numéro national de prévention du suicide | **3114** | 24×7, free | 3114.fr |
| United Arab Emirates | AE | **999** | National mental support line (MOHAP) | **800 4673** | check hours | mohap.gov.ae |
| Saudi Arabia | SA | **997** | Ministry of Health psychological consultation | **920033360** | daily, set hours | moh.gov.sa |
| Qatar | QA | **999** | National Mental Health Helpline (HMC) | **16000** | check hours | hamad.qa |
| Bahrain | BH | **999** | — (emergency number only, see above) | — | — | health.gov.bh |
| Kuwait | KW | **112** | — (emergency number only, see above) | — | — | moh.gov.kw |
| Oman | OM | **9999** | — (emergency number only, see above) | — | — | moh.gov.om |

## Annual review procedure (owner)
1. Check each service on its official government portal (e.g., the Tele-MANAS portal under MoHFW; MoWCD / Mission Vatsalya; ERSS-112).
2. Place a **live test call** to each number from a mobile and a landline; record date, time, outcome.
3. Update the table, "Last desk check" (rename to "Last verified" once a live call is done) and "Next scheduled review".
4. Record the change in `CHANGELOG.md` and bump the skill's patch version.
5. Sign off: name, role, date.

## Event triggers (review within 7 days)
Government announcement of a merger, renumbering or discontinuation · a user or clinician reports a number not working · state-level change affecting Maharashtra (primary service region) · any release that adds a new helpline.

## Review log
| Date | Reviewer | Method | Changes |
|---|---|---|---|
| 2026-09-24 | Assistant (draft) | Desk check, secondary sources | CHILDLINE renamed Child Helpline 1098; KIRAN removed (merged into Tele-MANAS); register created |
| 2026-12-25 | Assistant (draft) | Desk check, public sources | "Other countries" table added (13 countries) for counsellors outside India |
| 2026-12-25 | Clinician (reviewed; owner's confirmation) | Review of the "Other countries" table | Approved |
