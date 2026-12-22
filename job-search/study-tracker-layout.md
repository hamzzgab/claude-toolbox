# Study Tracker layout

Make one Google Sheet with six tabs. Use these exact tab names and column names. The Sheet has no formulas. Claude calculates the plan and the review dates.

If your Sheet is different, describe it in `~/job-search/study-rules.md`. The study skills obey that file first.

## Plan

Each row is one planned block of study.

Columns: `Date`, `Day`, `Area`, `Minutes`, `Block`, `Notes`.

## Log

Each row is one problem, review, mock interview or story.

Columns: `Date`, `Area`, `Problem`, `Topic`, `Minutes`, `Result`, `Reviews done`, `Next review`, `Notes`, `Last review`.

- Dates have the format `YYYY-MM-DD`.
- `Result` is `Solved alone`, `Hint` or `Read solution`.
- `Next review` is a date, or `Done` after the last review.

| Result | Days between reviews |
|---|---|
| `Solved alone` | 3, 10, 21 |
| `Hint`, `Read solution` or empty | 1, 3, 7, 21 |

## Problems

This tab is the list of problems to solve. Claude takes the first row that is not done, in the order of `Week`.

Columns: `List`, `Topic`, `Problem`, `Week`, `Done`.

## Stories

This tab contains your stories for behavioural interviews. Use `Do not claim` for facts that you cannot prove.

Columns: `Story`, `Principle`, `Status`, `Last rehearsed`, `Do not claim`.

## Interviews

Each row is one round of an interview. `job-triage` adds a row when an email confirms the date. It does not change the plan.

If an interview is less than 2 weeks away, Claude changes the plan to practise for it. This happens in a study session.

Columns: `Date`, `Company`, `Type`, `Notes`.

## Mocks and check-in

This tab has two tables.

- Mock interviews: `Date`, `Type`, `With`, `For company`, `Score /5`, `Biggest lesson`, `Redo by`.
- Weekly check-in: `Week`, `Hours`, `Counts against targets`, `What slipped`.
