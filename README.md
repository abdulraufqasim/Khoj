<img src="dashboard/logo.svg" alt="Khoj logo" width="72">

# Khoj: graph-based fraud ring detection

Khoj finds possible fraud rings and mule accounts in **synthetic** payment data
modelled on Pakistani wallets and instant transfers (Raast, JazzCash, Easypaisa).
It is a university Data Structures (Lab) project. Every core data structure is
written from scratch, and the engine needs only Python's standard library.

| It looks for | Using |
|---|---|
| Money that travels in a circle | Bounded-depth DFS on a directed weighted graph |
| Accounts sharing devices or SIMs, even indirectly | Union-Find |
| Many senders paying one account that quickly empties | Sliding windows on a Deque |
| Known bad accounts, devices and SIMs | HashTable |
| The riskiest accounts overall | MinHeap of size K |
| Where the money went next | BFS with parent pointers |
| Account IDs by bank and prefix | One Trie for each bank |

More detail: [complexity analysis](docs/COMPLEXITY.md) and
[viva guide](docs/VIVA_GUIDE.md).

## Setup

You need Python 3.10 or newer. We have run it on Python 3.15.1 on Windows 11 only.

The CLI engine works without installing anything. The web dashboard uses FastAPI
and PostgreSQL. Install `requirements-dev.txt` to run tests and benchmarks too.
Run these from the project folder.

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
```

**Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

If you created `.venv`, use its Python in the commands below too.

## Commands

```
python -m khoj.cli generate  --transactions 10000 --seed 42 --out data/
python -m khoj.cli analyze   --data data/ --top 10
python -m khoj.cli trace     --data data/ --account ACC000123 --hops 4
python -m khoj.cli search    --data data/ --bank HBL --prefix ACC0001
python -m khoj.cli add       --data data/ --from 123 --from-bank "MCB Bank" --to 456 --to-bank "Faysal Bank" --amount 50000 --time 2026-03-19T10:00:00
python -m khoj.cli remove-added --data data/
python -m khoj.cli evaluate  --data data/
python -m khoj.cli benchmark
```

- `generate` accepts 1,000 to 100,000 transactions. The same seed always gives the
  same files.
- `trace` also accepts `--since 2026-01-29T19:09:16`, to ignore earlier transfers.
  Reports show when each pattern began.
- `add` records one payment, checks every account again and prints only what is new.
  `remove-added` undoes payments added to the local CSV data folder. Dashboard-added
  payments are stored in PostgreSQL and removed from the dashboard. See
  [Adding payments](#adding-payments).
- Every account belongs to one of eight banks: HBL, UBL, MCB Bank, Meezan Bank, Allied
  Bank, Bank Alfalah, National Bank or Faysal Bank. `search` and `add` need the bank too.
  Only the names are real. We hand them out in turn, and no detector uses them.
- `benchmark` takes one to two minutes and saves to `benchmarks/results/`.

## Web dashboard

The dashboard is a FastAPI web app with a banking look and a menu with four sections:

| Section | Pages |
|---|---|
| Monitoring | Ranked accounts, Rings, Money trail, Account search, 3D view |
| Payments | New payment, Test accounts |
| Admin panel | Manage logins, Data source |
| Settings | My account (change your own password) |

On phones and small tablets the menu becomes a row of buttons at the top.

**GitHub** and **LinkedIn** buttons for each listed team member are at the bottom of every page and below the sign-in
form.

The **Dark theme** button is next to **Sign out**. Your browser remembers your choice.

**3D view** is an animated tour in eight scenes: payments, a loop, a mule account,
linked accounts, the blacklist, the risk score, a money trail and account search. Each
scene is drawn from the current results and names the data structure behind it. The
scenes also play on their own pages, where they follow what you choose: another loop,
another account, more hops. They start by themselves. Press **Pause** to stop one.

The web app calls the same engine as the CLI and has no detection logic of its own.
It uses PostgreSQL for logins and payments added from the dashboard. The bundled
synthetic data is read-only.

```
python -m pip install -r requirements.txt
$env:DATABASE_URL = "your PostgreSQL connection string"
$env:SESSION_SECRET = "a private value at least 32 characters long"
$env:SETUP_CODE = "a separate private setup code"
python -m uvicorn app:app --reload
```

It opens at `http://127.0.0.1:8000`. To deploy on Vercel with Neon PostgreSQL,
follow [docs/DEPLOY.md](docs/DEPLOY.md).

### Signing in

