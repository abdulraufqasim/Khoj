"""Runs every dashboard page without a browser. Skipped without Streamlit."""

from pathlib import Path

import pytest

from khoj import cli, users
from khoj.report import DISCLAIMER

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parent.parent / "dashboard" / "app.py"
ADD_BUTTON = "Add payments and check all accounts"
PASSWORD = "only-for-tests"
LINKS = ["https://github.com/taha-git-10",
         "https://www.linkedin.com/in/taha-imran-1411b5285",
         "https://github.com/abdulraufqasim",
         "https://www.linkedin.com/in/abdul-rauf-qasim-392671252"]


@pytest.fixture(autouse=True)
def two_users(tmp_path_factory, monkeypatch):
    """One admin and one employee, in a temporary file."""
    monkeypatch.setattr(users, "USERS_FILE", tmp_path_factory.mktemp("users") / "users.csv")
    monkeypatch.setattr(users, "HASH_ROUNDS", 1)
    users.add_first_admin("boss", PASSWORD)
    users.add_user("clerk", users.EMPLOYEE, PASSWORD)


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data")
    cli.main(["generate", "--transactions", "2000", "--out", str(folder)])
    (folder / "ground_truth.csv").unlink()  # the dashboard must not need it
    return str(folder)


def start(user_name=None, folder=None, setup_code=None):
    app = AppTest.from_file(str(APP), default_timeout=30)
    if setup_code is not None:
        app.secrets["setup_code"] = setup_code
    if user_name is not None:
        app.session_state["user_name"] = user_name
    if folder is not None:
        app.session_state["folder"] = folder
    return app.run()


def open_page(data_dir, page):
    app = start("boss", data_dir)
    app.main.button_group[0].set_value(page).run()
    assert not app.exception
    return app


def choose_bank(app, bank, label="Bank"):
    next(box for box in app.main.selectbox if box.label == label).set_value(bank).run()
    assert not app.exception


def link_addresses(app):
    return [link.proto.url for link in app.get("link_button")]


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception


@pytest.mark.parametrize("page", ["Ranked accounts", "New payment", "Test accounts",
                                  "Rings", "Money trail", "Account search",
                                  "3D view", "Manage logins", "Data folder", "My account"])
def test_every_page_opens_and_ends_with_the_disclaimer(data_dir, page):
    app = open_page(data_dir, page)
    assert app.header[0].value == page
    assert app.main.caption[-1].value == DISCLAIMER
    assert link_addresses(app) == LINKS


def test_ranking_matches_the_command_line(data_dir, capsys):
    cli.main(["analyze", "--data", data_dir, "--top", "10"])
    report = capsys.readouterr().out
    titles = [expander.label for expander in open_page(data_dir, "Ranked accounts").expander]
    assert len(titles) == 10
    for title in titles:
        account = title.split("**")[1]
        assert f"{title.split('.')[0]:>3}. {account} " in report


@pytest.mark.parametrize("kind", ["Loops", "Linked accounts", "Funnels"])
def test_each_ring_type(data_dir, kind):
    app = open_page(data_dir, "Rings")
    app.main.radio[0].set_value(kind).run()
    assert not app.exception


def test_adding_a_circle_flags_its_accounts_and_can_be_undone(tmp_path):
    cli.main(["generate", "--transactions", "1000", "--out", str(tmp_path)])
    original = (tmp_path / "transactions.csv").read_bytes()
    app = open_page(str(tmp_path), "New payment")
    app.main.selectbox[0].set_value("Money returns to the first account").run()
    accounts = [field.value for field in app.main.text_input]
    assert len(accounts) == 3
    click(app, ADD_BUTTON)
    assert "All 100 accounts checked" in app.error[0].value
    flagged = [expander.label.split("**")[1] for expander in app.expander]
    assert set(accounts) <= set(flagged)

    click(app, "Delete them")
    assert not app.error
    assert not (tmp_path / "added_transactions.csv").exists()
    assert (tmp_path / "transactions.csv").read_bytes() == original


def test_the_25_test_accounts_give_the_expected_flags(tmp_path):
    cli.main(["generate", "--transactions", "1000", "--out", str(tmp_path)])
    app = open_page(str(tmp_path), "Test accounts")
    click(app, "Add these 25 accounts and check")
    table = app.dataframe[0].value
    assert len(table) == 25
    assert set(table["Result"]) == {"Correct"}
    click(app, "Delete them")
    assert "Result" not in app.dataframe[0].value


