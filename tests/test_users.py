import pytest

from khoj import users

PASSWORD = "only-for-tests"


@pytest.fixture(autouse=True)
def users_file(tmp_path, monkeypatch):
    monkeypatch.setattr(users, "USERS_FILE", tmp_path / "users.csv")
    monkeypatch.setattr(users, "HASH_ROUNDS", 1)
    return tmp_path / "users.csv"


def test_sign_in_needs_the_right_name_and_password():
    users.add_first_admin("Boss", PASSWORD)
    assert users.sign_in(" BOSS ", PASSWORD).role == users.ADMIN
    assert users.sign_in("boss", PASSWORD + "x") is None
    assert users.sign_in("nobody", PASSWORD) is None


def test_the_file_never_holds_a_password_and_equal_ones_look_different(users_file):
    users.add_first_admin("boss", PASSWORD)
    users.add_user("clerk", users.EMPLOYEE, PASSWORD)
    assert PASSWORD not in users_file.read_text(encoding="utf-8")
    saved = users.load_users()
    assert saved.get("boss").password_hash != saved.get("clerk").password_hash


@pytest.mark.parametrize("name", ["", "ab", "a" * 21, "two words", "a,b,c", "=1+1"])
def test_bad_user_names_are_refused(name):
    with pytest.raises(ValueError, match="3 to 20"):
        users.add_user(name, users.EMPLOYEE, PASSWORD)


def test_other_mistakes_are_refused():
    users.add_first_admin("boss", PASSWORD)
    with pytest.raises(ValueError, match="already exists"):
        users.add_first_admin("second", PASSWORD)
    with pytest.raises(ValueError, match="taken"):
        users.add_user("BOSS", users.EMPLOYEE, PASSWORD)
    with pytest.raises(ValueError, match="at least 8"):
        users.add_user("clerk", users.EMPLOYEE, "short")
    with pytest.raises(ValueError, match="Unknown role"):
        users.add_user("clerk", "owner", PASSWORD)
    with pytest.raises(ValueError, match="yourself"):
        users.remove_user("boss", removed_by="boss")
    assert list(users.load_users()) == ["boss"]


def test_changing_a_password_needs_the_old_one():
    users.add_first_admin("boss", PASSWORD)
    with pytest.raises(ValueError, match="current password"):
        users.change_password("boss", "wrong-password", "new-test-password")
    users.change_password("boss", PASSWORD, "new-test-password")
    assert users.sign_in("boss", PASSWORD) is None
    assert users.sign_in("boss", "new-test-password").role == users.ADMIN


def test_permissions():
    users.add_first_admin("boss", PASSWORD)
    users.add_user("clerk", users.EMPLOYEE, PASSWORD)
    everyone = users.load_users()
    for action in users.ADMIN_ONLY:
        assert everyone.get("boss").may(action)
        assert not everyone.get("clerk").may(action)
    assert everyone.get("clerk").may("add payments")


def test_a_damaged_file_gives_a_message(users_file):
    users_file.write_text("name,role,salt,rounds,password_hash\nboss,king,00,1,ab\n",
                          encoding="utf-8")
    with pytest.raises(ValueError, match="damaged"):
        users.load_users()


def test_account_limit_is_saved_and_survives_a_password_change():
    users.add_first_admin("boss", PASSWORD)
    users.add_user("clerk", users.EMPLOYEE, PASSWORD, 101, 50)
    users.change_password("clerk", PASSWORD, "new-test-password")
    clerk = users.load_users().get("clerk")
    assert [clerk.can_see(name) for name in
            ("ACC000100", "ACC000101", "ACC000150", "ACC000151")] == [False, True, True, False]
    assert not clerk.can_see("something-else")
    assert clerk.describe_access() == "50 accounts: ACC000101 to ACC000150"
    users.set_access("clerk", None, None)
    assert users.load_users().get("clerk").can_see("ACC999999")


@pytest.mark.parametrize("first, count", [(0, 5), (5, 0), (None, 5), (5, None),
                                          (999_999, 2)])
def test_bad_limits_are_refused(first, count):
    users.add_first_admin("boss", PASSWORD)
    with pytest.raises(ValueError):
        users.add_user("clerk", users.EMPLOYEE, PASSWORD, first, count)
    with pytest.raises(ValueError, match="admin"):
        users.set_access("boss", 1, 5)
    assert list(users.load_users()) == ["boss"]


def test_a_file_from_before_limits_still_works(users_file):
    users.add_first_admin("boss", PASSWORD)
    lines = users_file.read_text(encoding="utf-8").splitlines()
    users_file.write_text("".join(",".join(line.split(",")[:5]) + "\n" for line in lines),
                          encoding="utf-8")
    assert users.sign_in("boss", PASSWORD).role == users.ADMIN


def test_a_broken_limit_is_never_read_as_all_accounts(users_file):
    users_file.write_text("header\nclerk,employee,00,1,ab,5,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="damaged"):
        users.load_users()


def test_an_admin_can_reset_only_employee_passwords():
    users.add_first_admin("boss", PASSWORD)
    users.add_user("clerk", users.EMPLOYEE, PASSWORD, 1, 50)
    users.reset_password("clerk", "new-test-password")
    assert users.sign_in("clerk", "new-test-password").account_count == 50
    for name in ("boss", "nobody"):
        with pytest.raises(ValueError, match="no employee"):
            users.reset_password(name, "new-test-password")
