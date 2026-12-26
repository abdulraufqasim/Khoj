"""Khoj dashboard. Start it from the project folder with:

    python -m streamlit run dashboard/app.py

This file only calls the engine and draws the result. All detection, scoring,
tracing, searching and saving of payments happens inside khoj/.

Streamlit runs this whole file again after every click. The cache keeps the
loaded data, so the analysis itself runs only when the data files change.
"""

import sys
from base64 import b64encode
from datetime import datetime, timedelta
from hmac import compare_digest
from html import escape
from json import dumps
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st

# A host starts this file from anywhere, so say where the khoj folder is.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from khoj import config, users
from khoj.detectors import Detection, run_detectors
from khoj.loader import DataError, load_dataset
from khoj.models import (EPOCH, format_duration, format_money, format_timestamp,
                         parse_timestamp)
from khoj.payments import (MINIMUM_ACCOUNTS, Payment, add_payments, clean_account_id,
                           check_bank, plan_payments, remove_added)
from khoj.report import DISCLAIMER
from khoj.samples import add_samples, sample_accounts
from khoj.scenes import (as_data, blacklist_scene, build_scenes, can_see_path,
                         funnel_scene, funnel_transfers, linked_scene, loop_scene,
                         payments_scene, score_scene, search_scene, trail_scene)
from khoj.scoring import new_findings, score_accounts, top_k
from khoj.search import tries_by_bank
from khoj.structures.hash_table import HashTable
from khoj.structures.trie import Trie
from khoj.tracing import trace_money

HERE = Path(__file__).parent
LOGO = HERE / "logo.svg"
SIDE_LOGO = HERE / "logo_with_name.svg"
THEME_SCRIPT = HERE / "theme_toggle.js"
SCENE_PAGE = HERE / "scene3d.html"
SCENE_HEIGHT = 480  # pixels
TOUR_HEIGHT = 700
# Name, GitHub, LinkedIn. Add a line here for another team member.
TEAM = (
    ("Taha Imran", "https://github.com/taha-git-10",
     "https://www.linkedin.com/in/taha-imran-1411b5285"),
    ("Abdul Rauf", "https://github.com/abdulraufqasim",
     "https://www.linkedin.com/in/abdul-rauf-qasim-392671252"),
)
DEFAULT_FOLDER = "data"
SEARCH_LIMIT = 20
MAX_TRANSFERS_SHOWN = 200
MAX_PAYMENT_ACCOUNTS = 15
MONEY_COLUMN = {"Amount (PKR)": st.column_config.NumberColumn(format="localized")}
SIGNAL_NAMES = {"cycle": "Loop", "funnel": "Funnel", "shared_identity": "Linked accounts",
                "blacklist": "Blacklist"}
LEVEL_COLOURS = {"HIGH": "red", "MEDIUM": "orange", "LOW": "gray"}


class Analysis:
    """One analysed data folder, ready for every page to use."""

    def __init__(self, folder):
        self.dataset = load_dataset(folder)
        self.detection = run_detectors(self.dataset)
        self.risks = score_accounts(self.detection.flags)
        self.risk_of = HashTable()  # account ID -> AccountRisk
        for risk in self.risks:
            self.risk_of.put(risk.account_id, risk)
        self.trie = Trie()
        for account_id in self.dataset.graph.vertices():
            self.trie.insert(account_id)
        self.trie_of_bank = tries_by_bank(self.dataset.accounts)

    def can_see(self, account_id):
        return True


class LimitedAnalysis:
    """The part of an Analysis that a limited employee may see.

    Khoj still analyses all the data, because a ring can cross the limit. This
    only hides results. A pattern is shown if one of the employee's own accounts
    is flagged in it. It has the same attributes as Analysis, so every page
    works with either.
    """

    def __init__(self, whole, user):
        self.can_see = user.can_see
        self.dataset = whole.dataset
        found = whole.detection
        self.detection = Detection(
            [c for c in found.cycles if any(map(self.can_see, c.accounts))],
            [c for c in found.clusters if any(map(self.can_see, c.accounts))],
            [f for f in found.funnels if self.can_see(f.account)],
            [flag for flag in found.blacklist_flags if self.can_see(flag.account_id)])
        self.risks = [risk for risk in whole.risks if self.can_see(risk.account_id)]
        self.risk_of = HashTable()
        for risk in self.risks:
            self.risk_of.put(risk.account_id, risk)
        self.trie = Trie()
        self.account_count = 0
        for account_id in self.dataset.graph.vertices():
            if self.can_see(account_id):
                self.trie.insert(account_id)
                self.account_count += 1
        self.trie_of_bank = tries_by_bank(self.dataset.accounts, self.can_see)