def test_an_ordinary_payment_raises_nothing(tmp_path):
    cli.main(["generate", "--transactions", "1000", "--out", str(tmp_path)])
    app = open_page(str(tmp_path), "New payment")
    click(app, ADD_BUTTON)
    assert "No new fraud pattern" in app.success[0].value


def test_bad_account_numbers_give_a_message(data_dir):
    app = open_page(data_dir, "New payment")
    app.main.text_input[0].set_value("03001234567").run()
    assert not app.exception and "not an account number" in app.warning[0].value
    app.main.text_input[0].set_value("7").run()
    app.main.text_input[1].set_value("ACC000007").run()
    assert not app.exception and "only once" in app.warning[0].value


def test_unknown_account_and_prefix_give_a_message(data_dir):
    app = open_page(data_dir, "Money trail")
    app.main.text_input[0].set_value("NOBODY").run()
    assert not app.exception and "Choose the bank" in app.info[0].value
    choose_bank(app, "HBL")
    assert "no account NOBODY at HBL" in app.warning[0].value
    app = open_page(data_dir, "Account search")
    assert "Choose a bank" in app.info[0].value
    choose_bank(app, "HBL")
    app.main.text_input[0].set_value("XYZ").run()
    assert "No account at HBL" in app.warning[0].value


def test_missing_folder_gives_a_message():
    app = open_page("no_such_folder", "Rings")
    assert "File not found" in app.error[0].value


def test_dashboard_never_names_the_ground_truth():
    source = APP.read_text(encoding="utf-8")
    assert "ground_truth" not in source.lower()


# --- Signing in and permissions -------------------------------------------

def field(app, label):
    return next(box for box in app.main.text_input if box.label == label)


def button_labels(app):
    return [button.label for button in app.button]


@pytest.fixture
def small_data(tmp_path, monkeypatch):
    """A data folder in the place an employee's dashboard always uses."""
    cli.main(["generate", "--transactions", "1000", "--out", str(tmp_path / "data")])
    monkeypatch.chdir(tmp_path)
    return tmp_path / "data"


def test_nothing_is_shown_before_signing_in(small_data):
    app = start()
    assert not app.exception
    assert [box.label for box in app.text_input] == ["User name", "Password"]
    assert not app.header and not app.main.button_group
    assert link_addresses(app) == LINKS


def test_wrong_password_then_right_password_then_sign_out(small_data):
    app = start()
    field(app, "User name").set_value("clerk")
    field(app, "Password").set_value("wrong-password")
    click(app, "Sign in")
    assert "Wrong user name or password" in app.error[0].value
    field(app, "Password").set_value(PASSWORD)
    click(app, "Sign in")
    assert app.header[0].value == "Ranked accounts"
    click(app, "Sign out")
    assert not app.header


def test_first_visit_creates_the_admin(small_data):
    users.USERS_FILE.unlink()
    app = start(setup_code="only-for-tests-code")
    field(app, "Setup code").set_value("only-for-tests-code")
    field(app, "User name").set_value("Owner")
    field(app, "New password").set_value(PASSWORD)
    field(app, "Repeat new password").set_value("something-else")
    click(app, "Create admin")
    assert "different" in app.error[0].value and len(users.load_users()) == 0
    field(app, "Repeat new password").set_value(PASSWORD)
    click(app, "Create admin")
    assert users.load_users().get("owner").role == users.ADMIN
    assert "Manage logins" in app.main.button_group[0].options


def test_employee_can_add_payments_but_not_use_admin_features(small_data):
    app = start("clerk")
    pages = app.main.button_group[0].options
    menu = [button.label for button in app.sidebar.button]
    assert menu == pages == ["Ranked accounts", "Rings", "Money trail", "Account search",
                             "3D view", "New payment", "My account"]
    app.main.button_group[0].set_value("New payment").run()
    click(app, ADD_BUTTON)
    assert (small_data / "added_transactions.csv").exists()
    assert "Delete them" not in button_labels(app)

    admin = start("boss")
    admin.main.button_group[0].set_value("New payment").run()
    assert "Delete them" in button_labels(admin)


def test_a_removed_user_is_out_at_the_next_click(small_data):
    app = start("clerk")
    users.remove_user("clerk", removed_by="boss")
    app.run()
    assert not app.exception and not app.header