There is no default password. The first time you open the dashboard it asks you to
create the admin account. The admin adds and removes everyone else's login on the
**Manage logins** page.

| | Admin | Employee |
|---|---|---|
| View ranked accounts, rings, money trails and search | All accounts | Accounts the admin allows |
| Add payments and recheck | Any account | Accounts the admin allows |
| Change their own password | Yes | Yes |
| Remove added payments | Yes | No |
| Use the 25 test accounts | Yes | No |
| View the bundled data source | Yes | No |
| Add and remove logins, set limits, reset employee passwords | Yes | No |

**Account limits.** For each employee the admin picks a first account number and how many
accounts, for example 100 accounts from `ACC000001` to `ACC000100`, or all accounts. A
new employee gets the first 100 unless the admin changes it. A new limit applies at the
employee's next click.

- Khoj still analyses all the data, because a ring can cross the limit. The limit only
  hides results.
- An employee sees a pattern if one of their own accounts is flagged in it. The evidence
  names the other accounts in that pattern.
- A money trail shows a payment only if one side of it is the employee's account.

User password hashes and account limits are stored in PostgreSQL, never plain-text
passwords. Keep the database connection string private. If the only admin forgets
their password, an admin can reset an employee's password; set up database recovery
before using the dashboard for anything important.

The login controls dashboard access. The CLI remains available to anyone who has
the project files.

## Adding payments

On the dashboard's **New payment** page:

1. Choose how the money moves: one pays the next, a circle, or many paying one.
2. Choose how many accounts (up to 15) and type their numbers. `123` means `ACC000123`.
   A number that does not exist yet becomes a new personal account.
   Choose the bank of each account. For an existing account it must be the right one.
3. Set the amount, the date and time, the minutes between payments, and how much each
   account passes on. You can still edit each payment in the table.
4. Press **Add payments and check all accounts**. The page shows each account with
   something new, its old and new score, and the reason.

Added payments and any newly created accounts are stored in PostgreSQL. The bundled
CSV files never change. `evaluate` ignores dashboard-added payments, because the
answer key knows nothing about them. The CLI's `remove-added` command only removes
payments from its local CSV data folder; remove dashboard payments from the dashboard.

### 25 ready-made test accounts

The **Test accounts** page lists 25 accounts, `ACC800001` to `ACC800025`. One button
adds them with 22 payments and compares what Khoj finds with what we expect:

| Accounts | What they do | Expected |
|---|---|---|
| 4 and 3 | Money goes round in a circle | Loop |
| 4 | Share one device | Linked accounts |
| 8 | Pay the mule account | No flag |
| 1 | Mule: 8 payments in, then all out | Funnel |
| 1 | Receives the mule's money | No flag |
| 4 | Ordinary payments | No flag |

