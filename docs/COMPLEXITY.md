# Time and space complexity

Symbols used throughout:

| Symbol | Meaning |
|---|---|
| V, E | accounts (vertices) and transactions (edges) |
| n | number of items in the structure being discussed |
| L | length of a string (our IDs have 8 to 10 characters, so it is a small constant) |
| d | transactions of one account |
| H | maximum hops |
| K | how many accounts the Top-K list keeps |
| α(n) | inverse Ackermann function, below 5 for any n that could ever exist |

"Average" for the HashTable assumes keys spread evenly over the buckets. A test
checks this for our IDs: 10,000 of them never share a bucket more than 10 deep.

## Data structures

### HashTable (`structures/hash_table.py`)

| Operation | Best | Average | Worst |
|---|---|---|---|
| get, contains, delete | O(1) | O(1) | O(n) |
| put | O(1) | O(1) amortised | O(n) |
| iterate | O(n + capacity) | O(n + capacity) | O(n + capacity) |

Hashing the key adds O(L) to each operation.

- **Average.** We resize before the load factor passes 0.75, so a bucket holds
  fewer than one item on average. Walking it is constant work.
- **Worst.** If every key lands in one bucket, the table is just a linked list.
- **Amortised put.** A resize moves all n items, but capacity roughly doubles
  each time. Inserting n items therefore moves at most about
  n/2 + n/4 + n/8 + ... < n items through the later resizes, plus one final
  move of n. That is O(n) for n insertions, or O(1) each.
- **Space.** O(n + capacity). Capacity stays proportional to the largest n
  reached, and never shrinks.

### DirectedWeightedGraph (`structures/graph.py`)

| Operation | Average | Worst |
|---|---|---|
| add_vertex, add_edge, has_vertex | O(1) | O(V) |
| outgoing, incoming | O(1) to get the list, O(d) to read it | O(V + d) |
| outgoing_between | O(log d + results) | O(V + log d + results) |

- The worst cases come only from HashTable collisions.
- `outgoing_between` halves the search range at each step, so finding the first
  matching edge takes log d steps. This needs edges sorted by time, which
  `add_edge` enforces.
- **Space** is O(V + E): each edge is one object, referenced from two lists. An
  adjacency matrix needs O(V²) cells: 100 million for 10,000 accounts, nearly
  all of them empty.

### UnionFind (`structures/union_find.py`)

| Operation | Average | Worst single call |
|---|---|---|
| add | O(1) | O(n) (HashTable collision) |
| find, union, connected, size_of | O(α(n)) amortised | O(log n) |
| groups | O(n α(n)) | O(n α(n)) |

- **Why O(log n).** With union by size, an item moves one level deeper only when
  its group joins one at least as large. Its group then at least doubles, which
  can happen only log₂ n times. No tree is deeper than that.
- **Why O(α(n)).** Path compression flattens every path that is walked, so later
  calls are nearly free. The combined bound is a well-known result (Tarjan) that
  we quote and do not prove.
- The find rows assume average O(1) HashTable lookups from an item to its number.
- **Space** is O(n).

### Deque (`structures/deque.py`)

Push, pop and peek at either end are O(1) in every case, because each changes a
fixed number of pointers. Iterating is O(n). Space is O(n), with two pointers
per item.

### MinHeap (`structures/min_heap.py`)

| Operation | Best | Average | Worst |
|---|---|---|---|
| peek | O(1) | O(1) | O(1) |
| push | O(1) | O(1) for items in random order | O(log n) |
| pop, replace_min | O(1) | O(log n) | O(log n) |

A heap is a complete binary tree, so its height is ⌊log₂ n⌋. A sift moves an
item along one path between the root and a leaf, doing constant work per level.
Space is O(n), with no pointers.

### Trie (`structures/trie.py`)

A is the number of children a node can have (10 for digits), R the number of
results asked for and D the length of the longest word.

| Operation | Worst |
|---|---|
| insert, contains | O(L × A) |
| autocomplete | O(L × A + R × D × A) |

Neither depends on how many words are stored. Space is O(total characters) in
the worst case. Shared prefixes are stored once, so real use is much lower.

`search.py` keeps one Trie for each bank in a HashTable. Building them all is still one
insert for each account, and finding the right Trie is O(1) on average.

## Loading and generating