def test_admin_adds_limits_and_removes_an_employee(small_data):
    app = start("boss")
    app.main.button_group[0].set_value("Manage logins").run()
    field(app, "User name").set_value("sana")
    field(app, "New password").set_value(PASSWORD)
    field(app, "Repeat new password").set_value(PASSWORD)
    click(app, "Add login")
    sana = users.sign_in("sana", PASSWORD)
    assert (sana.role, sana.first_account, sana.account_count) == ("employee", 1, 100)

    next(box for box in app.selectbox if box.label == "Employee").set_value("sana").run()
    [box for box in app.number_input if box.label == "First account number"][-1].set_value(21)
    [box for box in app.number_input if box.label == "How many accounts"][-1].set_value(5)
    click(app, "Save limit")
    sana = users.load_users().get("sana")
    assert (sana.first_account, sana.account_count) == (21, 5)

    next(box for box in app.selectbox if box.label == "Login to remove").set_value("sana")
    click(app, "Remove this login")
    assert "sana" not in users.load_users()


# --- An employee with a limit ---------------------------------------------

def visible_text(app):
    """Everything on the page, including tables, as one string."""
    parts = [str(element.value) for kind in ("markdown", "info", "warning", "error",
                                             "success", "caption")
             for element in app.main.get(kind)]
    parts += [table.value.to_string() for table in app.dataframe]
    parts += [expander.label for expander in app.expander]
    parts += [" ".join(box.options) for box in app.main.selectbox]
    return " ".join(parts)


@pytest.fixture
def limited(small_data):
    """The clerk may check ACC000001 to ACC000040 out of 100 accounts."""
    users.set_access("clerk", 1, 40)
    return small_data


def allowed(account_id):
    return 1 <= int(account_id[3:]) <= 40


def test_limited_ranking_and_search_show_only_own_accounts(limited):
    app = start("clerk")
    shown = [expander.label.split("**")[1] for expander in app.expander]
    everyone = [e.label.split("**")[1] for e in start("boss").expander]
    assert shown and all(map(allowed, shown))
    assert not all(map(allowed, everyone))  # so the limit really hid something

    app.main.button_group[0].set_value("Account search").run()
    assert not app.exception
    choose_bank(app, "HBL")
    options = next(b for b in app.main.selectbox if b.label == "Account").options
    assert options == ["ACC000001", "ACC000009", "ACC000017", "ACC000025", "ACC000033"]
    app.main.text_input[0].set_value("ACC00005").run()
    assert "No account at HBL" in app.warning[0].value


def test_limited_money_trail(limited):
    app = start("clerk")
    app.main.button_group[0].set_value("Money trail").run()
    assert not app.exception
    app.main.slider[0].set_value(6).run()
    for path in app.dataframe[0].value["Path"]:
        stops = path.split(" -> ")
        assert all(allowed(a) or allowed(b) for a, b in zip(stops, stops[1:]))
    app.main.text_input[0].set_value("ACC000050").run()
    choose_bank(app, "UBL")  # the right bank, but outside the limit
    assert "no account ACC000050 at UBL" in app.warning[0].value and not app.dataframe


def test_limited_payments(limited):
    app = start("clerk")
    app.main.button_group[0].set_value("New payment").run()
    app.main.text_input[1].set_value("50").run()
    assert "outside the accounts you may use" in app.warning[0].value
    assert ADD_BUTTON not in button_labels(app)
    app.main.text_input[1].set_value("40").run()
    choose_bank(app, "Faysal Bank", "Bank of account 2")
    click(app, ADD_BUTTON)
    assert "All 100 accounts checked" in visible_text(app)


@pytest.mark.parametrize("kind", ["Loops", "Linked accounts", "Funnels"])
def test_limited_rings_always_include_an_own_account(limited, kind):
    app = start("clerk")
    app.main.button_group[0].set_value("Rings").run()
    app.main.radio[0].set_value(kind).run()
    assert not app.exception
    for picker in app.main.selectbox:
        for position in range(len(picker.options)):
            app.main.selectbox[0].select_index(position).run()
            assert any(f"ACC{number:06d}" in visible_text(app) for number in range(1, 41))


def test_a_limit_with_no_accounts_in_the_data_shows_nothing(small_data):
    users.set_access("clerk", 900_000, 10)
    app = start("clerk")
    for page in app.main.button_group[0].options:
        app.main.button_group[0].set_value(page).run()
        assert not app.exception
        # ACC000123 is only the example in the help text.
        assert "ACC0" not in visible_text(app).replace("ACC000123", "")


def test_a_changed_limit_applies_at_the_next_click(small_data):
    app = start("clerk")
    assert not all(allowed(e.label.split("**")[1]) for e in app.expander)
    users.set_access("clerk", 1, 40)
    app.run()
    assert all(allowed(e.label.split("**")[1]) for e in app.expander)


# --- Menu, password and folder pages --------------------------------------

