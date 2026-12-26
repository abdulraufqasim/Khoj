"""Builds a synthetic payment network with fraud hidden inside it.

Order of work:
    1. create accounts and decide who is a merchant
    2. plant fraud: device rings, circular loops, rapid funnels
    3. add lookalikes: families, friend circles, busy shops
    4. add salaries, then everyday payments until the target size is reached
    5. sort by time and only then number the transactions, so that neither an
       ID nor a row's position gives the fraud away

Every random choice uses one random.Random(seed), so the same seed always
gives the same files. We do not track balances: accounts never run out.
"""

import csv
import random
from pathlib import Path

from khoj import config
from khoj.models import (Account, Transaction, bank_in_turn, format_timestamp,
                         parse_timestamp)

HOUR = 3600
DAY = 24 * HOUR


class GeneratedData:
    """Everything that will be written to the four CSV files."""

    def __init__(self, transactions, accounts, blacklist, ground_truth):
        self.transactions = transactions
        self.accounts = accounts
        self.blacklist = blacklist        # (entry_type, value)
        self.ground_truth = ground_truth  # (pattern_id, type, account_id, role)


def generate_dataset(transaction_count, seed):
    """Return a GeneratedData with exactly transaction_count transactions."""
    if not config.MIN_TRANSACTIONS <= transaction_count <= config.MAX_TRANSACTIONS:
        raise ValueError(
            f"transactions must be between {config.MIN_TRANSACTIONS} "
            f"and {config.MAX_TRANSACTIONS}, got {transaction_count}")
    return _World(transaction_count, random.Random(seed)).build()


def write_dataset(data, out_dir):
    """Write the four CSV files, replacing any that already exist."""
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)

    _write_csv(folder / config.TRANSACTIONS_FILE,
               ("txn_id", "sender_id", "receiver_id", "amount", "timestamp", "channel"),
               [(t.txn_id, t.sender_id, t.receiver_id, t.amount,
                 format_timestamp(t.timestamp), t.channel) for t in data.transactions])
    _write_csv(folder / config.ACCOUNTS_FILE,
               ("account_id", "account_type", "device_id", "phone_id", "bank"),
               [(a.account_id, a.account_type, a.device_id, a.phone_id, a.bank)
                for a in data.accounts])
    _write_csv(folder / config.BLACKLIST_FILE, ("entry_type", "value"), data.blacklist)
    _write_csv(folder / config.GROUND_TRUTH_FILE,
               ("pattern_id", "pattern_type", "account_id", "role"), data.ground_truth)


def _write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