All 25 give the expected result. This only shows that each detector works on a clear
case. It is not an accuracy measurement; see [Accuracy](#accuracy) for that.

### From the command line

Closing a circle, after two earlier payments:

```
> python -m khoj.cli add --data data/ --from 700003 --from-bank "Meezan Bank" --to 700001 --to-bank HBL --amount 46000 --time 2026-03-19T12:00:00
Added ADD0000003: ACC700003 -> ACC700001
Checked all 1,003 accounts.
3 accounts have something new:

ACC700001   score 0 -> 40   MEDIUM RISK
     - Part of a 3-account loop: ACC700001 -> ACC700002 -> ACC700003 ->
       ACC700001, PKR 50,000, completed in 2h 00m.
```

The other two accounts follow in the same way.

## Sample output

`python -m khoj.cli analyze --data data/ --top 2` on seed 42:

```
===============================================================================
KHOJ RISK REPORT
===============================================================================
Transactions: 10,000   Accounts: 1,000   Rejected rows: 0
Found: 7 loops, 9 funnels, 24 linked clusters, 19 blacklist matches

Top 2 of 144 flagged accounts

  1. ACC000651   score 80/100   HIGH RISK
     - Blacklist match: device DEV00499 is on the blacklist.
     - Part of a 6-account loop: ACC000651 -> ACC000397 -> ACC000383 ->
       ACC000260 -> ACC000766 -> ACC000964 -> ACC000651, PKR 48,593, completed
       in 30h 40m. Began 2026-02-16T20:07:40.

  2. ACC000137   score 70/100   HIGH RISK
     - Blacklist match: device DEV00189 is on the blacklist.
     - Rapid funnel: 11 senders paid in PKR 258,510 within 7h 17m, then PKR
       236,248 left within 5h. Began 2026-01-29T19:09:16.

Flags are leads for human review, not proof of fraud.
```

## Risk score

| Signal | Points |
|---|---|
| Circular flow | 40 |
| Blacklist match | 40 |
| Rapid funnel | 30 |
| Shared identity | 20 |

Scores are capped at 100. LOW is below 30, MEDIUM is 30 to 59 and HIGH is 60 or
more. Every threshold is in `khoj/config.py`.

## Accuracy

### Method

1. We tuned on seed 42 only.
2. We froze the thresholds.
3. We ran seeds 101, 102 and 103 once and changed nothing afterwards.

Results are per account. Loop members, ring members and funnel mules count as fraud.
Funnel senders and cash-out accounts are recorded in the data but not scored.
Blacklist flags are left out, because some entries come from planted fraud.

### Results on unseen seeds

Each cell is precision / recall / F1.

**100,000 transactions** (80 of each pattern)

| | Seed 101 | Seed 102 | Seed 103 |
|---|---|---|---|
| Circular loops | 0.914 / 0.793 / 0.849 | 0.965 / 0.914 / 0.939 | 0.945 / 0.828 / 0.883 |
| Shared identity | 0.480 / 1.000 / 0.649 | 0.461 / 1.000 / 0.631 | 0.476 / 1.000 / 0.645 |
| Rapid funnels | 0.546 / 0.887 / 0.676 | 0.549 / 0.912 / 0.685 | 0.527 / 0.963 / 0.681 |
| **Overall, any flag** | 0.580 / 0.904 / 0.707 | 0.585 / 0.957 / 0.726 | 0.586 / 0.922 / 0.717 |
| Overall, score 30 or more | 0.806 / 0.424 / 0.555 | 0.848 / 0.476 / 0.610 | 0.816 / 0.448 / 0.579 |

**10,000 transactions** (8 of each pattern, so results swing more)

| | Seed 101 | Seed 102 | Seed 103 |
|---|---|---|---|
| Circular loops | 1.000 / 0.576 / 0.731 | 1.000 / 0.854 / 0.921 | 1.000 / 1.000 / 1.000 |
| Shared identity | 0.466 / 1.000 / 0.636 | 0.462 / 1.000 / 0.632 | 0.526 / 1.000 / 0.689 |
| Rapid funnels | 0.500 / 1.000 / 0.667 | 0.727 / 1.000 / 0.842 | 0.538 / 0.875 / 0.667 |
| **Overall, any flag** | 0.549 / 0.827 / 0.660 | 0.616 / 0.934 / 0.742 | 0.659 / 1.000 / 0.794 |
| Overall, score 30 or more | 0.771 / 0.333 / 0.466 | 0.935 / 0.473 / 0.628 | 0.882 / 0.542 / 0.672 |

Seed 103's perfect loop score is luck: none of its 8 planted loops happened to be a
hard case.

### Typical mistakes

**False alarms**

- *Families.* Three or more relatives sharing a device look exactly like a small
  ring. This is the largest group, and the reason the signal has a low weight.
- *Busy shops.* A shop with many customers that pays its supplier the same evening
  behaves like a funnel. Every funnel false alarm we checked was a merchant.
- *Innocent loops.* Occasionally ordinary payments of similar size form a circle.

**Missed fraud**

- *Careful loops.* The money moved too slowly, or one member kept a large cut. Every
  missed loop we checked was one of these planted hard cases.
- *Careful mules.* They collected over several days or waited before paying out. One
  mule on seed 42 was missed because unrelated income hid the pattern.
- *Rings below score 30.* A ring linked only by devices scores 20, so the "score 30
  or more" row misses it.

### What we tuned

| Setting | Before | After | F1 on seed 42 (100,000), changed alone |
|---|---|---|---|
| Funnel outflow window | 6 h | 5 h | 0.619 to 0.667 |
| Funnel minimum outflow | 80% | 85% | 0.619 to 0.635 |

Together they raised funnel F1 to 0.679. We left two settings alone although a
change scored better, because it would have changed what the pattern means. A
one-week loop window gave F1 0.908 against 0.841, but a week is not "a short time".
A minimum cluster of 5 gave 0.746 against 0.654 by ignoring small rings.

To see every value we tried, run `python -m benchmarks.tune_thresholds`.

## Benchmarks

Median of 5 runs on an Intel Core i7-7600U laptop with 8 GB of memory, Python 3.15.1.
Both versions gave the same answer at every size. No naive version reached the
60-second limit, so none was stopped. Raw data:
[timings.csv](docs/benchmarks/timings.csv).

| At 100,000 transactions | Khoj | Naive | Result |
|---|---|---|---|
| HashTable: 1,000 lookups | 1.3 ms | 170.6 ms | 128 times faster |
| Union-Find: all clusters | 174 ms | 5,269 ms | 30 times faster |
| Trie: 1,000 prefix searches | 5.8 ms | 386.3 ms | 66 times faster |
| MinHeap: top 10 of 1,342 | 0.38 ms | 1.45 ms | 3.8 times faster |
| Deque: all funnels | 813 ms | 406 ms | **2 times slower** |

![HashTable against a linear scan](docs/benchmarks/hash_table.png)
![Union-Find against comparing every pair](docs/benchmarks/union_find.png)
![Trie against scanning every ID](docs/benchmarks/trie.png)
![MinHeap against repeated maximum](docs/benchmarks/min_heap.png)

### Where our version loses

**The Deque loses on our dataset at every size.** Half the accounts
receive 5 payments or fewer, so there is almost nothing to rescan, while the sliding
window pays for linked-list nodes and hash updates on every transfer.

![Deque against rescanning, whole dataset](docs/benchmarks/deque.png)

To check that explanation we measured one account that gets busier. The two are equal
at about 250 payments. At 5,000 payments the Deque is 17 times faster (50 ms against
847 ms), because it is O(d) and rescanning is O(d²).

![Deque against rescanning, one busy account](docs/benchmarks/busy_account.png)

**At 1,000 transactions** (100 accounts) the naive HashTable, Union-Find and MinHeap
rivals are also slightly faster. Simple loops win when there is little to loop over.
Union-Find is still marginally behind at 5,000.

**Building has a cost.** At 100,000 transactions, building the HashTable takes 21 ms
and the Trie 30 ms. For a single prefix search, scanning every ID (about 0.4 ms) is
faster than building a Trie first.

### Whole analysis

| Stage at 100,000 transactions | Time |
|---|---|
| Load, validate and build the graph | 1.83 s |
| Funnels | 0.80 s |
| Loops | 0.30 s |
| Linked accounts | 0.19 s |
| Score and rank | 0.01 s |
| **Total** | **3.13 s** |

The complete `analyze` command took about 3.2 seconds. Loading is the slowest part.

![Total analysis time](docs/benchmarks/pipeline.png)

## Limitations

- **The test data is ours.** The unseen seeds come from the same generator, and the
  tuned funnel limits match its ranges (mules pay out within 5 hours and forward at
  least 85%). Expect worse results on real data.
- **Fraud is far more common here** than in reality: roughly 8% to 9% of accounts. With
  rarer fraud, precision would be lower.
- **Every planted fraudster is a personal account.** No detector uses the account
  type, because ignoring merchants would exploit that.
- **Balances are not tracked.** An account can send more than it received.
- **Loop search is exponential in depth.** It is fast here because the time and amount
  limits remove most paths. Dense data with similar amounts would be slower.
- **A money trail shows possible routes**, including ordinary payments. It does not
  prove that the same money moved.
- **It is a batch tool.** Everything is held in memory, and each added payment
  recalculates everything. That is simple and always correct, but slower than updating
  only the accounts involved.
- **The login is a classroom version.** It does not limit wrong guesses, and refreshing
  the browser signs you out. A real bank would need much more.
- **Dashboard data uses PostgreSQL.** The bundled synthetic data remains read-only;
  the web dashboard does not switch to arbitrary server folders.

- **Data made before banks were added must be generated again.** `accounts.csv` now has a
  `bank` column, and Khoj says so if it is missing.
## Ethics

- All data is synthetic. No real customer or banking data is used, and identifiers
  such as `ACC000123` are obviously fake.
- Khoj supports a human investigator. It must not block or accuse anyone by itself:
  families, shops and friends can match these patterns.

## Project layout

```
khoj/structures/   hash table, graph, union-find, deque, min-heap, trie
khoj/detectors/    loops, shared identity, funnels, blacklist
khoj/              generator, loader, added payments, test accounts, users,
                   scoring, tracing, evaluation, report, CLI
benchmarks/        naive versions, benchmark runner, plots, threshold tuning
dashboard/         web UI, logos and 3D scene viewer
app.py             Vercel FastAPI entry point
docs/DEPLOY.md     Vercel and Neon deployment
tests/             pytest suite
docs/              complexity analysis, viva guide, benchmark results
data/              generated CSV files and local CLI-added payments
```
