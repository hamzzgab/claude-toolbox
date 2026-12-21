# Writing a mock

## Rules
- 3–4 parts. Timebox 45 min (about 15 / 15 / 10, plus a stretch part) or 60 min (15 / 15 / 10 / 10).
- Each part builds on the one before and **changes an earlier rule**, as a real interviewer would.
  This tests whether the structure from Part 1 can take the change.
- Work out the expected answers with a reference solution in the scratchpad. Never put it in the repo.
- Write the mock the day before it's used, so it stays unseen.
- Keep the hidden parts in the scratchpad (`mockN_parts.md`). Reveal one when the part before is graded.

## The spec block (Python comments at the top of the user's file)

```
# Mock N · <topic> — 45 min, unseen, alone, no AI. Parts are revealed one at a time.
#
# Write tests in this file, under the part. Run pytest after EVERY function:
#     python -m pytest -q <path>
#
# BEFORE coding:
#   1. Say the problem back in one sentence. Name the field that MATCHES lines to each other.
#   2. Work the example below by hand, line by line, and check it against the expected output.
#   3. Write every data structure as  name: key -> value,  and one line per rule.
# ===========================================================================
# PART 1 · <name> (target 15 min)
#
# <the story in 2–3 lines>
# Input: <the exact format>
# Rules: <one line each>
# Write <function signature> -> <output>
#
# Example:
#     <input>
#     -> <output>
#     <one line explaining a non-obvious row>
# ===========================================================================
#
# Restate (1 sentence) + the matching field:
#   -
#
# Example by hand (what each line does):
#   -
#
# Questions (2 min, ask them in chat):
#   -
#
# Plan (3 min): data structures as  name: key -> value,  functions with inputs and outputs.
#   -
```

## For a later part
Start it with `Change:`, and name the old rule it replaces. Give one example where the **old
answer becomes wrong**. That's the cheapest way for the user to check that they changed the logic.

## Data drills (CSV input)
- 50–80 rows in a realistic format, with messy rows planted on purpose:
  - empty fields and bad numbers (`12,50`)
  - zero or negative amounts, and unknown codes
  - whitespace and mixed case
  - exact duplicates and conflicting duplicates
  - one rounding trap (`0.005`)
- Write a NOTES.md that lists each planted row and the part that handles it.