class _World:
    """The half-built network. Each method adds one kind of behaviour."""

    def __init__(self, transaction_count, rng):
        self.rng = rng
        self.target = transaction_count
        self.start = parse_timestamp(config.START_DATE)
        self.payments = []      # (timestamp, sender, receiver, amount)
        self.ground_truth = []
        self._create_accounts(transaction_count // config.TRANSACTIONS_PER_ACCOUNT)

    def build(self):
        pattern_count = max(1, len(self.accounts) // config.ACCOUNTS_PER_PATTERN)
        ring_members = self._plant_rings(pattern_count)
        self._plant_loops(pattern_count)
        self._plant_funnels(pattern_count, ring_members)

        self._add_families()
        self._add_friend_circles()
        self._add_busy_shop_days()

        self._add_salaries()
        self._add_everyday_payments()

        return GeneratedData(self._number_transactions(), self.accounts,
                             self._make_blacklist(), self.ground_truth)

    # --- Accounts ---------------------------------------------------------

    def _create_accounts(self, count):
        """Give every account its own device and SIM. Sharing comes later."""
        device_numbers = list(range(1, count + 1))
        phone_numbers = list(range(1, count + 1))
        self.rng.shuffle(device_numbers)
        self.rng.shuffle(phone_numbers)
        self.accounts = [
            Account(f"ACC{i + 1:06d}", "personal",
                    f"DEV{device_numbers[i]:05d}", f"SIM{phone_numbers[i]:05d}",
                    bank_in_turn(i + 1))
            for i in range(count)
        ]
        self.account_by_id = {a.account_id: a for a in self.accounts}

        ids = [a.account_id for a in self.accounts]
        self.rng.shuffle(ids)
        merchant_count = int(count * config.MERCHANT_SHARE)
        merchants = ids[:merchant_count]
        for merchant in merchants:
            self.account_by_id[merchant].account_type = "merchant"

        # Split merchants into utility companies, employers and shops.
        biller_count = max(1, merchant_count // 20)
        employer_count = max(1, merchant_count // 8)
        self.billers = merchants[:biller_count]
        self.employers = merchants[biller_count:biller_count + employer_count]
        self.shops = merchants[biller_count + employer_count:]

        self.people = ids[merchant_count:]
        self.unassigned = list(self.people)  # people not yet in a special group
        self.contacts = {
            person: self._pick_others(person, config.CONTACTS_PER_ACCOUNT)
            for person in self.people
        }

    def _pick_others(self, person, count):
        others = self.rng.sample(self.people, count + 1)
        return [other for other in others if other != person][:count]

    def _take_people(self, count):
        """Remove and return people, so that special groups never overlap."""
        return [self.unassigned.pop() for _ in range(count)]

    # --- Planted fraud ----------------------------------------------------

    def _plant_rings(self, count):
        """Accounts secretly run from the same devices or SIMs."""
        everyone = []
        for number in range(1, count + 1):
            members = self._take_people(self.rng.randint(*config.RING_SIZE))
            if self.rng.random() < config.TRANSITIVE_RING_CHANCE:
                # A chain: 1st and 2nd share a device, 2nd and 3rd a SIM, ...
                for i in range(1, len(members)):
                    kind = "device_id" if i % 2 == 1 else "phone_id"
                    self._share(kind, members[i - 1:i + 1])
            else:
                self._share(self.rng.choice(("device_id", "phone_id")), members)

            for member in members:
                self._label(f"RING{number:03d}", "shared_identity", member, "member")
            everyone.extend(members)
        return everyone

    def _share(self, kind, members):
        """Give every member the first member's device or phone."""
        shared_value = getattr(self.account_by_id[members[0]], kind)
        for member in members[1:]:
            setattr(self.account_by_id[member], kind, shared_value)

    def _plant_loops(self, count):
        """Money goes round a circle, shrinking a little at each hop."""
        for number in range(1, count + 1):
            members = self._take_people(self.rng.randint(*config.LOOP_SIZE))
            hops = len(members)

            hours = self.rng.uniform(*config.LOOP_HOURS)
            greedy_hop = None
            if self.rng.random() < config.HARD_CASE_CHANCE:
                if self.rng.random() < 0.5:
                    hours = self.rng.uniform(*config.HARD_LOOP_HOURS)
                else:
                    greedy_hop = self.rng.randrange(1, hops)

            # The loop's first and last transfers are exactly `hours` apart.
            offsets = sorted(self.rng.uniform(0, hours) for _ in range(hops - 2))
            offsets = [0] + offsets + [hours]
            start = self._random_time()
            amount = self.rng.randint(*config.LOOP_AMOUNT)
            for hop in range(hops):
                if hop > 0:
                    cut = config.HARD_LOOP_CUT if hop == greedy_hop else config.LOOP_CUT
                    amount = int(amount * (1 - self.rng.uniform(*cut)))
                # "+ hop" seconds keeps the order strict even after rounding.
                time = start + int(offsets[hop] * HOUR) + hop
                self._pay(time, members[hop], members[(hop + 1) % hops], amount)

            for member in members:
                role = "origin" if member == members[0] else "intermediary"
                self._label(f"LOOP{number:03d}", "circular_loop", member, role)

    def _plant_funnels(self, count, ring_members):
        """Many senders pay one mule, who quickly passes the money on."""
        available_ring_members = list(ring_members)
        self.rng.shuffle(available_ring_members)
        crews = []
        for _ in range(count):
            if self.rng.random() < config.MULE_FROM_RING_CHANCE:
                mule = available_ring_members.pop()
            else:
                mule = self._take_people(1)[0]
            cash_outs = self._take_people(
                self.rng.randint(*config.FUNNEL_CASH_OUT_ACCOUNTS))
            crews.append((mule, cash_outs))

        for number, (mule, cash_outs) in enumerate(crews, start=1):
            collect_hours = self.rng.uniform(*config.FUNNEL_COLLECT_HOURS)
            forward_hours = config.FUNNEL_FORWARD_HOURS
            if self.rng.random() < config.HARD_CASE_CHANCE:
                if self.rng.random() < 0.5:
                    collect_hours = self.rng.uniform(*config.HARD_FUNNEL_COLLECT_HOURS)
                else:
                    forward_hours = config.HARD_FUNNEL_FORWARD_HOURS

            senders = self.rng.sample(
                self.unassigned, self.rng.randint(*config.FUNNEL_SENDERS))
            start = self._random_time()
            last_arrival = start
            collected = 0
            for sender in senders:
                time = start + int(self.rng.uniform(0, collect_hours) * HOUR)
                amount = self._round_amount(self.rng.randint(*config.FUNNEL_AMOUNT))
                self._pay(time, sender, mule, amount)
                last_arrival = max(last_arrival, time)
                collected += amount

            forwarded = collected * self.rng.uniform(*config.FUNNEL_FORWARD_SHARE)
            for cash_out in cash_outs:
                time = last_arrival + int(self.rng.uniform(*forward_hours) * HOUR)
                self._pay(time, mule, cash_out, int(forwarded / len(cash_outs)))

            pattern_id = f"FUNNEL{number:03d}"
            self._label(pattern_id, "rapid_funnel", mule, "mule")
            for sender in senders:
                self._label(pattern_id, "rapid_funnel", sender, "sender")
            for cash_out in cash_outs:
                self._label(pattern_id, "rapid_funnel", cash_out, "cash_out")

    def _label(self, pattern_id, pattern_type, account_id, role):
        self.ground_truth.append((pattern_id, pattern_type, account_id, role))

    # --- Legitimate lookalikes --------------------------------------------

    def _add_families(self):
        """Relatives sharing one device: looks like a device ring."""
        remaining = int(len(self.people) * config.FAMILY_SHARE)
        while remaining > 0:
            size = self.rng.choices(config.FAMILY_SIZES, config.FAMILY_SIZE_WEIGHTS)[0]
            members = self._take_people(size)
            self._share("device_id", members)
            self._make_contacts(members)
            remaining -= size

    def _add_friend_circles(self):
        """Friends lending and repaying: can look like a circular loop."""
        for _ in range(len(self.accounts) // config.ACCOUNTS_PER_FRIEND_CIRCLE):
            members = self._take_people(self.rng.randint(*config.FRIEND_CIRCLE_SIZE))
            self._make_contacts(members)
            start = self._random_time()
            length = self.rng.randint(*config.FRIEND_CIRCLE_DAYS) * DAY
            usual_amount = self.rng.randint(1_000, 20_000)
            for _ in range(self.rng.randint(*config.FRIEND_CIRCLE_TRANSFERS)):
                sender, receiver = self.rng.sample(members, 2)
                amount = self._round_amount(usual_amount * self.rng.uniform(0.7, 1.3))
                self._pay(start + self.rng.randrange(length), sender, receiver, amount)

    def _add_busy_shop_days(self):
        """A shop with many customers in a day: looks like a funnel.

        Some shops pay a supplier that evening, which looks even more like one.
        """
        for _ in range(len(self.accounts) // config.ACCOUNTS_PER_BUSY_SHOP_DAY):
            shop, supplier = self.rng.sample(self.shops, 2)
            opening = (self.start + 9 * HOUR
                       + self.rng.randrange(config.SIMULATION_DAYS) * DAY)
            closing = opening + 11 * HOUR
            takings = 0
            customers = self.rng.sample(
                self.people, self.rng.randint(*config.BUSY_SHOP_CUSTOMERS))
            for customer in customers:
                amount = self._everyday_amount()
                self._pay(self.rng.randrange(opening, closing), customer, shop, amount)
                takings += amount
            if self.rng.random() < config.SHOP_PAYS_SUPPLIER_CHANCE:
                share = self.rng.uniform(*config.SHOP_SUPPLIER_SHARE)
                time = closing + self.rng.randrange(3 * HOUR)
                self._pay(time, shop, supplier, max(1, int(takings * share)))

    def _make_contacts(self, members):
        for member in members:
            self.contacts[member] += [other for other in members if other != member]

    # --- Normal behaviour -------------------------------------------------

    def _add_salaries(self):
        """Each employee gets the same amount from one employer every 30 days."""
        employee_count = int(len(self.people) * config.EMPLOYED_SHARE)
        for employee in self.rng.sample(self.people, employee_count):
            employer = self.rng.choice(self.employers)
            salary = self._round_amount(self.rng.randint(*config.SALARY_RANGE))
            for payday in range(0, config.SIMULATION_DAYS, 30):
                time = (self.start + payday * DAY + 9 * HOUR
                        + self.rng.randrange(2 * DAY))
                self._pay(time, employer, employee, salary)

    def _add_everyday_payments(self):
        """Fill the rest with payments to contacts, shops and utilities."""
        favourite_shops = {
            person: self.rng.sample(self.shops, config.SHOPS_PER_ACCOUNT)
            for person in self.people
        }
        kinds = ("person", "shop", "bill")
        weights = (config.PERSON_PAYMENT_WEIGHT, config.SHOP_PAYMENT_WEIGHT,
                   config.BILL_PAYMENT_WEIGHT)
        while len(self.payments) < self.target:
            sender = self.rng.choice(self.people)
            kind = self.rng.choices(kinds, weights)[0]
            if kind == "person":
                receiver = self.rng.choice(self.contacts[sender])
            elif kind == "shop":
                receiver = self.rng.choice(favourite_shops[sender])
            else:
                receiver = self.rng.choice(self.billers)
            self._pay(self._random_time(), sender, receiver, self._everyday_amount())

    # --- Small helpers ----------------------------------------------------

    def _pay(self, time, sender, receiver, amount):
        self.payments.append((time, sender, receiver, amount))

    def _random_time(self):
        """A random moment, more likely during the day than at night."""
        day = self.rng.randrange(config.SIMULATION_DAYS)
        hour = self.rng.choices(range(24), config.HOUR_WEIGHTS)[0]
        return self.start + day * DAY + hour * HOUR + self.rng.randrange(HOUR)

    def _everyday_amount(self):
        """Many small payments and a few large ones (log-normal curve)."""
        return self._round_amount(self.rng.lognormvariate(7.5, 1.0))

    @staticmethod
    def _round_amount(amount):
        """People pay round numbers: nearest PKR 10, and never below 10."""
        return max(10, int(round(amount / 10)) * 10)

    # --- Output -----------------------------------------------------------

    def _number_transactions(self):
        self.payments.sort()
        return [
            Transaction(f"TXN{number:07d}", sender, receiver, amount, time,
                        self.rng.choice(config.CHANNELS))
            for number, (time, sender, receiver, amount)
            in enumerate(self.payments, start=1)
        ]

    def _make_blacklist(self):
        """Mix a few known fraudsters with innocent and unknown entries.

        The mixture matters: if the blacklist held only planted fraud, it
        would leak the answers.
        """
        guilty = sorted({account for _, _, account, role in self.ground_truth
                         if role not in config.UNSCORED_ROLES})
        innocent = sorted(self.unassigned)
        known_count = max(1, int(len(guilty) * config.BLACKLISTED_FRAUD_SHARE))
        mistaken_count = max(1, known_count // 4)

        listed = self.rng.sample(guilty, known_count)
        listed += self.rng.sample(innocent, mistaken_count)
        entries = []
        for account_id in listed:
            account = self.account_by_id[account_id]
            entry_type = self.rng.choice(config.BLACKLIST_TYPES)
            value = {"account": account.account_id, "device": account.device_id,
                     "phone": account.phone_id}[entry_type]
            entries.append((entry_type, value))
        # Entries from elsewhere that match nobody in this dataset.
        for i in range(known_count):
            entries.append(("account", f"ACC{900_000 + i:06d}"))
        return sorted(set(entries))