@st.cache_resource(max_entries=2, show_spinner="Checking every account...")
def analyse(folder, versions):
    """`versions` is unused here, but a changed file makes a new cache key."""
    return Analysis(folder)


def file_versions(folder):
    """When each data file last changed, and its size."""
    names = (config.TRANSACTIONS_FILE, config.ACCOUNTS_FILE, config.BLACKLIST_FILE,
             config.ADDED_TRANSACTIONS_FILE, config.ADDED_ACCOUNTS_FILE)
    versions = []
    for name in names:
        path = Path(folder) / name
        if path.is_file():
            details = path.stat()
            versions.append((details.st_mtime_ns, details.st_size))
        else:
            versions.append(None)
    return tuple(versions)


# --- Signing in -----------------------------------------------------------

def signed_in_user():
    """Return the User, or None. Read fresh, so a removed user is out at once."""
    name = st.session_state.get("user_name")
    return None if name is None else users.load_users().get(name)


def may(action):
    user = signed_in_user()
    return user is not None and user.may(action)


def sign_in_page():
    """Fill the whole screen: a welcome panel on one side, the form on the other."""
    with st.container(key="sign_in_page"):
        welcome, form = st.columns(2, gap=None, vertical_alignment="center")
        welcome.html(f"""
            <div class="khoj-welcome">
              <img src="{logo_address()}" alt="Khoj logo">
              <div class="title">Khoj Payment Monitor</div>
              <div class="subtitle">Finds money loops, mule accounts and linked groups</div>
              <div class="data-note">Synthetic data only</div>
            </div>""")
        with form.container(horizontal_alignment="center"):
            sign_in_form()
            show_links()


def sign_in_form():
    if len(users.load_users()) == 0:
        first_admin_form()
        return
    with st.form("sign_in", width=420):
        st.subheader("Sign in")
        name = st.text_input("User name")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in", type="primary", width="stretch"):
            user = users.sign_in(name, password)
            if user is None:
                st.error("Wrong user name or password.")
            else:
                st.session_state["user_name"] = user.name
                st.rerun()


def first_admin_form():
    """On the internet, only someone who knows the setup code may become the admin."""
    code = setup_code()
    if code is None and not on_this_computer():
        st.error("This dashboard has no admin yet. Its owner must set a setup_code first. "
                 "See docs/DEPLOY.md.")
        return
    with st.form("first_admin", width=420):
        st.subheader("Create the admin account")
        st.write("Nobody has been added yet. The admin can add employees afterwards.")
        typed_code = "" if code is None else st.text_input("Setup code", type="password")
        name = st.text_input("User name")
        password, repeated = new_password_fields()
        if st.form_submit_button("Create admin", type="primary", width="stretch"):
            if code is not None and not compare_digest(typed_code.encode(), code.encode()):
                st.error("Wrong setup code.")
            elif attempt(password, repeated, users.add_first_admin, name, password):
                st.session_state["user_name"] = users.clean_name(name)
                st.rerun()


def setup_code():
    """The secret the owner gave to the host, or None if there is none."""
    try:
        return str(st.secrets.get("setup_code") or "") or None
    except FileNotFoundError:  # there is no secrets file at all
        return None


def on_this_computer():
    return urlparse(st.context.url or "").hostname in ("localhost", "127.0.0.1", "::1")


def new_password_fields():
    password = st.text_input("New password", type="password",
                             help=f"At least {users.MIN_PASSWORD_LENGTH} characters.")
    return password, st.text_input("Repeat new password", type="password")


def attempt(password, repeated, action, *arguments):
    """Do something with a new password. Show the problem if it fails."""
    if password != repeated:
        st.error("The two passwords are different.")
        return False
    try:
        action(*arguments)
    except (ValueError, OSError) as problem:
        st.error(str(problem))
        return False
    return True


# Our own small button. The --st-... colours come from the current theme.
theme_button = st.components.v2.component(
    "khoj_theme_button",
    html='<button type="button"></button>',
    css="""button {
        background: var(--st-secondary-background-color); color: var(--st-text-color);
        border: 1px solid var(--st-border-color); border-radius: 10px; cursor: pointer;
        font: inherit; font-size: 14px; min-height: 40px; padding: 4px 12px; white-space: nowrap;
    }
    button:hover, button:focus-visible { border-color: var(--st-primary-color); }""",
    js=THEME_SCRIPT.read_text(encoding="utf-8"))


