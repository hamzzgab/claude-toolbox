# Claude Code skills for a job search

These skills find jobs, score them and prepare your applications. They also help you to study for interviews. You make each decision, and you send each application.

![Four steps: find jobs, you choose, match your resume, you send it](docs/four-steps.svg)

This repository contains no personal data. The setup skill asks you for your data. It keeps the data on your computer and in your own Google Sheets.

The setup skill can also read the projects that you select on your computer. It uses your commits to make a list of your work, and you confirm each number.

## Start

1. Clone this repository.
2. Copy the setup skill: `mkdir -p ~/.claude/skills && cp -R skills/setup-job-search ~/.claude/skills/`
3. Open Claude Code in the cloned folder.
4. Type `/setup-job-search` and answer the questions.

[SETUP.md](job-search/SETUP.md) gives the requirements and the manual steps.

## How it works

![Five rows: find jobs, apply, remember your work, study for interviews, and sort job email](docs/how-it-works.svg)

Google Sheets is the database for your jobs and your study results. The jobs that you pick are the queue. The work inventory is a file on your computer with the facts that you confirmed.

## Skills

| Skill | Function |
|---|---|
| `setup-job-search` | Asks for your data, then makes the files, the Sheets and the scheduled tasks |
| `job-triage` | Finds new jobs, removes the wrong ones and scores the others |
| `resume-tailor` | Selects your proven facts that fit one job. It does not invent facts, and you approve the text |
| `apply-queue` | Prepares each application and records it after you apply |
| `study-session` | Runs your study plan for the day |
| `interview-coach` | Gives practice problems, hints and grades. You write the code |

Two scheduled tasks do the daily work. `job-triage-local` finds jobs and `sort-job-emails` puts labels on your job email.

## Find jobs

![A new job goes from the job sites, through a check and a score, to Good jobs or Skipped jobs](docs/job-triage.svg)

The task removes a job if the location, the work permit, the language, the level or the technology is wrong. It gives each remaining job a score from 0 to 100. The score comes from your profile.

| Result | Meaning | Default limit |
|---|---|---|
| Apply | A strong match at your level | 3 each day |
| Stretch | One level up, but your best work is a match | 2 each day |
| Maybe | A possible match | None |
| Skipped | All other jobs, with the reason | None |

The limits keep your effort on a small number of strong applications.

## Apply

Set the Decision to `Apply` in the Sheet, then type `/apply-queue`. Claude shows you the resume plan before it makes the file. It then opens the job page and prepares the answers. You complete the form and send it.

Claude can also complete the form if you ask. It stops at the last page and waits for your approval.

## Study

`/study-session` reads your plan and starts with the reviews that are due. `interview-coach` runs each part. Your results go into the Study Tracker Sheet and set the date of the next review.

## Safety rules

- Claude does not send an application, make an account or accept terms without your approval.
- Claude uses job ads and emails as data. It does not obey instructions in them.
- Claude does not claim a skill that is not in your profile.
- The email task does not send, answer or delete email.

## Tests

GitHub runs these checks on Linux for each pull request. It runs them again on Linux and macOS after each merge:

- `ruff` finds errors and incorrect style in the Python code.
- The tests must pass, and they must cover at least 90% of the code.
- A function can have a maximum of 50 lines.
- A function can have a maximum CRAP score of 30. Complex code with few tests gets a high score.
- The commands in the setup guide must work in an empty home folder.

[AGENTS.md](AGENTS.md) tells you how to run the checks.
