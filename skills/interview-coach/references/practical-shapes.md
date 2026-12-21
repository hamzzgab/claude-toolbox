# Practical round shapes

These are the shapes candidates report from practical rounds (Stripe-style and similar). Each one starts
simple, and each part changes a rule. Below each shape are the plan to expect and the parts to reveal.

## Table of contents
1. Log / CSV aggregation
2. Rate limiter
3. Key-value store
4. Currency conversion
5. Balances with fees and rejections
6. String / header parsing
7. Common interviewer follow-ups

## 1. Log / CSV aggregation
- Plan: `report: (account, currency) -> {count, sum...}`. Then read, filter, build and write.
- Parts: report → validation with reasons and line numbers → duplicates (exact vs conflicting) →
  currency conversion.
- Traps: `DictReader` is lazy, a start value of int `0`, `.items()`, sorting by a tuple key, `ROUND_HALF_UP`.

## 2. Rate limiter
- Plan for a fixed window: `counts: (key, t // W) -> int`.
- Plan for a sliding window: `allowed: key -> deque of allowed times`. Clean up with
  `while q and q[0] <= t - W: popleft()`, then decide with `len(q) < limit`, then append on allow.
- Token bucket: `buckets: key -> (tokens, last_t)`. Refill
  `min(cap, tokens + (t - last_t) * rate)`, and spend 1 if `tokens >= 1`.
- Parts: fixed → sliding → per-key limits → cost per request, or burst.
- Traps: the decision inside the `while`, the guard order, `<` vs `<=`, and a mutable default `limits={}`.

## 3. Key-value store
- Plan: `store: key -> value`. With TTL: `key -> (value, expires_at)`, where `expires_at = t + ttl`,
  and an expired entry counts as missing on `get`.
- Transactions: `stack: list of dicts`. `begin` pushes `{}`. `set` writes to the top. `get` searches
  top to bottom. `commit` merges into the layer below. `rollback` pops.
  Deletes inside a transaction need a marker, such as a sentinel object, so the delete hides the
  value below it.
- Parts: get/set/delete → TTL → transactions → nested transactions.
- Traps: whether the TTL boundary is inclusive (ask), and `rollback` with no transaction open.

## 4. Currency conversion
- Plan: `graph: currency -> [(other, rate)]`, with the reverse edge `1 / rate`.
- BFS from the source, carrying the running product. Return it at the goal, or `None`.
- Parts: direct rate → one hop → any path → best rate (max product) or fewest hops.
- Traps: round once, at the end. Mark nodes visited on push. Don't use float for money.

## 5. Balances with fees and rejections
- Plan: `balances: account -> Decimal`, plus `rejected: list of (id, reason)`.
- For each transaction: validate → reject if the balance would go below 0 → apply the amount minus
  the fee. Round the **fee**, not the payout.
- Parts: balances → fees → refunds (one refund may cover only part of a charge) → payouts.

## 6. String / header parsing
- Plan: one `parse_line` that returns a dict. The logic works on the dicts. New rules change the
  logic, not the parser.
- Example: `Accept-Language: en-US, fr;q=0.8`. Split on `,`, then `partition(';')`, then
  `partition('=')`.
- Parts: exact match → language-only fallback → wildcard `*` → sorting by q, with ties in input order.

## 7. Common interviewer follow-ups
- "What's the time and space complexity?" Have a one-line answer ready for every solution.
- "Why this structure?" For example: `deque.popleft()` is O(1), but `list.pop(0)` is O(n).
- "How do you know it works?" Run the given example, then the boundary, empty and duplicate inputs.
- "What if the input is unsorted, huge, or has a bad line?" Answer: sort it, read it line by line, or
  skip and log it. Ask which they want.
