# Triage profile and rubric

Copy this to `~/job-search/triage/profile.md` and fill it in. The job-triage skill reads it on every run and treats it as the only source of truth for what you can claim, what rules a job out, and how to score the rest. Keep it private: it holds personal details. Delete the lines in angle brackets once filled.

## Candidate
- <Current title, employer, start date. Previous roles in one line each.> About <N> years in total.
- <Degrees, with the subject and year.>
- Work authorization: <country, visa or permit type, expiry, sponsorship needed or not>. <Countries outside this one are out of scope.>
- Location: <city>. <Hybrid, on-site or remote within which country. Relocation yes or no.>
- Languages: <working languages>.
- Notice: <immediate, or how long>.

## Skills I can claim
Only list what you can back with real work. The skill never claims anything outside this list.
- Strong: <tools and languages you used for months in production, each with something you can prove>.
- Moderate: <used, but at a smaller scale or a while ago>.
- Thin, claim only in this exact wording: <tool: "the one sentence you can honestly say">.

## Never claim
<Comma-separated list of tools and domains you have not used. An ad that needs one of these as its core is skipped; one that lists it as required counts as a gap, never a match.>

## Target roles
- <Titles you want, one per line or comma-separated.>
- Level: <for example mid, 2 to 5 years asked>. <Say how a level above should be treated.>

## Gates (run before scoring; a gate failure means Skip with the reason)
Every Skipped row still gets a score so the tab can be sorted. A gated ad gets a fixed score: eligibility 10, title filter 20, location or stack 30, seniority 35. Ads that pass the gates but are not Apply, Stretch or Maybe keep their real weighted score.

1. Location: <not in your country, or needs relocation> -> FAIL.
2. Eligibility: requires citizenship, a nationality you do not have, or a security clearance -> FAIL.
3. Language: requires a working language you do not speak -> FAIL.
4. Seniority: asks for <8+> years, or the title is Staff, Principal, Manager, Director or Architect, or the body says the role manages people -> FAIL. "Senior" and "Lead" titles and <5 to 7> years asked are not gated: they can only be **Stretch**.
5. Stack: the core of the role is a never-claim tool -> FAIL.

## Scoring (0-100 each)
| Dimension | Weight | 80-100 | 60-79 | 40-59 | 0-39 |
|---|---|---|---|---|---|
| Technical | 30% | core requirements are strong skills | 1-2 learnable gaps | big gaps | mismatch |
| Experience | 25% | same domain and level | related, clear transfer | adjacent | unrelated |
| Culture | 15% | <what you want: working model, team type> | mixed | friction | mismatch |
| Career | 30% | <the direction you want> | partly aligned | sideways | backwards |

Overall = weighted sum, rounded. Bands: **80 or more Apply**, **70 to 79 Maybe**, **under 70 Skip**.

## Must-have coverage (computed, shown on every scored row)
List the ad's required items only (not "nice to have"). The years asked counts as one item. Score each item:
- **1**: a skill you can claim, with a real result behind it.
- **0.5**: partial: a related tool or thin evidence.
- **0**: missing, or on the never-claim list. The years item is 1 if the range fits your experience, 0.5 if it asks for about one year more, 0 if it asks for more than that.
Coverage = sum divided by number of items, as a whole percent. Write it as the first line of Gaps / flags: `You meet 5 of 7 must-haves (71%)`.
Thresholds: Apply 80% or more; Stretch 70% or more; Maybe 60% or more; below 60% goes to Skip with Reason `Missing must-haves: ...`.

An ad is **Apply** only if all of these hold:
- Overall 80 or more.
- At least 80% of must-haves are skills you can claim, and none is on the never-claim list.
- The years asked fit your experience.
- You can write one specific sentence on why you fit, citing a real result.
At most **<3> Apply rows per day**. If more qualify, keep the highest and mark the rest Maybe.

**Stretch** (one level up, close match): the title is Senior or Lead (hands-on, no people management), or the ad asks for <5 to 7> years; Technical is 80 or more and at least 70% of must-haves are skills you can claim; your strongest results are the ad's core need; and you can write one sentence on why you could do it a level up. At most **<2> Stretch rows per day**; the rest go to Skipped with the label `Over today's limit`.

Flags (shown, never a veto on their own): ad older than 30 days; recruiter post with the client unnamed (capped at Maybe); "start immediately"; fixed-term contract.

Honesty rule: gaps are written plainly. A never-claim tool that the ad lists as required counts as a gap, never as a match.

## Resume choice
- <Kind of role> -> <resume variant name>.
- <Other kind of role> -> <other variant name>.
The skill writes the variant name in the Resume column. If you only have one resume, write its name here for every role.

## Sources
- Job boards, LinkedIn queries and the title filter live in `triage/sources.json`.

## Limits per run
- At most 25 new ads read in full. LinkedIn: at most 25 ads; stop on any CAPTCHA or "unusual activity" page.