def test_side_menu_opens_pages(small_data):
    app = start("boss")
    assert app.header[0].value == "Ranked accounts"
    click(app, "Money trail")
    assert app.header[0].value == "Money trail"
    assert app.main.button_group[0].value == "Money trail"


def test_an_employee_cannot_stay_on_an_admin_page(small_data):
    app = start("clerk")
    app.session_state["page"] = "Manage logins"
    app.session_state["folder"] = "somewhere_else"  # must be ignored too
    app.run()
    assert not app.exception and app.header[0].value == "Ranked accounts"


def test_changing_my_password(small_data):
    app = start("clerk")
    click(app, "My account")
    field(app, "Current password").set_value(PASSWORD)
    field(app, "New password").set_value("new-test-password")
    field(app, "Repeat new password").set_value("new-test-password")
    click(app, "Change password")
    assert "Password changed" in app.success[0].value
    assert users.sign_in("clerk", "new-test-password") is not None


def test_admin_resets_an_employee_password(small_data):
    app = start("boss")
    click(app, "Manage logins")
    [b for b in app.main.text_input if b.label == "New password"][-1].set_value("reset-by-boss")
    [b for b in app.main.text_input
     if b.label == "Repeat new password"][-1].set_value("reset-by-boss")
    click(app, "Reset password")
    assert users.sign_in("clerk", "reset-by-boss") is not None


def test_a_wrong_folder_is_not_accepted(small_data):
    app = start("boss")
    click(app, "Data folder")
    field(app, "Data folder").set_value("no_such_folder")
    click(app, "Use this folder")
    assert "File not found" in app.error[0].value
    click(app, "Ranked accounts")
    assert not app.error


def test_logins_can_be_managed_when_the_data_is_missing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = start("boss")
    assert "File not found" in app.error[0].value
    click(app, "Manage logins")
    assert app.header[0].value == "Manage logins" and not app.error


def test_a_limited_employee_can_open_the_3d_view(small_data):
    app = start("clerk")
    click(app, "3D view")
    assert app.header[0].value == "3D view" and not app.error


@pytest.mark.parametrize("page, titles", [
    ("Ranked accounts", ["Risk score", "Blacklist"]), ("New payment", ["Payments"]),
    ("Money trail", ["Money trail"]),
    ("Account search", ["Account search"])])
def test_each_page_plays_its_own_scene(data_dir, page, titles):
    frames = open_page(data_dir, page).get("iframe")
    assert len(frames) == 1
    for title in titles:
        assert f'"title": "{title}"' in frames[0].proto.srcdoc
    assert frames[0].proto.srcdoc.count('"foundWith"') == len(titles)


def test_rings_play_the_kind_that_is_chosen(tmp_path):
    # The shared test data is too small to contain a loop.
    cli.main(["generate", "--transactions", "5000", "--out", str(tmp_path)])
    app = open_page(str(tmp_path), "Rings")
    for kind, title in (("Loops", "Loop"), ("Linked accounts", "Linked accounts"),
                        ("Funnels", "Mule account")):
        app.main.radio[0].set_value(kind).run()
        assert not app.exception
        assert f'"title": "{title}"' in app.get("iframe")[0].proto.srcdoc


def test_a_stranger_cannot_become_the_first_admin():
    users.USERS_FILE.unlink()
    app = start(setup_code="only-for-tests-code")
    field(app, "Setup code").set_value("a-wrong-guess")
    field(app, "User name").set_value("Stranger")
    field(app, "New password").set_value(PASSWORD)
    field(app, "Repeat new password").set_value(PASSWORD)
    click(app, "Create admin")
    assert "Wrong setup code" in app.error[0].value
    assert len(users.load_users()) == 0


def test_without_a_setup_code_a_public_dashboard_offers_no_form():
    users.USERS_FILE.unlink()
    app = start()  # the test browser has no address, so it does not count as local
    assert "setup_code" in app.error[0].value
    assert not app.text_input


def test_a_typed_account_needs_its_bank_chosen_again(data_dir):
    app = open_page(data_dir, "New payment")
    assert ADD_BUTTON in [button.label for button in app.button]  # suggestions are complete
    app.main.text_input[1].set_value("900001").run()
    assert "Choose a bank for ACC900001" in app.warning[0].value
    choose_bank(app, "Meezan Bank", "Bank of account 2")
    assert "ACC900001 at Meezan Bank" in app.info[0].value
    app.main.text_input[1].set_value("9").run()
    choose_bank(app, "UBL", "Bank of account 2")
    assert "ACC000009 is at HBL, not at UBL" in app.warning[0].value
    assert ADD_BUTTON not in [button.label for button in app.button]
