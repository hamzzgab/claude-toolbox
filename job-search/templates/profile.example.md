# Profile and scoring rules

`job-triage` reads this file on each run. Replace each `<placeholder>`. Keep the section names, because the skill uses them. This file contains personal data, so keep it private.

## Candidate
- Current job: <title, employer, start date>.
- Previous jobs: <title, employer, dates>.
- Total experience: <number> years.
- Education: <degree, subject, year>.
- Permission to work: <citizen, or the permit type and end date>, in <country>. Sponsorship: <yes or no>.
- Location: <city>. <On-site, hybrid or remote>. Relocation: <yes or no>.
- Languages: <languages that you can work in>.
- Notice period: <number of weeks>.

## Skills I can claim
- Strong: <tools that you used in production for months>.
- Moderate: <tools that you used less, or a long time ago>.
- Thin: <tool>: "<the only sentence that you can truthfully say>".

## Never claim
<Tools and subjects that you did not use, with commas between them.>

## Target roles
- Titles: <job titles that you want>.
- Level: <for example, 2 to 5 years of experience>.

## Gates
Apply the gates before you score. If a job fails a gate, the verdict is Skip and the score is fixed.

| Gate | A job fails if | Score |
|---|---|---|
| Location | It is not in <country>, or you must relocate | 30 |
| Eligibility | It needs a citizenship or a clearance that you do not have | 10 |
| Language | It needs a language that you do not speak | 10 |
| Seniority | It asks for <8> or more years, or you must manage people | 35 |
| Seniority | The title is Staff, Principal, Manager, Director or Architect | 35 |
| Stack | The main tool is in "Never claim" | 30 |
| Title | It is not a job of the type that you want | 20 |

A Senior or Lead title does not fail the gate. An ad that asks for <5 to 7> years does not fail it. These jobs can only be Stretch or Skip.

## Scoring
Give each part a score from 0 to 100.

| Part | Weight | 80 to 100 | 60 to 79 | 40 to 59 | 0 to 39 |
|---|---|---|---|---|---|
| Technical | 30% | The main needs are strong skills | 1 or 2 small gaps | Large gaps | No match |
| Experience | 25% | Same field and level | Related field | Distant field | Not related |
| Culture | 15% | <the team that you want> | Mixed | Some problems | No match |
| Career | 30% | <the direction that you want> | Partly correct | No progress | A step back |

The total is the weighted sum. A total of 80 or more is Apply. A total of 70 to 79 is Maybe. A lower total is Skip.

## Must-have coverage
Use only the items that the ad requires. Count the years of experience as one item.

- Give 1 for a skill that you can claim and prove.
- Give 0.5 for a related tool or weak proof.
- Give 0 for a missing skill or a skill in "Never claim".

Coverage is the sum divided by the number of items. If coverage is less than 60%, the verdict is Skip.

## Apply conditions
All of these must be true:
- The total is 80 or more.
- Coverage is 80% or more.
- No required item is in "Never claim".
- The years of experience are a match.
- You can write one sentence that connects a real result to the job.

The limit is <3> Apply rows each day. Change the others to Maybe.

## Stretch conditions
All of these must be true:
- The title is Senior or Lead, or the ad asks for <5 to 7> years.
- You do not manage people in the job.
- Technical is 80 or more.
- Coverage is 70% or more.
- Your best results are the main need of the job.

The limit is <2> Stretch rows each day. Put the others in Skipped.

## Flags
Show these flags, but do not skip a job because of them:
- The ad is more than 30 days old.
- The contract has an end date.
- A recruiter does not name the client. The best verdict is then Maybe.

## Resume choice
- <Type of job>: `Main`.
- <Other type of job>: `<name of a different resume>`.

## Limits per run
- Read a maximum of 25 new ads.
- Stop LinkedIn if it shows a CAPTCHA.
