# DSA patterns (LeetCode-style rounds)

Practise 2 problems per pattern. For each one, the user says out loud:
- **the cue:** what in the problem text points to this pattern
- **the structure**
- **the complexity**

Pick problems the user hasn't done before. Well-known LeetCode titles are fine to name.

| Pattern | Cue in the problem | Core structure | Practice problems |
|---|---|---|---|
| Hash map counting | "how many", "first unique", "pairs that sum" | `dict` / `Counter` | Two Sum; Group Anagrams |
| Two pointers | sorted array, "pair", "in place" | two indices that move toward each other | 3Sum; Container With Most Water |
| Sliding window (strings) | "longest/shortest substring with ..." | `Counter` of the window, plus left and right indices | Longest Substring Without Repeating Characters; Minimum Window Substring |
| BFS / DFS | grid, "islands", "shortest steps", graph | `deque`, or a stack, plus `visited` | Number of Islands; Rotting Oranges |
| Heap top-k | "k largest", "k most frequent", streaming | `heapq` of size k | Top K Frequent Elements; K Closest Points |
| Intervals | "overlapping", "meetings", "merge" | sort by start, then sweep | Merge Intervals; Meeting Rooms II |
| Binary search | sorted, or "minimum x such that ..." | `lo`, `hi` and the loop invariant | Search in Rotated Sorted Array; Koko Eating Bananas |
| Prefix sums | "subarray sum equals", range sums | running sum plus `dict` of counts | Subarray Sum Equals K; Range Sum Query |
| Stack | brackets, "next greater", undo | a list used as a stack | Valid Parentheses; Daily Temperatures |

## Running a DSA drill
- Give the problem statement and one example. Ask the user for the pattern cue before any code.
- Plan check as in SKILL.md: structure, invariant and complexity.
- Follow-ups to ask: "Can you do better on space?", "What if the input streams in?", "Give me the
  edge cases."
- The sliding window here (Counter-based windows on strings) is a close cousin of the rate-limiter
  window. Point out the link: it's the same "clean up, then decide" loop.
