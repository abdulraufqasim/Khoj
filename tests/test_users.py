import pytest

from khoj import users

PASSWORD = "only-for-tests"


@pytest.fixture(autouse=True)
def quick_hashes(monkeypatch):
    monkeypatch.setattr(users, "HASH_ROUNDS", 1)


def test_user_names_roles_and_password_hashes():
    admin = users.create_user("Boss", users.ADMIN, PASSWORD)
    employee = users.create_user("Clerk", users.EMPLOYEE, PASSWORD, 101, 50)
    assert admin.name == "boss"
    assert admin.sees_everything()
    assert employee.name == "clerk"
    assert employee.password_hash != admin.password_hash
    assert PASSWORD not in employee.password_hash
    assert users.password_matches(PASSWORD, employee.salt, employee.rounds,
                                  employee.password_hash)
    assert not users.password_matches("wrong-password", employee.salt,
                                     employee.rounds, employee.password_hash)


@pytest.mark.parametrize("name", ["", "ab", "a" * 21, "two words", "a,b,c", "=1+1"])
def test_bad_user_names_are_refused(name):
    with pytest.raises(ValueError, match="3 to 20"):
        users.create_user(name, users.EMPLOYEE, PASSWORD)


def test_bad_roles_and_passwords_are_refused():
    with pytest.raises(ValueError, match="Unknown role"):
        users.create_user("clerk", "owner", PASSWORD)
    with pytest.raises(ValueError, match="at least 8"):
        users.create_user("clerk", users.EMPLOYEE, "short")
    with pytest.raises(ValueError, match="at least 8"):
        users.hash_password(None)


def test_permissions_and_account_limits():
    admin = users.create_user("boss", users.ADMIN, PASSWORD)
    employee = users.create_user("clerk", users.EMPLOYEE, PASSWORD, 101, 50)
    for action in users.ADMIN_ONLY:
        assert admin.may(action)
        assert not employee.may(action)
    assert employee.may("add payments")
    assert [employee.can_see(account) for account in
            ("ACC000100", "ACC000101", "ACC000150", "ACC000151")] == [
                False, True, True, False
            ]
    assert not employee.can_see("not-an-account")
    assert employee.describe_access() == "50 accounts: ACC000101 to ACC000150"

    users.set_user_access(employee, None, None)
    assert employee.can_see("ACC999999")
    assert admin.describe_access() == "All accounts"


@pytest.mark.parametrize("first,count", [(0, 5), (5, 0), (None, 5), (5, None),
                                          (999_999, 2)])
def test_bad_account_limits_are_refused(first, count):
    employee = users.create_user("clerk", users.EMPLOYEE, PASSWORD)
    with pytest.raises(ValueError):
        users.set_user_access(employee, first, count)


def test_admin_cannot_be_limited():
    admin = users.create_user("boss", users.ADMIN, PASSWORD)
    with pytest.raises(ValueError, match="admin"):
        users.set_user_access(admin, 1, 5)
