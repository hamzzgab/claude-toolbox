---
name: study-session
description: Run your daily interview-study session from the Study Tracker Google Sheet. Reads today's plan, the reviews due and the next problems, runs each block through interview-coach, and logs every item. Once a week, fills the check-in and suggests changes for next week. Use for "/study-session", "start studying", "today's study", "study check-in".
---

# Study session

Sheet: the Study Tracker, id `sheets.study_tracker.id` in `~/job-search/settings.yaml` (Google Sheets connector). Layout: `~/job-search/docs/study-tracker-layout.md`. Plan: `~/job-search/study/study-plan.md`. Coaching, grading and the logging rules live in the `interview-coach` skill; follow its **Files and logging** section exactly.

**Your own rules:** if `~/job-search/study-rules.md` exists, read it before step 1. It wins over this skill on tabs, cells, formulas, logging and the check-in.

## Steps
1. **Read** the `Plan` rows for today, the `Log` (to find reviews due: rows whose `Next review` is today or earlier and not `Done`), the `Problems` tab (next problems), and the `Interviews` tab. Also read `study-plan.md` for the priorities.
2. **Show the plan** in at most 5 lines: the blocks in order with minutes, reviews first. If today is a rest day in the plan, say so and stop. If an interview is within 2 weeks, replace new problems with mocks and redos for that interview type.
3. **Ask "go?"** and wait. Then run each block with `interview-coach`:
   - **Reviews due** (about 10 minutes): redo each without notes. On success add 1 to `Reviews done` on its original Log row, write today's date in `Last review`, and set `Next review` from the review gaps.
   - **Main block**: the next undone problems for that area from `Problems` (ordered by `Week`, then position), one at a time, timed.
   - **Story block** (when planned): Story mode on the stories named in the plan, least recently rehearsed first. After a rehearsal, update `Status` and `Last rehearsed` on the `Stories` row.
   - **Course or reading block** (when planned): the user works through it; then quiz them on the topic and log one row per session.
4. **Log each item straight away.** Write to the first empty `Log` row: `Date` (fixed `YYYY-MM-DD`), `Area`, `Problem`, `Topic`, `Minutes`, `Result`, `Reviews done`, `Next review`, `Notes`. Mark the problem `Done` in `Problems`. Read the row back.
5. **End with**: minutes logged today, items done against plan, and the first item for next time.

## Weekly check-in (the plan's last day of the week)
Read the week's Log rows and the `Mocks and check-in` tab. Add the week's check-in row: hours, counts against targets, and one honest line on what slipped. Then rebalance next week:

1. For each area with a weekly target, work out done / target. If every ratio is between 0.8 and 1.2, change nothing and say so.
2. The donor is the area with the highest ratio; the receiver is the one with the lowest. If an interview is within 2 weeks, the receiver is the area that interview tests, whatever the ratios say.
3. On next week's study days, move minutes from donor blocks to receiver blocks: at most 30 minutes per block per day, at most 120 minutes in the week, and never cut a block below 20 minutes. Keep each day's total the same. Never touch past days or rest days.
4. Show a before and after table (day, block, minutes) and suggest at most 3 other changes. Write the changes only after the user says yes, then read them back.

## Rules
- The user writes the code and the answers. Coach, don't solve.
- Short, plain replies. No praise openers.
- If the Sheet cannot be read, say so and stop. Never log to a local file instead.
