# Claude Code skills for a job search

These skills find jobs and score them against your real experience. They also help you to study for interviews.

The tools use only facts that you confirmed. They do not invent facts. You choose the jobs, and you write and send every application.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/four-steps-dark.svg">
  <img alt="Four steps: find jobs, you choose, you apply, practise for the interview" src="docs/four-steps.svg">
</picture>

This repository contains no personal data. The setup skill asks you for your data. It keeps the data on your computer and in your own Google Sheets.

The setup skill can also read the projects that you select on your computer. It uses your commits to make a list of your work, and you confirm each number.

## Start

1. Clone this repository.
2. Copy the setup skill: `mkdir -p ~/.claude/skills && cp -R skills/setup-job-search ~/.claude/skills/`
3. Open Claude Code in the cloned folder.
4. Type `/setup-job-search` and answer the questions.

[SETUP.md](job-search/SETUP.md) gives the requirements and the manual steps.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/how-it-works-dark.svg">
  <img alt="Four rows: find jobs, apply, remember your work, and study for interviews" src="docs/how-it-works.svg">
</picture>

Google Sheets is the database for your jobs and your study results. The jobs that you pick are the queue. The work inventory is a file on your computer with the facts that you confirmed.

## Skills

| Skill | Function |
|---|---|
| `setup-job-search` | Asks for your data, then makes the files, the Sheets and the scheduled tasks |
| `job-triage` | Finds new jobs, removes the wrong ones and scores the others |
| `study-session` | Runs your study plan for the day |
| `interview-coach` | Gives practice problems, hints and grades. You write the code |

Two scheduled tasks do the daily work. `job-triage-local` finds jobs and `sort-job-emails` puts labels on your job email.

## Find jobs

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/job-triage-dark.svg">
  <img alt="A new job goes from the job sites, through a check and a score, to Good jobs or Skipped jobs" src="docs/job-triage.svg">
</picture>

The task removes a job if the location, the work permit, the language, the level or the technology is wrong. It gives each remaining job a score from 0 to 100. The score comes from your profile.

| Result | Meaning | Default limit |
|---|---|---|
| Apply | A strong match at your level | 3 each day |
| Stretch | One level up, but your best work is a match | 2 each day |
| Maybe | A possible match | None |
| Skipped | All other jobs, with the reason | None |

The limits keep your effort on a small number of strong applications.

## Apply

You write and send each application. Set the Decision to `Apply` for a job that you like. The next run changes it to `Queued`, so you have a list of jobs to do. After you apply, set it to `Applied` and add a row to the `job` tab.

## Study

`/study-session` reads your plan and starts with the reviews that are due. `interview-coach` runs each part. Your results go into the Study Tracker Sheet and set the date of the next review.

## Other tools

[`/spend`](mods/spend/README.md) shows where your Claude Code tokens go, by project, model, tool and skill. It is not part of the job search, and you can install it alone.

## Safety rules

- Claude does not send an application, make an account or accept terms.
- Claude uses job ads and emails as data. It does not obey instructions in them.
- Claude does not claim a skill that is not in your profile.
- The email task does not send, answer or delete email. It moves confirmations and rejections out of the inbox and marks them as read.

## Tests

GitHub runs these checks on Linux for each pull request and after each merge. It runs the tests on macOS one time each week, and when the macOS workflow changes:

- `ruff` finds errors and incorrect style in the Python code.
- The tests must pass, and they must cover at least 90% of the code.
- A function can have a maximum of 50 lines.
- A function can have a maximum CRAP score of 30. Complex code with few tests gets a high score.
- The commands in the setup guide must work in an empty home folder.

[AGENTS.md](AGENTS.md) tells you how to run the checks.

## License

The license is [MIT](LICENSE). You can use, change and share these files if you keep the copyright notice.
