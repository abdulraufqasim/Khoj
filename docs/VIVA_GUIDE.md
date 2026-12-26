# Viva guide

One section per module: what it does, why we chose it, a small example, and
three likely questions. Work each example on paper before reading the answers.

**The whole project in one breath:** the generator writes CSV files, the loader
turns them into a graph and a HashTable, four detectors raise flags, scoring adds
the flags up, a min-heap picks the top accounts, and the report explains why.

Contents: [HashTable](#1-hashtable) ·
[Graph](#2-directedweightedgraph) ·
[Union-Find](#3-union-find) ·
[Deque](#4-deque) ·
[MinHeap](#5-minheap) ·
[Trie](#6-trie) ·
[Models and config](#7-models-and-config) ·
[Generator](#8-generator) ·
[Loader](#9-loader) ·
[Loops](#10-circular-flow-detector) ·
[Linked accounts](#11-linked-accounts-detector) ·
[Funnels](#12-rapid-funnel-detector) ·
[Blacklist](#13-blacklist-detector) ·
[Scoring](#14-scoring-and-top-k) ·
[Money trail](#15-money-trail) ·
[Evaluation](#16-evaluation) ·
[Report and CLI](#17-report-and-cli) ·
[Benchmarks](#18-benchmarks) ·
[Dashboard](#19-dashboard) ·
[Adding payments](#20-adding-payments) ·
[Users and permissions](#21-users-and-permissions) ·
[3D view](#22-3d-view)

---

## 1. HashTable

`khoj/structures/hash_table.py`

**In simple words.** A row of numbered buckets. A hash function turns a key into
a number, and the remainder after dividing by the number of buckets says where
the key goes. Keys that land in the same bucket form a linked list.

**Why this and not something else.** A list needs O(n) to find an account. A
balanced tree needs O(log n) and keeps keys sorted, which we do not need. We chose
separate chaining over open addressing because deletion is simple: unlink one
node, with no "deleted" markers.

**Worked example.** The hash step is `h = h * 31 + code`. With 11 buckets:

- `"AB"`: 65 × 31 + 66 = 2081, and 2081 mod 11 = **2**
- `"BA"`: 66 × 31 + 65 = 2111, and 2111 mod 11 = **10**

The same letters in a different order land in different buckets.

**Likely questions**

1. *What happens when two keys collide?* Both stay in that bucket's linked list.
   `_find_node` compares the actual keys, so we never return the wrong value.
2. *Why resize at 0.75, and why to 2n + 1?* A low load factor keeps chains short.
   Roughly doubling makes resizes rare, so `put` is O(1) amortised. Adding 1 keeps
   the capacity odd. Since 31 is one less than 32, using 32 buckets would reduce
   our hash to alternately adding and subtracting character codes, and similar IDs
   would bunch together.
3. *Why not Python's `hash()`?* The project requires our own. Python's also gives
   strings a different value on every run, so our iteration order would change.

---

## 2. DirectedWeightedGraph

`khoj/structures/graph.py`

**In simple words.** Every account has two lists: transfers out and transfers in.
Each transfer is an `Edge` with an amount, a time and a transaction ID.

**Why this and not something else.** An adjacency matrix for 10,000 accounts needs
100 million cells, nearly all empty, and one cell cannot hold several payments
between the same two people. A plain list of edges is small but needs O(E) to find
one account's transfers.

**Worked example.** After A→B (100), A→B (50) and B→C (80):

| Account | outgoing | incoming |
|---|---|---|
| A | B 100, B 50 | |
| B | C 80 | A 100, A 50 |
| C | | B 80 |

**Likely questions**

1. *Why store each edge twice?* It is one object that two lists point to. The
   funnel detector needs incoming transfers quickly, and the DFS needs outgoing.
2. *Why must edges be added in time order?* The lists are then sorted, so
   `outgoing_between` can use binary search and the funnel windows can move
   forward only. `add_edge` raises an error if the order is broken.
3. *What are the weights?* The amounts. We do not look for shortest paths: the
   weight is used to check that a similar amount keeps moving.

---

## 3. Union-Find

`khoj/structures/union_find.py`

**In simple words.** Each group is a tree with a leader at the root. Two items are
in the same group if they have the same leader. Merging two groups means one
leader starts following the other.

**Why this and not something else.** We could build a graph of shared devices and
run BFS, which is also linear. Union-Find needs no extra graph and handles links
one at a time as they are discovered.

**Worked example.** A and B share a device; B and C share a SIM.

1. Start: {A} {B} {C}
2. union(A, B): sizes are equal, so B goes under A. {A, B} {C}
3. union(B, C): B's leader is A with size 2, so C goes under A. {A, B, C}

A and C are now linked although they share nothing directly.

**Likely questions**

1. *What is path compression?* After finding the root, we walk the path again and
   point every item straight at it. The next find takes one step.
2. *Why union by size?* Putting the small tree under the large one keeps trees
   shallow. Without it, unlucky merges could build a chain of length n.
3. *Can you split a group?* No. Union-Find only merges. We do not need to split,
   because each analysis starts from the files.

---

## 4. Deque

`khoj/structures/deque.py`

**In simple words.** A line that can be joined or left at both ends. Every node
knows the one before it and the one after it.

**Why this and not something else.** Removing the first item of a Python list
shifts every other item, which is O(n). A circular buffer would also give O(1),
but needs resizing. The linked list costs more memory per item and is easier to
explain.

**Worked example.** A 24-hour window with payments at hours 0, 10 and 30:

- add 0 → [0]
- add 10 → [0, 10]
- add 30 → anything before hour 6 leaves the front → [10, 30]

**Likely questions**

1. *Why "previous" pointers?* `pop_back` must find the item before the last one.
   With only "next" pointers it would walk the whole list.
2. *What is special about removing the last item?* Both ends must become `None`.
   Otherwise one end would still point at a removed node.
3. *Where is it used?* In the funnel windows, and as the queue for BFS.

---

## 5. MinHeap

`khoj/structures/min_heap.py`

**In simple words.** A tree in which every parent is no larger than its children,
so the smallest item is always on top. It is stored in a plain list.

**Why this and not something else.** A sorted list finds the smallest at once but
needs O(n) to insert. A heap does both jobs in O(log n) or better.

**Worked example.** Push 5, 3, 8, 1:

- [5]
- [5, 3] → 3 moves up → [3, 5]
- [3, 5, 8]
- [3, 5, 8, 1] → 1 swaps with 5 → [3, 1, 8, 5] → 1 swaps with 3 → [1, 3, 8, 5]

**Likely questions**

1. *Why a MIN-heap to find the HIGHEST scores?* We keep the best K so far. A
   newcomer only has to beat the weakest of them, and the min-heap keeps that one
   on top.
2. *How do you find a parent or child without pointers?* The parent of index i is
   (i − 1) // 2, and its children are 2i + 1 and 2i + 2.
3. *Is the list sorted?* No. [1, 3, 8, 5] is a valid heap. Only the parent-child
   rule holds.

---

## 6. Trie

`khoj/structures/trie.py`

**In simple words.** A tree of characters. Walking down spells an ID, and IDs that
start the same share the same path.

**Why this and not something else.** A HashTable finds exact IDs but cannot answer
"what starts with ACC0001?". A sorted list with binary search also works well, but
adding an ID to it is O(n).

**Worked example.** Insert CAT, CAR and DOG. The root has children C and D. Under
C is A, and under A are R and T. Searching for "CA" walks two steps and collects
CAR and CAT, without ever visiting D.

**Likely questions**

1. *Why do you need `is_word`?* If both ACC1 and ACC12 exist, the node for "1" is
   the end of one word and the middle of another.
2. *Why do the results come out alphabetically?* Children are kept in order, and
   we push them on the stack in reverse so that the smallest is popped first.
3. *Is it always faster than scanning?* Only when searching many times. The CLI
   `search` command builds the trie for a single search, so a scan would be
   quicker there. It pays off in a program that stays open. The README has the
   build times.
4. *Why one trie for each bank?* `khoj/search.py` keeps a HashTable of bank to Trie. We
   pick the bank's trie first, so accounts at other banks are never visited. With one
   shared trie we would find them all and then throw most of them away.

---

## 7. Models and config

`khoj/models.py`, `khoj/config.py`

**In simple words.** `models.py` defines the records passed around (Account,
Transaction, Flag). `config.py` holds every number we might want to change.

**Why this and not something else.** Dataclasses give names to fields, so we write
`t.amount` and not `t[3]`. Keeping thresholds in one file means a change is made
once and is easy to find.

**Worked example.** `2026-01-05T14:30:00` is stored as a number of seconds. "Within
72 hours" is then just `later - earlier <= 72 * 3600`.

**Likely questions**

1. *Why store time as an integer?* Comparing and subtracting integers is simple
   and fast. We format it back into text only for reports.
2. *What does `slots=True` do?* It gives each object fixed fields, which saves
   memory when there are 100,000 of them.
3. *Why refuse timestamps with a time zone?* All our files use one local clock.
   Mixing in offsets without converting them would give a wrong time order.

---

## 8. Generator

`khoj/generator.py`

**In simple words.** It invents accounts, plants fraud, adds innocent behaviour
that looks like fraud, and fills the rest with everyday payments.

**Why this and not something else.** Real banking data is confidential. Because we
plant the fraud ourselves, we also know the right answers.

**Worked example.** A planted loop: ACC1 sends 100,000 to ACC2, who keeps 4% and
sends 96,000 to ACC3, who keeps 3% and sends 93,120 back to ACC1.

**Likely questions**

1. *How do you make it repeatable?* All randomness comes from one
   `random.Random(seed)`. Tests check that one seed gives identical files.
2. *Could an ID or row position reveal the fraud?* No. Accounts are shuffled before
   roles are given out, and transactions are numbered only after sorting by time.
3. *Isn't it easy to detect fraud you planted yourself?* Partly, and we say so. We
   made it harder in two ways: families, friend circles and busy shops look like
   fraud, and about 15% of planted loops and funnels break our thresholds.
4. *How does an account get its bank?* In turn: account 1 gets HBL, account 2 UBL, and
   account 9 HBL again. `bank_in_turn` uses `%` for this. Picking at random would use up
   random numbers, so seed 42 would give different payments and our measured results
   would no longer match.

---

## 9. Loader

`khoj/loader.py`

**In simple words.** It reads the CSV files, checks every row, counts the bad ones
by reason, sorts by time and builds the graph.

**Why this and not something else.** Stopping at the first bad row would make one
typo fatal. Silently skipping rows would hide problems. Counting them does neither.

**Worked example.** The row `T9,ACC1,ACC1,500,2026-01-01T10:00:00,RAAST` is counted
under "self-transfer", and loading continues with the next row.

**Likely questions**

1. *How do you detect duplicate transaction IDs?* A HashTable of IDs already seen,
   so each check is O(1) on average.
2. *Why check for "nan" and "inf"?* Python's `float()` accepts them as numbers, and
   they would break sums and comparisons later.
3. *What if a transfer names an account that is not in accounts.csv?* We keep it,
   because the money still moved. The graph creates the vertex.

---

## 10. Circular flow detector

`khoj/detectors/cycles.py`

**In simple words.** Start from a transfer and follow the money forward. Give up on
a path as soon as it breaks a rule. If the money gets back to where it started,
that is a loop.

**Why this and not something else.** DFS follows one route to its end, which suits
"does this route come back?". Standard cycle detection with visited colours only
says whether a cycle exists. We need the actual loops, with time and amount rules.

**Worked example.** A→B 1000 at hour 0, B→C 950 at hour 2, C→A 900 at hour 5.

1. Path [A→B]. From B, after hour 0: B→C carries 95%. Continue.
2. Path [A→B, B→C]. From C, after hour 2: C→A carries 94.7% and reaches A.
3. Loop A → B → C → A, completed in 5h 00m.

If C→A had happened at hour 1, step 2 would not see it, and there is no loop.

**Likely questions**

1. *What is the complexity?* O(E × b^(H−1)), exponential in the depth H. The hop,
   time and amount limits keep b, the number of usable next transfers, very small.
2. *How do you report a ring only once?* Times must increase, so only the earliest
   transfer can start a loop. If the same accounts go round again, both trips get
   the same key: the ring written from its smallest ID.
3. *Why an explicit stack and not recursion?* It shows the DFS state clearly and
   does not depend on Python's recursion limit. Each stack item is a whole path, so
   there is nothing to undo when we backtrack.

---

## 11. Linked accounts detector

`khoj/detectors/shared_identity.py`

**In simple words.** Remember who used each device and SIM. When one appears again,
join the new account to the first account that used it.

**Why this and not something else.** Comparing every pair of accounts is O(V²):
about 50 million comparisons for 10,000 accounts.

**Worked example.** A has D1 and S1, B has D1 and S2, C has D3 and S2.

- A: D1 and S1 are new.
- B: D1 was first used by A → union(A, B). S2 is new.
- C: D3 is new. S2 was first used by B → union(B, C).

The result is {A, B, C}, linked by device D1 and phone S2.

**Likely questions**

1. *Why union only with the first user of a device?* Everyone else who used it is
   already in that user's group, so one union is enough.
2. *Why is precision low?* A family sharing one phone looks exactly the same as a
   small ring. That is why this signal adds only 20 points.
3. *Why the words "device" and "phone" in the key?* So that a device and a SIM with
   the same code are not treated as the same thing.

---

## 12. Rapid funnel detector

`khoj/detectors/funnel.py`

**In simple words.** For every payment received, look back 24 hours at the money
coming in and forward 5 hours at the money going out. Many senders followed by
most of the money leaving is suspicious.

**Why this and not something else.** Rescanning the whole account for each payment
is O(d²). With two sliding windows each transfer enters once and leaves once, so
the check is O(d).

**Worked example.** Five people send 1,000 each at hours 0, 1, 2, 3 and 4. The mule
sends 4,500 at hour 6. At hour 4 the money in is 5,000 from 5 senders, and the money
out by hour 9 is 4,500, which is 90%. The account is flagged.

**Likely questions**

1. *There is a loop inside a loop. Why is it not O(d²)?* The inner loop only removes
   items, and each item can be removed once. It runs at most d times in total.
2. *How do you count different senders?* A HashTable from sender to the number of
   their payments in the window. When a count reaches 0 we delete the sender, so
   the table's length is the answer.
3. *The benchmark shows the simple version winning. Why keep the Deque?* Most of our
   accounts have about 10 transactions, where rescanning is trivially cheap. The
   Deque wins on busy accounts, and its cost never explodes. See the README.

---

## 13. Blacklist detector

`khoj/detectors/blacklist.py`

**In simple words.** Put every blacklisted ID, device and SIM in a HashTable, then
look up each account's three identifiers.

**Why this and not something else.** Scanning the list for each account is
O(B × V). With the table, each check is O(1) on average.

**Worked example.** The blacklist has `device,DEV00641`. Every account using that
device is flagged, even if the account's own ID was never reported.

**Likely questions**

1. *Can an innocent person be flagged?* Yes, for example if they share a device with
   someone listed. That is why a person must review every flag.
2. *Why not count these flags in the evaluation?* Some blacklist entries were taken
   from the planted fraud, so counting them would leak answers.
3. *Why walk the graph and not accounts.csv?* To also check an account that appears
   only in a transaction.

---

## 14. Scoring and Top-K

`khoj/scoring.py`

**In simple words.** Each kind of evidence adds points: loop 40, blacklist 40,
funnel 30, shared identity 20, capped at 100. A heap of size K keeps the highest.

**Why this and not something else.** A weighted sum can be explained to an
investigator in one sentence. Sorting everyone to show 10 accounts does more work
than keeping a heap of 10.

**Worked example.** K = 2, with scores A 40, B 20, C 60:

- push A, push B → B (20) is on top
- C beats B → replace → heap holds A and C
- pop gives A then C; reversed, the ranking is C, A

**Likely questions**

1. *What if two accounts have the same score?* The smaller account ID ranks higher,
   so the output never changes between runs. This rule is in `__lt__`.
2. *Do two loops count twice?* No. Each kind of signal counts once, but every reason
   is still shown.
3. *Why can a real device ring score only 20?* Because families look the same. It is
   a deliberate trade-off: fewer false alarms at the top, but some rings rank low.

---

## 15. Money trail

`khoj/tracing.py`

**In simple words.** Money spreads outward from one account, hop by hop. A transfer
continues the trail only if it happened after the money arrived.

**Why this and not something else.** BFS visits accounts in order of hops, which
matches "who is one step away, who is two steps away". DFS could go deep along one
route first and would need more re-exploring.

**Worked example.** A→B at 1, B→C at 2, C→D at 5, and A→C directly at 10.

- Hop 1 reaches B at time 1 and C at time 10. From C at 10 nothing qualifies.
- Hop 2 goes from B to C at time 2, which is earlier than 10. Explore C again.
- Hop 3 goes from C to D at time 5. Path: A → B → C → D.

An ordinary BFS would mark C as visited and never find D.

**Likely questions**

1. *How do you rebuild the path?* Each step points to the step before it. We follow
   these parent pointers back to the origin and reverse the list.
2. *Can it run for ever around a loop?* No. Times strictly increase along a path and
   the hops are limited. Money returning to the origin is recorded but not followed.
3. *Does it prove this exact money moved?* No. Money is interchangeable, so the trail
   shows where it could have gone. Ordinary payments appear too, and `--since` helps
   to focus on the suspicious period.

---

## 16. Evaluation

`khoj/evaluate.py`

**In simple words.** Compare the flagged accounts with the planted ones.

- **Precision:** of the accounts we flagged, how many were guilty?
- **Recall:** of the guilty accounts, how many did we flag?
- **F1:** one number that is high only when both are high.

**Why this and not something else.** Accuracy would mislead. If 9% of accounts are
guilty, a program that flags nobody is 91% "accurate".

**Worked example.** We flag A, B, C and D. The guilty are A, B and E. Two flags are
correct, so precision is 2/4, recall is 2/3 and F1 is 4/7, about 0.571.

**Likely questions**

1. *Why test on different seeds?* We tuned on seed 42. Testing on the same data would
   only show that we fitted it. Seeds 101, 102 and 103 were used once, at the end.
2. *Do the detectors see the answers?* No. Only this module opens
   `ground_truth.csv`, after detection, and a test checks the source code for it.
3. *What is still unfair about the test?* The unseen seeds come from the same
   generator, and our tuned funnel limits match its ranges. Real data would be
   harder.

---

## 17. Report and CLI

`khoj/report.py`, `khoj/cli.py`

**In simple words.** The CLI reads the command, calls the engine and prints text.
All wording and layout is in `report.py`.

**Why this and not something else.** Keeping text apart from logic means a dashboard
could reuse the engine without copying anything.

**Worked example.** `trace --account NOPE` prints "Unknown account: NOPE" and how to
search for IDs, then exits with code 1.

**Likely questions**

1. *Why print `->` and not an arrow symbol?* Some Windows terminals cannot display
   the symbol, and printing it can even crash the program.
2. *How do you avoid tracebacks?* `main` catches the errors we expect, such as
   missing files or bad values, and prints their message. Real bugs still show.
3. *Why end with a disclaimer?* A flag is a reason to look, not a verdict. An
   innocent shop or family can match a pattern.

---

## 18. Benchmarks

`benchmarks/`

**In simple words.** Run our version and a simple version of the same job, check
that they agree, and compare the times.

**Why this and not something else.** Big-O describes growth, not actual speed. Only
measuring shows at what size the better algorithm starts to win.

**Worked example.** For five runs of 1.0, 1.1, 1.0, 5.0 and 1.1 seconds the median is
1.1. The average would be 1.84, spoiled by one interruption.

**Likely questions**

1. *Why the median?* Other programs sometimes interrupt a run. The median ignores
   such outliers.
2. *Why do some naive versions win at small sizes?* Our structures do extra work per
   item, such as method calls and hashing. That fixed cost pays off only when n is
   large enough.
3. *What does a straight line on a log-log chart mean?* The time grows like a power
   of n, and the slope is the power: slope 1 is O(n), and slope 2 is O(n²).

---

## 19. Dashboard

`dashboard/app.py`, `dashboard/style.css`, `dashboard/theme_toggle.js`,
`.streamlit/config.toml`

**In simple words.** After signing in, a web page whose menu has four sections: monitoring,
payments, admin panel and settings. It asks the engine for results and draws them.

**Why this and not something else.** Streamlit builds a page from plain Python. We
write HTML only for the sign-in panel, the banner, the number cards and the 3D view. The green and gold colours are
settings in `config.toml`, and `style.css` styles what the settings cannot. Its media
queries change the layout by screen width: up to 1000 pixels the form has two fields in
a row, and up to 640 pixels (a phone) it has one. The side menu also turns into a row
of buttons on narrow screens. Both change the same value, so they always agree.

**Worked example.** Choosing HBL and typing `ACC0001` in Account search calls
`autocomplete` on HBL's trie.
Choosing an account looks up its score in a HashTable and lists its transfers from
the graph.

**Likely questions**

1. *Does the dashboard detect anything itself?* No. It calls `run_detectors`,
   `score_accounts`, `top_k` and `trace_money`, exactly like the CLI. A test checks
   that both show the same ranking.
2. *Why is there a cache?* Streamlit runs the whole file again after every click.
   The cache keeps the analysis until a data file changes.
3. *Where does the Trie pay off?* Here. It is built once and then used for every
   search, unlike in the CLI, where it is built for a single search. An employee with an
   account limit gets smaller tries, built again at each click.
4. *How does the dark theme work?* `config.toml` has a light and a dark set of colours, and
   in `style.css` `light-dark(a, b)` means a in light and b in dark. Streamlit can only
   switch from its own menu, so our button in `theme_toggle.js` opens that menu unseen,
   presses Light or Dark and closes it. The page is not reloaded, so you stay signed in.
5. *How are page changes made smooth?* Each page sits in a container named after it. A new
   page means a new CSS class, and that starts a 0.35 second fade. If the computer asks
   for less motion, the page fades but does not move.

---

## 20. Adding payments

`khoj/payments.py`, `khoj/samples.py`, and `new_findings` in `khoj/scoring.py`

**In simple words.** Plan the payments, check them, save them, analyse everything
again, and show only the flags that were not there before.

**Why this and not something else.** We recheck every account instead of only the ones
that were paid. One payment can complete a loop through accounts it does not touch, so
checking only the sender and receiver would miss the others.

**Worked example.** A pays B 50,000 and B pays C 47,500. Nothing is flagged. Then C pays
A 45,125. The loop is now closed, so A, B and C each go from score 0 to 40.

**Likely questions**

1. *Why separate files for added payments?* The generated files stay the same, so our
   README results can be repeated. Deleting two files undoes everything.
2. *How do you know what is new?* We put every old account and reason in a HashTable.
   A flag whose account and reason are not in it is new. If a funnel grows, its reason
   changes, so it is shown again.
3. *What if one payment in a group is wrong?* Nothing is saved. We check all of them,
   with the loader's own rules, before writing the first line.
4. *Why do 13 of the 25 test accounts have no flag?* A detector that flags everyone is
   useless, so we also check that it stays quiet. The people who paid the mule may be
   victims, and Khoj does not flag them.
5. *What if someone gives the wrong bank?* `check_bank` compares it with the saved account
   and refuses the payment, naming the right bank. A new account is saved with the bank
   that was chosen.

---

## 21. Users and permissions

`khoj/users.py`, and the "Signing in" part of `dashboard/app.py`

**In simple words.** Users are rows in a CSV file, loaded into our HashTable by name.
Each has a role, and the role decides which actions are allowed. An employee can also
have a limit: a first account number and how many accounts they may check.

**Why this and not something else.** We never save a password. We save a *hash*: a
scramble that cannot be reversed. To check a password, we scramble what was typed and
compare. Python's standard library already has this (`pbkdf2_hmac`), and nobody should
invent their own password scrambling.

**Worked example.** An employee signs in. `user.may("remove added payments")` finds the
action in `ADMIN_ONLY` and the role is not admin, so the answer is no and the remove
button is never drawn. With a limit of 100 accounts starting at 101, `can_see` allows
ACC000101 to ACC000200, because 200 - 101 = 99 is below 100, but 201 - 101 = 100 is not.

**Likely questions**

1. *What is the salt for?* It is a random value mixed into each password. Two people with
   the same password get different hashes, so a ready-made table of hashes is useless.
2. *Why repeat the hash 600,000 times?* One sign-in takes about a quarter of a second,
   which nobody notices. Someone guessing millions of passwords pays that every time.
3. *Is our HashTable's hash the same thing?* No. That one is fast and only spreads keys
   over buckets. A password hash must be slow and impossible to reverse.
4. *What if an admin removes someone who is signed in?* The file is read again at every
   click, so they are out at their next click.
5. *Why analyse all the data if an employee sees only a part?* Suppose A, B and C form a
   loop and the employee may only see A. Without B's payments there is no loop to find.
   So we analyse everything first and hide results afterwards, in `LimitedAnalysis`.

---

## 22. 3D view

`khoj/scenes.py`, `dashboard/scene3d.html`

**In simple words.** An animated tour of what Khoj does. Python picks what to show from
results the engine already has, and gives every ball a position (x, y, z). A small
script in the browser turns the balls and draws them. The same scenes appear on the
pages they belong to. There the page passes in what the user chose, such as one loop.

**Why this and not something else.** A 3D library would do more than we need, and we
could not explain its code. We need only two ideas: turning a point, and perspective.

**Worked example.** Drawing one ball, with the camera 4 away from the middle:

1. *Turn* it by an angle `a` around the upright axis: `x' = x cos a - z sin a` and
   `z' = x sin a + z cos a`. The point (1, 0, 0) turned by 90 degrees lands on (0, 0, 1).
2. *Tilt* it in the same way, so that we look down from above.
3. *Perspective*: multiply x and y by `4 / (4 + z)`. At z = 0 that is 1. At z = 1
   (further away) it is 0.8, so the ball is smaller and closer to the middle.

**Likely questions**

1. *How does a near ball cover a far one?* We sort the balls by depth and draw the
   furthest first. This is called the painter's algorithm. Sorting n balls is O(n log n).
2. *How does the animation move?* The browser asks for a new picture many times a
   second. Each time we work out how far each payment has travelled and draw it all again.
3. *Are the scenes invented?* No. They use the loops, funnels, groups, scores and trail
   that the engine returned. A test compares the loop scene with the engine's loop. Large
   scenes show only some of the accounts, and the text gives the full numbers.
