"""Every tunable number in Khoj.

Pairs such as (3, 6) are inclusive (minimum, maximum) ranges.
"""

# --- File names -----------------------------------------------------------
TRANSACTIONS_FILE = "transactions.csv"
ACCOUNTS_FILE = "accounts.csv"
BLACKLIST_FILE = "blacklist.csv"
GROUND_TRUTH_FILE = "ground_truth.csv"
ADDED_TRANSACTIONS_FILE = "added_transactions.csv"  # typed in by a user
ADDED_ACCOUNTS_FILE = "added_accounts.csv"
ADDED_DEVICE_START = 90_001     # above every generated device and SIM number

CHANNELS = ("RAAST", "JAZZCASH", "EASYPAISA")
ACCOUNT_TYPES = ("personal", "merchant")
# Real bank names, but every account at them is invented.
BANKS = ("HBL", "UBL", "MCB Bank", "Meezan Bank", "Allied Bank", "Bank Alfalah",
         "National Bank", "Faysal Bank")
BLACKLIST_TYPES = ("account", "device", "phone")

# --- Detection: circular flow ---------------------------------------------
CYCLE_MIN_HOPS = 3              # 2 hops is just A paying B and B repaying A
CYCLE_MAX_HOPS = 6
CYCLE_WINDOW_HOURS = 72         # first transfer to last transfer
CYCLE_MIN_HOP_RATIO = 0.70      # each hop carries at least 70% of the last...
CYCLE_MAX_HOP_RATIO = 1.00      # ...and never more than arrived

# --- Detection: linked accounts -------------------------------------------
CLUSTER_MIN_ACCOUNTS = 3

# --- Detection: rapid funnel ----------------------------------------------
FUNNEL_MIN_SENDERS = 5
FUNNEL_INFLOW_HOURS = 24
FUNNEL_OUTFLOW_HOURS = 5        # after the latest payment in; tuned from 6
FUNNEL_MIN_OUTFLOW_RATIO = 0.85  # tuned from 0.80

# --- Risk score -----------------------------------------------------------
SIGNAL_WEIGHTS = (("cycle", 40), ("blacklist", 40), ("funnel", 30),
                  ("shared_identity", 20))
MAX_SCORE = 100
MEDIUM_RISK_SCORE = 30          # shared identity alone (20) stays LOW
HIGH_RISK_SCORE = 60

# --- Reports and evaluation -----------------------------------------------
TRACE_LINES_PER_HOP = 8
EVALUATION_EXAMPLES = 3
UNSCORED_ROLES = ("sender", "cash_out")  # recorded, but not counted as fraud

# --- Generator: size and time ---------------------------------------------
MIN_TRANSACTIONS = 1_000
MAX_TRANSACTIONS = 100_000
TRANSACTIONS_PER_ACCOUNT = 10
START_DATE = "2026-01-01T00:00:00"
SIMULATION_DAYS = 60

# How busy each hour of the day is, from midnight to 11pm.
HOUR_WEIGHTS = (1, 1, 1, 1, 1, 2, 3, 5, 8, 10, 12, 12,
                12, 11, 10, 10, 11, 12, 13, 13, 11, 8, 5, 2)

# --- Generator: normal behaviour ------------------------------------------
MERCHANT_SHARE = 0.08           # fraction of accounts that are merchants
EMPLOYED_SHARE = 0.40           # fraction of personal accounts with a salary
SALARY_RANGE = (30_000, 150_000)
CONTACTS_PER_ACCOUNT = 4        # people each account pays again and again
SHOPS_PER_ACCOUNT = 3
PERSON_PAYMENT_WEIGHT = 45      # relative frequency of everyday payments
SHOP_PAYMENT_WEIGHT = 40
BILL_PAYMENT_WEIGHT = 15

# --- Generator: legitimate lookalikes (never labelled as fraud) -----------
FAMILY_SHARE = 0.08             # fraction of accounts in a shared-phone family
FAMILY_SIZES = (2, 3, 4, 5)
FAMILY_SIZE_WEIGHTS = (50, 25, 17, 8)
ACCOUNTS_PER_FRIEND_CIRCLE = 40
FRIEND_CIRCLE_SIZE = (2, 4)
FRIEND_CIRCLE_TRANSFERS = (4, 10)
FRIEND_CIRCLE_DAYS = (3, 20)
ACCOUNTS_PER_BUSY_SHOP_DAY = 20
BUSY_SHOP_CUSTOMERS = (6, 25)
SHOP_PAYS_SUPPLIER_CHANCE = 0.30
SHOP_SUPPLIER_SHARE = (0.40, 0.95)  # part of the day's takings paid onward

# --- Generator: planted fraud ---------------------------------------------
ACCOUNTS_PER_PATTERN = 125      # one loop, one ring and one funnel per 125
HARD_CASE_CHANCE = 0.15         # careful fraudsters who break our thresholds

LOOP_SIZE = (3, 6)
LOOP_AMOUNT = (20_000, 300_000)
LOOP_HOURS = (2, 48)
LOOP_CUT = (0.01, 0.08)
HARD_LOOP_HOURS = (90, 150)     # hard case 1: money moves slowly
HARD_LOOP_CUT = (0.35, 0.50)    # hard case 2: one account keeps a big cut

RING_SIZE = (3, 8)
TRANSITIVE_RING_CHANCE = 0.50   # linked in a chain, not all by one device

FUNNEL_SENDERS = (6, 12)
FUNNEL_AMOUNT = (3_000, 40_000)
FUNNEL_COLLECT_HOURS = (3, 20)
FUNNEL_FORWARD_HOURS = (1, 5)
FUNNEL_FORWARD_SHARE = (0.85, 0.98)
FUNNEL_CASH_OUT_ACCOUNTS = (1, 2)
HARD_FUNNEL_COLLECT_HOURS = (60, 100)  # hard case 1: collects slowly
HARD_FUNNEL_FORWARD_HOURS = (12, 30)   # hard case 2: sits on the money
MULE_FROM_RING_CHANCE = 0.30    # some mules also belong to a device ring

# --- Generator: blacklist -------------------------------------------------
BLACKLISTED_FRAUD_SHARE = 0.10  # fraction of fraud accounts already known
