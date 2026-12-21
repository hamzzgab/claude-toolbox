# Tracker Sheet layout

One Google Sheet with five tabs. Make each tab a formatted table (Insert, Table) so rows added by the task keep the formatting. The skill reads the header row on every run and matches columns by name, so the order is yours to change, but the names must stay.

Hide the `Key` and `Order` columns. The task fills them in.

## Triage (columns A to N)
New ads worth a look: Apply, Stretch and Maybe.

| Column | Header | Notes |
|---|---|---|
| A | Date found | `D-Mon-YYYY`, for example `3-Dec-2026` |
| B | Decision | Dropdown: `Apply`, `Queued`, `Maybe`, `Applied`, `Skip`. The task leaves it empty. You set it. |
| C | Posted | The ad's posting date |
| D | Company | |
| E | Role | |
| F | Verdict | `Apply`, `Stretch` or `Maybe` |
| G | Score | A number, 0 to 100 |
| H | Strengths | Three bullets |
| I | Gaps / flags | First line is the must-have coverage |
| J | Resume | The resume variant to use |
| K | Channel | How to apply: Easy Apply, Greenhouse, Workday (account), and so on |
| L | Link | `=HYPERLINK(url,"link")` |
| M | Key | Hidden. `company\|title\|id`, lowercase. Used to skip duplicates. |
| N | Order | Hidden. `=SWITCH(INDIRECT("B"&ROW()),"",1,"Apply",2,"Queued",3,"Maybe",4,"Applied",5,"Skip",6,7)` |

## Skipped (columns A to I)
Everything ruled out, with the reason in plain English.

| Column | Header | Notes |
|---|---|---|
| A | Found | `D-Mon-YYYY HH:MM` |
| B | Company | |
| C | Role | |
| D | Score | A number. Gated ads get the fixed scores from your profile. |
| E | Reason | Starts with a label such as `Wrong location` or `Missing must-haves` |
| F | Link | `=HYPERLINK(url,"link")` |
| G | Decision | Dropdown: `Apply`, `Queued`, `Applied`, `Seen`. Set `Apply` to overrule a skip. |
| H | Key | Hidden |
| I | Order | Hidden. `=SWITCH(INDIRECT("G"&ROW()),"",1,"Apply",2,"Queued",3,"Applied",4,"Seen",5,6)` |

## job (columns A to G)
Your own applications. You fill it in when you apply.

| Column | Header | Notes |
|---|---|---|
| A | Company | |
| B | Role | |
| C | Status | `Applied`, `In Progress` or `Rejected` |
| D | Date applied | `D-Mon-YYYY` |
| E | Resume | Which variant you sent |
| F | Link | `=HYPERLINK(url,"link")` |
| G | Furthest stage | `Applied`, `Assessment`, `1st interview`, `2nd interview`, `3rd interview`, `Offer`, `Accepted`. Only the Gmail step moves it forward. |

## Updates (columns A to H)
What the email step found. Only used if you run the Gmail step (Step 6 of the skill).

Headers: `Date`, `Company`, `Role`, `Status before`, `New status`, `Email`, `Link`, `Approve`. Set Approve to `Yes` to accept a proposed change.

## Runs (columns A to F)
The write lock. **Append-only: never sort it or delete rows.**

Headers: `Run id`, `Runner`, `Claimed`, `State`, `Finished`, `Result`.

## Get the Sheet id
Open the Sheet. The id is the long string in the address between `/d/` and `/edit`. Put it in `~/job-search/config.json`.