def show_user_bar(user):
    with st.container(horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center", key="user_bar"):
        access = "" if user.sees_everything() else f" {user.describe_access()}"
        st.markdown(f"Signed in as **{user.name}** :green-badge[{user.role.upper()}]{access}",
                    width="content")
        with st.container(horizontal=True, vertical_alignment="center", width="content"):
            theme_button(key="theme_button", width="content", height="content")
            if st.button("Sign out", icon=":material/logout:"):
                st.session_state.clear()
                st.rerun()


def choose_page(user):
    """Show the menu and return the chosen page.

    Wide screens show the side menu. Narrow ones show the row of buttons
    instead, because an open side menu would cover the page. style.css decides
    which one is visible. Both change st.session_state["page"].
    """
    allowed = []
    for section, pages in SECTIONS.items():
        pages = [name for name in pages
                 if name not in PAGE_PERMISSIONS or user.may(PAGE_PERMISSIONS[name])]
        if pages:
            allowed.append((section, pages))
    names = [name for _, pages in allowed for name in pages]
    if st.session_state.get("page") not in names:
        st.session_state["page"] = names[0]

    st.logo(str(SIDE_LOGO), size="large")  # top left corner of the side panel
    for section, pages in allowed:
        st.sidebar.caption(section)
        for name in pages:
            is_open = st.session_state["page"] == name
            st.sidebar.button(name, icon=ICONS[name], width="stretch", key=f"menu_{name}",
                              type="primary" if is_open else "tertiary",
                              on_click=open_page, args=(name,))
    return st.pills("Page", names, key="page", required=True, wrap=True,
                    label_visibility="collapsed")


def open_page(name):
    st.session_state["page"] = name


def show_links():
    """One row for each team member. A button opens its site in a new browser tab."""
    with st.container(width="content", gap="small"):
        for name, github, linkedin in TEAM:
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown(name, width=90)
                st.link_button("GitHub", github, icon=":material/code:")
                st.link_button("LinkedIn", linkedin, icon=":material/person:")


def show_disclaimer():
    st.divider()
    show_links()
    st.caption(DISCLAIMER)


# --- Pages ----------------------------------------------------------------

def ranked_accounts_page(analysis, folder):
    st.header("Ranked accounts")
    detection = analysis.detection
    high = sum(1 for risk in analysis.risks if risk.level() == "HIGH")
    limited = isinstance(analysis, LimitedAnalysis)
    size = (("Your accounts", analysis.account_count) if limited
            else ("Payments checked", len(analysis.dataset.transactions)))
    show_cards([size,
                ("Accounts flagged", len(analysis.risks)),
                ("High risk", high),
                ("Loops", len(detection.cycles)),
                ("Funnels", len(detection.funnels)),
                ("Linked groups", len(detection.clusters))])

    rejections = analysis.dataset.rejections
    if rejections.total() > 0 and not limited:
        st.warning(f"{rejections.total():,} rows were rejected: "
                   + "; ".join(rejections.lines()))
    if not analysis.risks:
        st.info("No suspicious accounts were found.")
        return
    show_3d(score_scene(analysis), blacklist_scene(analysis))

    count = st.slider("Accounts to show", 5, 50, 10)
    for position, risk in enumerate(top_k(analysis.risks, count), start=1):
        title = f"{position}. **{risk.account_id}** {score_badge(risk)}"
        with st.expander(title, expanded=position <= 3):
            show_reasons(risk.flags)


def new_payment_page(analysis, folder):
    st.header("New payment")
    st.write("Record payments between accounts. Khoj then checks **every** account again.")
    show_last_check(analysis, folder)
    show_3d(payments_scene(analysis))

    minimum_for = dict(MINIMUM_ACCOUNTS)
    columns = st.columns(2)
    shape = columns[0].selectbox("How does the money move?", list(minimum_for))
    count = columns[1].number_input("How many accounts?", minimum_for[shape],
                                    MAX_PAYMENT_ACCOUNTS, value=minimum_for[shape])

    st.subheader("Account numbers")
    st.caption("In the order the money moves. 123 means ACC000123. "
               "A number that does not exist yet becomes a new account. "
               "Every account needs its bank.")
    suggestions = unflagged_people(analysis, count)
    columns = st.columns(3)
    typed, chosen_banks = [], []
    for i in range(count):
        with columns[i % 3]:
            typed.append(st.text_input(f"Account {i + 1}", value=suggestions[i]))
            chosen_banks.append(choose_bank(f"Bank of account {i + 1}", analysis,
                                            typed[i], suggestions[i]))

    st.subheader("Amount and time")
    first_time = latest_time(analysis)
    columns = st.columns(3)
    amount = columns[0].number_input("Amount (PKR)", 1, 100_000_000, 50_000, step=1_000)
    day = columns[1].date_input("Date of first payment", first_time.date())
    clock = columns[2].time_input("Time of first payment", first_time.time(), step=60)
    columns = st.columns(3)
    gap = columns[0].number_input("Minutes between payments", 1, 10_000, 60)
    pass_on = columns[1].number_input("Passed on at each step (%)", 1, 100, 95)
    share_device = columns[2].checkbox("New accounts share one device")

    try:
        accounts = [clean_account_id(text) for text in typed]
    except ValueError as problem:
        st.warning(str(problem))
        return
    if len(set(accounts)) < len(accounts):
        st.warning("Each account number can be used only once.")
        return
    banks = dict(zip(accounts, chosen_banks))
    try:
        check_access(analysis, accounts)
        for account_id, bank in banks.items():
            check_bank(analysis.dataset, account_id, bank)
    except ValueError as problem:
        st.warning(str(problem))
        return
    planned = plan_payments(accounts, amount, to_seconds(datetime.combine(day, clock)),
                            gap * 60, pass_on / 100, shape)

    st.subheader("Payments to add")
    st.caption("Click a cell to change an amount or a time.")
    rows = st.data_editor(
        [{"From": p.sender, "To": p.receiver, "Amount (PKR)": p.amount,
          "Time": EPOCH + timedelta(seconds=p.timestamp)} for p in planned],
        disabled=("From", "To"), hide_index=True,
        column_config={
            "Amount (PKR)": st.column_config.NumberColumn(format="localized", min_value=1),
            "Time": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm:ss")})

    unknown = [name for name in accounts if name not in analysis.dataset.accounts]
    if unknown:
        st.info("New accounts will be created: "
                + ", ".join(f"{name} at {banks[name]}" for name in unknown))
    if st.button("Add payments and check all accounts", type="primary"):
        save_and_check(analysis, folder, rows, banks, share_device)
    if analysis.dataset.added_count > 0:
        offer_removal(analysis, folder)


def test_accounts_page(analysis, folder):
    st.header("Test accounts")
    samples = sample_accounts()
    st.write(f"{len(samples)} ready-made accounts for checking Khoj: loops, a mule, "
             "a shared device and ordinary people.")
    added = samples[0].account_id in analysis.dataset.accounts
    rows = [sample_row(analysis, sample, added) for sample in samples]
    if added:
        correct = sum(1 for row in rows if row["Result"] == "Correct")
        show_cards([("Test accounts", len(samples)),
                    ("Flagged", sum(1 for row in rows if row["Score"] > 0)),
                    ("Correct results", correct)])
    elif st.button(f"Add these {len(samples)} accounts and check", type="primary"):
        try:
            add_samples(analysis.dataset, folder)
        except (ValueError, DataError, OSError) as problem:
            st.error(str(problem))
            return
        st.rerun()  # the files changed, so every account is checked again
    st.dataframe(rows, hide_index=True, height="content")
    if analysis.dataset.added_count > 0:
        offer_removal(analysis, folder)


def rings_page(analysis, folder):
    st.header("Rings")
    detection = analysis.detection
    kind = st.radio("Pattern", ("Loops", "Linked accounts", "Funnels"), horizontal=True)
    if kind == "Loops":
        cycle = choose("Loop", detection.cycles,
                       lambda c: f"{c.accounts[0]}, {len(c.accounts)} accounts, "
                                 f"{format_money(c.edges[0].amount)}, "
                                 f"{format_duration(c.duration())}")
        if cycle is not None:
            st.write(cycle.describe())
            show_3d(loop_scene(analysis, cycle))
            draw([(e.source, e.target, format_money(e.amount)) for e in cycle.edges],
                 highlight=cycle.accounts)
            show_transfers(cycle.edges)
    elif kind == "Linked accounts":
        cluster = choose("Cluster", detection.clusters,
                         lambda c: f"{c.accounts[0]} and {len(c.accounts) - 1} more")
        if cluster is not None:
            st.write(cluster.describe())
            show_3d(linked_scene(analysis, cluster))
            draw([(account, identifier, "") for identifier, users in cluster.links
                  for account in users], highlight=cluster.accounts)
    else:
        funnel = choose("Funnel", detection.funnels,
                        lambda f: f"{f.account}, {f.sender_count} senders, "
                                  f"{format_money(f.inflow)}")
        if funnel is not None:
            st.write(funnel.describe())
            show_3d(funnel_scene(analysis, funnel))
            transfers = funnel_transfers(analysis.dataset.graph, funnel)
            draw([(e.source, e.target, format_money(e.amount)) for e in transfers],
                 highlight=[funnel.account])
            show_transfers(transfers)


def money_trail_page(analysis, folder):
    st.header("Money trail")
    columns = st.columns(2)
    suggestion = first_account(analysis)
    account = columns[0].text_input("Account ID", value=suggestion).strip()
    with columns[1]:
        bank = choose_bank("Bank", analysis, account, suggestion)
    if bank is None:
        st.info("Choose the bank of this account.")
        return
    if not analysis.trie_of_bank.get(bank).contains(account):
        # One message for every case, so it does not reveal which accounts exist.
        st.warning(f"There is no account {account} at {bank}. Use Account search to find it.")
        return

    hops = st.slider("Maximum hops", 1, 6, 2)
    risk = analysis.risk_of.get(account)
    starts = [None]
    if risk is not None:
        starts += sorted({flag.since for flag in risk.flags if flag.since is not None})
    since = st.selectbox(
        "Follow money from", starts, index=len(starts) - 1,
        format_func=lambda time: ("the beginning of the data" if time is None
                                  else f"{format_timestamp(time)} (a flagged pattern began)"))

    trail = trace_money(analysis.dataset.graph, account, hops, since)
    reached = [step for step in trail.reached if can_see_path(analysis, step)]
    st.write(f"**{len(reached):,} accounts reached.** Each row shows the "
             "earliest arrival. Ordinary payments are included.")
    if len(reached) < len(trail.reached):
        st.caption("The trail continues between accounts outside your limit. "
                   "Ask an admin to follow it further.")
    if trail.returned is not None and can_see_path(analysis, trail.returned):
        st.info("Money came back to the origin: " + route(trail.returned))
    show_3d(trail_scene(analysis, trail))
    if reached:
        st.dataframe([{"Hop": step.hops, "Account": step.account,
                       "Amount (PKR)": step.edge.amount,
                       "Arrived": format_timestamp(step.edge.timestamp),
                       "Path": route(step)} for step in reached],
                     hide_index=True, column_config=MONEY_COLUMN)


def account_search_page(analysis, folder):
    st.header("Account search")
    start = "ACC" if isinstance(analysis, LimitedAnalysis) else "ACC0001"
    columns = st.columns(2)
    bank = columns[0].selectbox("Bank", config.BANKS, index=None, placeholder="Choose a bank")
    prefix = columns[1].text_input("Account ID starts with", value=start).strip()
    if bank is None:
        st.info("Choose a bank to search its accounts.")
        show_3d(search_scene(analysis))
        return
    # One extra result tells us whether the list was cut short.
    matches = analysis.trie_of_bank.get(bank).autocomplete(prefix, SEARCH_LIMIT + 1)
    if not matches:
        st.warning(f"No account at {bank} starts with '{prefix}'.")
        return
    if len(matches) > SEARCH_LIMIT:
        st.caption(f"Showing the first {SEARCH_LIMIT}. Type more to narrow it down.")
    account_id = st.selectbox("Account", matches[:SEARCH_LIMIT])

    account = analysis.dataset.accounts.get(account_id)
    if account is not None:
        st.write(f"Bank: {account.bank}. Type: {account.account_type}. Device: {account.device_id}. "
                 f"Phone: {account.phone_id}.")
    risk = analysis.risk_of.get(account_id)
    if risk is None:
        st.success("No flags on this account.")
    else:
        st.markdown(score_badge(risk))
        show_reasons(risk.flags)
    show_3d(search_scene(analysis, matches))

    graph = analysis.dataset.graph
    for title, edges in (("Money in", graph.incoming(account_id)),
                         ("Money out", graph.outgoing(account_id))):
        st.subheader(f"{title} ({len(edges):,})")
        if edges:
            show_transfers(edges)


def view_3d_page(analysis, folder):
    st.header("3D view")
    scenes = build_scenes(analysis)
    if not scenes:
        st.info("There is nothing to show yet.")
        return
    st.write("A tour of what Khoj does, drawn from the current results. Drag to turn it. "
             "Point at a ball to see its account.")
    play(scenes, TOUR_HEIGHT)


def show_3d(*scenes):
    """Show one or more scenes inside another page. Empty ones are left out."""
    scenes = as_data(scenes)
    if scenes:
        play(scenes, SCENE_HEIGHT)


def play(scenes, height):
    # "<" is written as a code, so no text in the data can end the script early.
    data = dumps(scenes).replace("<", "\\u003c")
    page = SCENE_PAGE.read_text(encoding="utf-8").replace("/*SCENES*/[]", data)
    st.iframe(page, height=height, alt="Animated 3D view of the results")


def logins_page():
    st.header("Manage logins")
    everyone = users.load_users()
    names = sorted(everyone)
    st.dataframe([{"User name": name, "Role": everyone.get(name).role,
                   "May check": everyone.get(name).describe_access()} for name in names],
                 hide_index=True)
    st.caption("Employees can view results and add payments for the accounts you allow. "
               "Only admins can remove payments, use the test accounts, change the data "
               "folder and open this page.")

    employees = [name for name in names if everyone.get(name).role == users.EMPLOYEE]
    me = signed_in_user().name
    add, limit, reset, remove = st.tabs(["Add a login", "Account limit", "Reset password",
                                         "Remove a login"])
    with add:
        add_login()
    with limit:
        if employees:
            change_limit(employees, everyone)
        else:
            st.info("There are no employees yet.")
    with reset:
        if employees:
            reset_employee_password(employees)
        else:
            st.info("There are no employees yet.")
    with remove:
        others = [name for name in names if name != me]
        if others:
            remove_login(others, me)
        else:
            st.info("There is nobody else to remove.")


def add_login():
    with st.form("add_user", clear_on_submit=True):
        name = st.text_input("User name")
        role = st.selectbox("Role", users.ROLES, format_func=str.capitalize)
        password, repeated = new_password_fields()
        first, count = access_fields(1, users.DEFAULT_ACCOUNT_COUNT)
        if st.form_submit_button("Add login", type="primary") and may(users.MANAGE_USERS):
            if role == users.ADMIN:
                first, count = None, None  # an admin always sees everything
            if attempt(password, repeated, users.add_user, name, role, password,
                       first, count):
                st.rerun()


def change_limit(employees, everyone):
    chosen = st.selectbox("Employee", employees)
    user = everyone.get(chosen)
    with st.form(f"access_{chosen}"):
        first, count = access_fields(user.first_account, user.account_count)
        if st.form_submit_button("Save limit", type="primary") and may(users.MANAGE_USERS):
            try:
                users.set_access(chosen, first, count)
                st.rerun()
            except (ValueError, OSError) as problem:
                st.error(str(problem))


def reset_employee_password(employees):
    with st.form("reset_password", clear_on_submit=True):
        chosen = st.selectbox("Employee who forgot their password", employees)
        password, repeated = new_password_fields()
        if st.form_submit_button("Reset password", type="primary"):
            if may(users.MANAGE_USERS) and attempt(password, repeated, users.reset_password,
                                                   chosen, password):
                st.success(f"The password of {chosen} was reset. Ask them to change it "
                           "under My account.")


def remove_login(others, me):
    chosen = st.selectbox("Login to remove", others)
    st.write("They will be signed out at once. Payments they added stay.")
    if st.button("Remove this login") and may(users.MANAGE_USERS):
        users.remove_user(chosen, removed_by=me)
        st.rerun()


def folder_page():
    st.header("Data folder")
    st.write("The folder with the CSV files that Khoj checks. This changes only what you "
             "see until you sign out. Employees always use the standard folder.")
    with st.form("folder", width=560):
        folder = st.text_input("Data folder", value=current_folder())
        if st.form_submit_button("Use this folder", type="primary"):
            try:
                analyse(folder, file_versions(folder))  # only accept it if it works
            except (DataError, OSError) as problem:
                st.error(str(problem))
            else:
                st.session_state["folder"] = folder
                st.success(f"Now using: {folder}")


def current_folder():
    if may(users.CHANGE_FOLDER):
        return st.session_state.get("folder", DEFAULT_FOLDER)
    return DEFAULT_FOLDER


def account_page():
    st.header("My account")
    user = signed_in_user()
    st.write(f"User name: **{user.name}**. Role: **{user.role}**. "
             f"May check: **{user.describe_access()}**.")
    with st.form("change_password", clear_on_submit=True, width=560):
        st.subheader("Change my password")
        old = st.text_input("Current password", type="password")
        password, repeated = new_password_fields()
        if st.form_submit_button("Change password", type="primary"):
            if attempt(password, repeated, users.change_password, user.name, old, password):
                st.success("Password changed.")


def access_fields(first, count):
    """Ask which accounts an employee may check. Return (first, count) or two Nones."""
    choices = ("Only some accounts", "All accounts")
    kind = st.radio("May check", choices, index=1 if count is None else 0, horizontal=True)
    columns = st.columns(2)
    first = columns[0].number_input("First account number", 1, users.MAX_ACCOUNT_NUMBER,
                                    value=first or 1)
    count = columns[1].number_input("How many accounts", 1, users.MAX_ACCOUNT_NUMBER,
                                    value=count or users.DEFAULT_ACCOUNT_COUNT,
                                    help="Not used for All accounts.")
    return (first, count) if kind == choices[0] else (None, None)


# --- Adding payments ------------------------------------------------------

def save_and_check(analysis, folder, rows, banks, share_device):
    """Save the payments, analyse everything again and keep what changed."""
    try:
        payments = [Payment(row["From"], row["To"], row["Amount (PKR)"],
                            to_seconds(row["Time"])) for row in rows]
        for payment in payments:  # checked again, right before saving
            check_access(analysis, (payment.sender, payment.receiver))
        transaction_ids, _ = add_payments(analysis.dataset, folder, payments, banks,
                                          share_device)
    except (AttributeError, TypeError):  # an emptied cell arrives as None
        st.error("Every payment needs an amount and a time.")
        return
    except (ValueError, DataError, OSError) as problem:
        st.error(str(problem))
        return
    checked = analyse(folder, file_versions(folder))
    st.session_state["last_check"] = (
        folder, len(transaction_ids), checked.dataset.graph.vertex_count(),
        new_findings(analysis.risks, checked.risks))
    st.rerun()  # draw the page again with the new data


def show_last_check(analysis, folder):
    """Show what the most recently added payments changed, if anything."""
    if "last_check" not in st.session_state:
        return
    checked_folder, added, checked, findings = st.session_state["last_check"]
    if checked_folder != folder:
        return
    summary = f"Payments added: {added}. All {checked:,} accounts checked. "
    findings = [f for f in findings if analysis.can_see(f.risk.account_id)]
    if not findings:
        where = " in your accounts" if isinstance(analysis, LimitedAnalysis) else ""
        st.success(summary + f"No new fraud pattern was found{where}.")
        return
    st.error(summary + f"Accounts with something new: {len(findings):,}.")
    for position, finding in enumerate(findings):
        title = (f"**{finding.risk.account_id}** {score_badge(finding.risk)} "
                 f"was {finding.old_score}")
        with st.expander(title, expanded=position == 0):
            show_reasons(finding.new_flags)


def choose_bank(label, analysis, typed, suggestion):
    """Ask for an account's bank. Returns None until one is chosen.

    Only our own suggestion comes with its bank filled in. The key contains the
    typed number, so typing another account empties the box again.
    """
    known = analysis.dataset.accounts.get(suggestion) if typed == suggestion else None
    return st.selectbox(label, config.BANKS, placeholder="Choose a bank",
                        index=None if known is None else config.BANKS.index(known.bank),
                        key=f"{label} {typed}")


def check_access(analysis, accounts):
    for account_id in accounts:
        if not analysis.can_see(account_id):
            raise ValueError(f"{account_id} is outside the accounts you may use.")


def sample_row(analysis, sample, added):
    """One table row: what the account does, what we expect and what Khoj found."""
    expected = {sample.expected} if sample.expected else set()
    row = {"Account": sample.account_id, "Bank": sample.bank}
    if added:
        risk = analysis.risk_of.get(sample.account_id)
        found = {flag.signal for flag in risk.flags} if risk is not None else set()
        row["Khoj found"] = signal_names(found)
        row["Score"] = risk.score if risk is not None else 0
        row["Result"] = "Correct" if found == expected else "Different"
    row["Expected"] = signal_names(expected)
    row["What it does"] = sample.role
    return row


def signal_names(signals):
    return ", ".join(sorted(SIGNAL_NAMES[signal] for signal in signals)) or "No flag"


def offer_removal(analysis, folder):
    if not may(users.REMOVE_PAYMENTS):
        return
    with st.popover("Remove added payments"):
        st.write(f"Delete all {analysis.dataset.added_count:,} payments added by hand, "
                 "and the accounts created for them? The original data stays.")
        if st.button("Delete them"):
            remove_added(folder)
            st.session_state.pop("last_check", None)
            st.rerun()


def unflagged_people(analysis, count):
    """Suggest existing personal accounts with no flags, smallest ID first."""
    people = [account_id for account_id, account in analysis.dataset.accounts.items()
              if account.account_type == "personal" and account_id not in analysis.risk_of
              and analysis.can_see(account_id)]
    people.sort()
    return (people + [""] * count)[:count]


def latest_time(analysis):
    """The time of the newest payment, as a sensible starting point."""
    transactions = analysis.dataset.transactions
    if not transactions:
        return EPOCH
    return EPOCH + timedelta(seconds=transactions[-1].timestamp)


def to_seconds(moment):
    return parse_timestamp(moment.isoformat(timespec="seconds"))


# --- Drawing helpers ------------------------------------------------------

def logo_address():
    """The logo as text, so that it can be placed inside our own HTML."""
    return "data:image/svg+xml;base64," + b64encode(LOGO.read_bytes()).decode("ascii")


def show_banner():
    st.html(f"""
        <div class="khoj-banner">
          <div class="brand">
            <img src="{logo_address()}" alt="Khoj logo">
            <div>
              <div class="title">Khoj Payment Monitor</div>
              <div class="subtitle">Finds money loops, mule accounts and linked groups</div>
            </div>
          </div>
          <div class="data-note">Synthetic data only</div>
        </div>""")


def show_cards(cards):
    """cards: (label, number) pairs."""
    body = "".join(f'<div class="khoj-card"><div class="label">{escape(label)}</div>'
                   f'<div class="value">{number:,}</div></div>'
                   for label, number in cards)
    st.html(f'<div class="khoj-cards">{body}</div>')


def score_badge(risk):
    colour = LEVEL_COLOURS[risk.level()]
    return f":{colour}-badge[{risk.level()} RISK {risk.score}/{config.MAX_SCORE}]"


def choose(label, items, describe):
    """Let the user pick one item. Returns None if there are none."""
    if not items:
        st.info("None were found in this data.")
        return None
    number = st.selectbox(f"{label} (1 of {len(items):,})", range(len(items)),
                          format_func=lambda i: f"{i + 1}. {describe(items[i])}")
    return items[number]


def show_reasons(flags):
    for flag in flags:
        began = "" if flag.since is None else f" Began {format_timestamp(flag.since)}."
        st.markdown(f"- {flag.reason}{began}")


def show_transfers(edges):
    if len(edges) > MAX_TRANSFERS_SHOWN:
        st.caption(f"Showing the latest {MAX_TRANSFERS_SHOWN} of {len(edges):,}.")
    st.dataframe([{"Transaction": e.txn_id, "From": e.source, "To": e.target,
                   "Amount (PKR)": e.amount, "Time": format_timestamp(e.timestamp)}
                  for e in edges[-MAX_TRANSFERS_SHOWN:]],
                 hide_index=True, column_config=MONEY_COLUMN)


def draw(links, highlight):
    """Draw (from, to, label) links. Streamlit's browser code does the layout."""
    lines = ["digraph {", "rankdir=LR; bgcolor=transparent;",
             'node [shape=box, style="rounded,filled", fillcolor="#ffffff", '
             'color="#9fb3a9", fontname="sans-serif", fontsize=11];',
             'edge [color="#52635b", fontcolor="#52635b", fontname="sans-serif", '
             'fontsize=12];']
    for name in highlight:
        lines.append(f'{quote(name)} [fillcolor="#cfe6db", color="#0b6b50"];')
    for source, target, label in links:
        lines.append(f"{quote(source)} -> {quote(target)} [label={quote(label)}];")
    lines.append("}")
    st.graphviz_chart("\n".join(lines))


def quote(text):
    """Make any text safe to use as a name in the DOT drawing language."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def route(step):
    return " -> ".join(part.account for part in step.path())


def first_account(analysis):
    """Suggest the riskiest account, so the page opens with something useful."""
    if analysis.risks:
        return top_k(analysis.risks, 1)[0].account_id
    return "".join(analysis.trie.autocomplete("ACC", 1))


# The menu, from top to bottom.
SECTIONS = {
    "Monitoring": ("Ranked accounts", "Rings", "Money trail", "Account search",
                   "3D view"),
    "Payments": ("New payment", "Test accounts"),
    "Admin panel": ("Manage logins", "Data folder"),
    "Settings": ("My account",),
}
# Pages that show analysed data.
DATA_PAGES = {
    "Ranked accounts": ranked_accounts_page,
    "Rings": rings_page,
    "Money trail": money_trail_page,
    "Account search": account_search_page,
    "3D view": view_3d_page,
    "New payment": new_payment_page,
    "Test accounts": test_accounts_page,
}
# Pages that also work when the data cannot be loaded.
OTHER_PAGES = {
    "Manage logins": logins_page,
    "Data folder": folder_page,
    "My account": account_page,
}
# Pages that need a permission. All other pages are open to both roles.
PAGE_PERMISSIONS = {"Test accounts": users.USE_TEST_ACCOUNTS,
                    "Manage logins": users.MANAGE_USERS,
                    "Data folder": users.CHANGE_FOLDER}
ICONS = {
    "Ranked accounts": ":material/leaderboard:",
    "Rings": ":material/hub:",
    "Money trail": ":material/route:",
    "Account search": ":material/search:",
    "3D view": ":material/view_in_ar:",
    "New payment": ":material/add_card:",
    "Test accounts": ":material/science:",
    "Manage logins": ":material/group:",
    "Data folder": ":material/folder:",
    "My account": ":material/person:",
}


def main():
    st.set_page_config(page_title="Khoj", page_icon=str(LOGO),
                       layout="wide", initial_sidebar_state="expanded")
    st.html(HERE / "style.css")
    try:
        user = signed_in_user()
        if user is None:
            sign_in_page()
            return
    except (ValueError, OSError) as problem:  # the users file cannot be read
        st.error(str(problem))
        return
    show_banner()
    show_user_bar(user)
    page = choose_page(user)
    # The key becomes a CSS class. style.css fades in a page when its class appears.
    with st.container(key="page_" + page.lower().replace(" ", "_")):
        show_page(page, user)


def show_page(page, user):
    if page in OTHER_PAGES:
        OTHER_PAGES[page]()
        show_disclaimer()
        return
    folder = current_folder()
    try:
        analysis = analyse(folder, file_versions(folder))
    except (DataError, OSError) as problem:
        st.error(str(problem))
        return
    if not user.sees_everything():
        analysis = LimitedAnalysis(analysis, user)
    DATA_PAGES[page](analysis, folder)
    show_disclaimer()


main()