| Step | Time | Space |
|---|---|---|
| `generator.py` | O(E log E), from sorting payments by time | O(V + E) |
| `loader.py` | O(E log E) for the sort; everything else is O(V + E) on average | O(V + E) |
| `payments.py` | O(A + P) on average to add P payments after A earlier ones, plus O(N × P) if N accounts are new | O(A + P) |

`users.py` reads its file at each click: O(U) for U users. A sign-in also computes one
password hash, which is slow on purpose but does not depend on U. For an employee with a
limit, the dashboard filters the finished results at each click: O(V + R), where R is the
total size of the patterns found.

After payments are added, the whole analysis below runs again. Comparing the old and
new flags is O(F) on average for F flags, plus sorting the findings.

## Detectors

### Circular flow: bounded-depth DFS (`detectors/cycles.py`)

**This is exponential in the depth**, and it is the one algorithm here that could
become slow.

- One search starts from each of the E transfers.
- Let b be the branching factor: how many outgoing transfers pass every rule at
  each step. A path of H hops has H − 1 choices after its first transfer, so one
  search costs O(b^(H−1)).
- **Total worst case: O(E × b^(H−1))**, plus O(log d) at each step for the binary
  search. In a dense network b could approach d, giving O(E × d^(H−1)).
- **Best case: O(E log d)**, when no path ever continues.

What keeps it under control:

| Limit | Effect |
|---|---|
| Depth of at most 6 hops | Fixes the exponent. Without it, listing all simple cycles can take exponential time in V. |
| 72-hour window | b counts only transfers in the next three days, not in the whole history. |
| Each hop is later than the last | Discards all earlier transfers, and means each loop has only one possible starting transfer. |
| 70% to 100% of the previous amount | Most everyday payments differ too much in size, so b is usually below 1. |

When b is below 1, most searches die at once and the total behaves almost
linearly. The generated data gives that; it is not guaranteed for other data.

**Space:** the stack holds at most O(b × H) paths of up to H edges. The loops
found add O(H) each.

### Linked accounts: Union-Find (`detectors/shared_identity.py`)

O(V α(V)) on average: each account does two HashTable operations and at most two
unions. Sorting the output for stable reports adds O(V log V) at worst. Space is
O(V). Comparing every pair needs V(V − 1)/2 comparisons, which is O(V²).

### Rapid funnel: sliding window (`detectors/funnel.py`)

- For one account: **O(d)** on average. The windows only move forward, so each
  transfer is pushed once and popped at most once. The inner `while` loops look
  nested, but they cannot do more than d pops in total.
- For the graph: O(V + E), plus O(F log F) to sort the F funnels found.
- Rescanning the account for every payment is O(d²).
- Space is O(d).

### Blacklist (`detectors/blacklist.py`)

O(B) to build the table for B entries, then three lookups per account. We visit
accounts in sorted order, so the total is O(B + V log V) on average. Space is
O(B + V). Scanning the list for each account would be O(B × V).

## Scoring and Top-K (`scoring.py`)

- **Scoring:** O(F) on average for F flags. An account's few flags are scanned
  for repeated signals, so an account with f flags costs O(f²) at worst.
- **Top-K:** O(n log K) worst. Each of n accounts costs one comparison with the
  heap's smallest item, and at most one O(log K) replacement. Best case is
  O(n + K log K), when the first K accounts are already the riskiest.
- Sorting everyone is O(n log n). Selecting the maximum K times is O(n × K).
- **Space:** O(n) for the scores and O(K) for the heap.

## Money trail: BFS (`tracing.py`)

- **Best and usual case: O(V + E)**, when each account is explored once.
- **Worst case:** an account is explored again each time money reaches it
  earlier than before. An account with p incoming and q outgoing transfers can
  cost O(p × q), so the total is the sum of p × q over all accounts.
- The hop limit usually keeps the search to a small part of the graph.
- **Space:** O(V + E). Every step is created by one transfer that improved an
  arrival time.

## Whole analysis

| Stage | Average time | Space |
|---|---|---|
| Load and build the graph | O(E log E + V) | O(V + E) |
| Loops | O(E × b^(H−1)), close to linear here | O(b × H²) plus results |
| Linked accounts | O(V log V) | O(V) |
| Funnels | O(V + E) | O(d) |
| Blacklist | O(B + V log V) | O(B + V) |
| Score and Top-K | O(F + n log K) | O(n + K) |

Measured times are in the [README](../README.md#benchmarks).
