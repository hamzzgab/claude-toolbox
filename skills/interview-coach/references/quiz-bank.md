# Quiz bank

Each item has a question, the right answer, the trap it tests and a second form to use on a re-ask.
Shuffle the options so the right answer lands in a different position each time. Write new items in
the same style for whatever slips the user's log shows. Run every code answer in the scratchpad
before you ask it, including the items below whenever you change their wording.

## Windows and queues
1. Q: Queue `q = [8, 9, 9]`, `t = 18`, window `(t-10, t]`. Which line pops only the expired times, safely?
   A: `while q and q[0] <= t - 10:`
   Wrong options: the guard after the index; `<`; `if` instead of `while`.
   Second form: a 60-second window with a login lockout.
2. Q: In a sliding-window rate limiter, when does a request get recorded?
   A: Only when it's allowed (denied requests don't count). But in "alert if the sum over 30 minutes
   is above X", every line counts. Ask which rule the problem has.
3. Q: The lines are not sorted by time. What breaks?
   A: `q[0]` may not be the oldest, so the cleanup is wrong.
4. Q: You need "more than 2 different IPs in the window". Is a `set` of IPs enough?
   A: No. When you pop one old line you can't tell whether that IP is still in the window. Use a
   `Counter`: subtract 1 on pop, and `del` at 0. The answer is `len(counter)`.

## Dicts, tuples, defaults
5. Q: `for k in report:`, where the keys are tuples. What is k?
   A: The key tuple. Use `.items()` to get the values too.
6. Q: `def add(x, seen=[])`. You call `add(1)`, then `add(2)`. What does `add(2)` return?
   A: `[1, 2]`. The default is built once. Use `None` as the default and `seen = seen or []` inside.
   Second form: `tally(k, counts={})` called 3 times returns 3.
7. Q: `tuple(a, b)`?
   A: TypeError. Write `(a, b)`.
8. Q: Sort by amount, highest first, then id A→Z.
   A: `sorted(rows, key=lambda r: (-r['amount'], r['id']))`
   Wrong options: `reverse=True` (it also reverses the id); `rows.sort()` (it returns `None`).

## CSV and money
9. Q: `with open(p) as f: return csv.DictReader(f)`, then the caller loops. What happens?
   A: ValueError: I/O operation on a closed file.
10. Q: Which call gives `Decimal('0.01')` from `Decimal('0.005')`?
    A: `x.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)`. Both `round()` and plain `quantize`
    round half to even, so they give `0.00`.
11. Q: `total = 0`, and there are no matching rows. What does `total.quantize(...)` do?
    A: AttributeError: an int has no `.quantize()`. Start at `Decimal('0')`.
12. Q: `amount = Decimal('0.00')`, then `if not amount: return 'bad amount'`. What happens?
    A: It returns 'bad amount', because a zero Decimal is falsy. Use `if amount is None`.
13. Q: `Decimal(float('0.1'))`?
    A: It copies the float's error (`0.1000000000000000055...`). Use `Decimal('0.1')`.

## Graphs
14. Q: In BFS, when do you mark a node visited?
    A: When you push it. If you mark it on pop, a node can be queued more than once.
    Second form: edges A-B, A-C, B-C, BFS from A, marking on pop. C is pushed 2 times.
15. Q: BFS or DFS for the fewest hops?
    A: BFS with a `deque` and `popleft()`.
16. Q: You need the path, or the product of rates along it. Where does it go?
    A: In the queue item: `(node, path)` or `(node, product)`.

## KV store
17. Q: `set(key, value, t, ttl)`. What do you store next to the value?
    A: `t + ttl`, the expiry time.
18. Q: With transactions on a stack of dicts, where does `get` look?
    A: From the top of the stack down to the base store. The first hit wins.
19. Q: A key is deleted inside a transaction, but it still exists in the base store. What must `get` return?
    A: Missing. So the delete must store a marker, not just remove the key from the top dict.

## Python basics
20. Q: Why is `list.pop(0)` O(n)?
    A: Every other item moves one place left. `deque.popleft()` is O(1).
21. Q: `'q=0.8'.partition('=')`?
    A: `('q', '=', '0.8')`
22. Q: Does `finally` run after `continue`?
    A: Yes, so it can't be used as a "skip" branch.
