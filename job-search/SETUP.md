# Setup

The setup skill does most of this work. Do the manual steps only if you do not want to use the skill.

## Requirements

| Item | Used for | Necessary |
|---|---|---|
| Claude Code desktop app | All skills and scheduled tasks | Yes |
| Google Sheets connector | The trackers | Yes |
| Python 3.9 or later | The scripts | Yes |
| Google Drive connector | To make the Sheets and the PDF files | For the setup skill and resumes |
| Gmail connector | The email task | For email only |
| Claude in Chrome | LinkedIn, if it blocks the script | No |

The scripts use only the Python standard library.

## Use the setup skill

1. Copy the skill: `mkdir -p ~/.claude/skills && cp -R skills/setup-job-search ~/.claude/skills/`
2. Open Claude Code in the folder of this repository.
3. Type `/setup-job-search`.

The skill asks for this information:

- your name, location, work permit and languages
- your experience, and the jobs that you want
- the skills that you can prove, and the skills that you must not claim
- the companies that interest you
- your resume files and your work history
- the project folders that it can read, if you agree
- your usual answers to application questions
- the times when your computer is on

You can stop and continue later. The skill shows you each file before it saves the file.

## Let Claude read your projects

This step is optional. It helps you to find work that you forgot, and to find proof for your numbers.

1. Give the folders that contain your projects.
2. Give each email address that you use in git.
3. Select the projects that are important.

The script reads the git history and the README of each project. It does not open your other files, and it does not change them. It hides text that looks like a password or a key, but it cannot find all secrets.

**Caution:** Claude reads the output of the script. For work projects, first make sure that your employer permits this.

A commit shows that you did the work. It does not show the result. You must confirm each number before the resume skill can use it.

## Manual steps

### 1. Copy the files

Run these commands in the folder of this repository.

```bash
mkdir -p ~/job-search/{triage/state,triage/logs,research,study,applications,tools,docs} ~/.claude/skills
cp job-search/triage/fetch_jobs.py ~/job-search/triage/
cp job-search/triage/sources.example.json ~/job-search/triage/sources.json
cp job-search/tools/*.py ~/job-search/tools/
cp job-search/config.example.json ~/job-search/config.json
cp job-search/*-layout.md ~/job-search/docs/
cp job-search/templates/profile.example.md ~/job-search/triage/profile.md
cp job-search/templates/resume-inventory.example.md ~/job-search/research/resume-inventory.md
cp job-search/templates/standard-answers.example.md ~/job-search/standard-answers.md
cp job-search/templates/study-plan.example.md ~/job-search/study/study-plan.md
cp -R skills/* ~/.claude/skills/
```

**Caution:** These commands replace files that have the same names.

### 2. Complete your files

Replace each `<placeholder>` in the files that you copied. If you do not want a source in `sources.json`, delete it. Start with `profile.md`, because all scores come from it. Put a tool in "Never claim" if you cannot answer questions about it.

In `sources.json`, get the `geo_id` from LinkedIn. Search for jobs in your area, then copy the number after `geoId=` in the address bar.

In `config.json`, the two role markers are the first words of two paragraphs in your resume. The first marker starts your current job. The second marker starts the job before it.

### 3. Test the script

```bash
cd ~/job-search/triage
echo '{"keys": []}' > state/seen.json
python3 fetch_jobs.py --days 7 --seen state/seen.json --out state/test.json
```

The output shows the number of new jobs and the sources that failed.

### 4. Make the Sheets

Make the Application Tracker from [sheet-layout.md](sheet-layout.md). If you want to study, also make the Study Tracker from [study-tracker-layout.md](study-tracker-layout.md). Put the two Sheet IDs in `config.json`.

### 5. Prepare Gmail

1. Make these labels: `Jobs/Updates`, `Jobs/Applied`, `Jobs/Interview`, `Jobs/Rejected` and `Jobs/Offer`.
2. Make a filter that finds your job email, for example `"your application" OR "thank you for applying" OR from:greenhouse.io`.
3. Set the filter to apply the label `Jobs/Updates`.
4. Do not select "Skip the Inbox".

### 6. Make the scheduled tasks

Ask Claude to make a scheduled task from each file.

| File | Suggested times |
|---|---|
| `scheduled-tasks/job-triage-local/SKILL.md` | 09:30, 13:30 and 18:30 |
| `scheduled-tasks/sort-job-emails/SKILL.md` | 08:00 |

The job task stops after one good run each day. The other times are for days when the computer was off.

### 7. Do a full test

Type `/job-triage --limit 5 --no-gmail`. Make sure that the Sheet has new rows, and that the last row in `Runs` shows `done`.

## If there is a problem

| Problem | Solution |
|---|---|
| The script tells you that the `--seen` file is missing or old | Make the file again (step 3) |
| LinkedIn shows `partial` or `FAILED` | Wait for the next run, or connect Claude in Chrome |
| Claude cannot read the Sheet | Turn on the Google Sheets connector |
| A score is wrong | Correct `profile.md` |

## Keep your data private

Your data stays in `~/job-search/` and in your Google account. Claude reads it when a skill runs. Do not put `~/job-search/` in a public repository.
