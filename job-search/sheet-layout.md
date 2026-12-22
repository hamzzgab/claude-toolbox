# Application Tracker layout

Make one Google Sheet with five tabs. Use these exact tab names and column names. Hide the `Key` and `Order` columns, because only Claude uses them.

Dates have the format `D-Mon-YYYY`, for example `3-Dec-2026`. Links have the format `=HYPERLINK("<url>","link")`.

## Triage

This tab contains the jobs that you must read.

| Column | Name | Contents |
|---|---|---|
| A | Date found | Date |
| B | Decision | List: `Apply`, `Queued`, `Maybe`, `Applied`, `Skip`. You set this |
| C | Posted | Date of the job ad |
| D | Company | Text |
| E | Role | Text |
| F | Verdict | `Apply`, `Stretch` or `Maybe` |
| G | Score | Number from 0 to 100 |
| H | Strengths | Three points |
| I | Gaps / flags | The first point shows how many requirements you meet |
| J | Resume | The version of your resume to send |
| K | Channel | How to apply |
| L | Link | Link |
| M | Key | Company, title and ID. Claude uses it to find duplicates |
| N | Order | `=SWITCH(INDIRECT("B"&ROW()),"",1,"Apply",2,"Queued",3,"Maybe",4,"Applied",5,"Skip",6,7)` |

## Skipped

This tab contains all other jobs.

| Column | Name | Contents |
|---|---|---|
| A | Found | Date and time |
| B | Company | Text |
| C | Role | Text |
| D | Score | Number |
| E | Reason | Why Claude skipped the job |
| F | Link | Link |
| G | Decision | List: `Apply`, `Queued`, `Applied`, `Seen`. Set `Apply` to use the job |
| H | Key | Same as in Triage |
| I | Order | `=SWITCH(INDIRECT("G"&ROW()),"",1,"Apply",2,"Queued",3,"Applied",4,"Seen",5,6)` |

## job

This tab contains your applications. Add a row after you apply.

| Column | Name | Contents |
|---|---|---|
| A | Company | Text |
| B | Role | Text |
| C | Status | `Applied`, `In Progress` or `Rejected` |
| D | Date applied | Date |
| E | Resume | The resume that you sent |
| F | Link | Link |
| G | Furthest stage | `Applied`, `Assessment`, `1st interview`, `2nd interview`, `3rd interview`, `Offer` or `Accepted` |

## Updates

This tab contains the changes that Claude found in Gmail. Set Approve to `Yes` to accept a change.

Columns: `Date`, `Company`, `Role`, `Status before`, `New status`, `Email`, `Link`, `Approve`.

## Runs

This tab is the write lock. Do not sort it, and do not delete its rows.

Columns: `Run id`, `Runner`, `Claimed`, `State`, `Finished`, `Result`.

## Sheet ID

The ID is in the address of the Sheet, between `/d/` and `/edit`. Put it in `~/job-search/settings.yaml`.
