import pytest

from khoj import cli, config
from khoj.generator import generate_dataset, write_dataset
from khoj.loader import load_dataset
from khoj.models import bank_in_turn, parse_timestamp
from khoj import payments as engine
from khoj.payments import (CHAIN, CIRCLE, COLLECT, Payment, clean_account_id,
                           plan_payments, remove_added)

TIME = parse_timestamp("2026-01-10T10:00:00")


def bank_of(account_id):
    return bank_in_turn(int(account_id[3:]))


def add_payments(dataset, folder, payments, share_device=False):
    """Most tests are not about banks, so give every account its right one."""
    banks = {name: bank_of(name) for p in payments for name in (p.sender, p.receiver)}
    return engine.add_payments(dataset, folder, payments, banks, share_device)


@pytest.fixture
def folder(tmp_path):
    write_dataset(generate_dataset(1000, seed=42), tmp_path)
    return tmp_path


def summary(payments):
    return [(p.sender, p.receiver, p.amount, p.timestamp) for p in payments]


@pytest.mark.parametrize("text", ["123", "ACC000123", " acc123 ", "000123"])
def test_account_number_is_tidied(text):
    assert clean_account_id(text) == "ACC000123"


@pytest.mark.parametrize("text", ["", "ACC", "12a", "-5", "1234567", "03001234567"])
def test_other_formats_are_refused(text):
    with pytest.raises(ValueError, match="not an account number"):
        clean_account_id(text)


def test_planned_shapes():
    assert summary(plan_payments(["A", "B", "C"], 1000, 0, 60, 0.9, CHAIN)) == [
        ("A", "B", 1000, 0), ("B", "C", 900, 60)]
    assert summary(plan_payments(["A", "B", "C"], 1000, 0, 60, 0.9, CIRCLE)) == [
        ("A", "B", 1000, 0), ("B", "C", 900, 60), ("C", "A", 810, 120)]
    assert summary(plan_payments(["A", "B", "M", "Z"], 1000, 0, 60, 0.9, COLLECT)) == [
        ("A", "M", 1000, 0), ("B", "M", 1000, 60), ("M", "Z", 1800, 120)]


def test_added_payments_are_loaded_and_numbered_on(folder):
    original = (folder / "transactions.csv").read_bytes()
    first, _ = add_payments(load_dataset(folder), folder,
                            [Payment("ACC000001", "ACC000002", 500, TIME)])
    second, _ = add_payments(load_dataset(folder), folder,
                             [Payment("ACC000002", "ACC000003", 500, TIME)])
    assert (first, second) == (["ADD0000001"], ["ADD0000002"])
    dataset = load_dataset(folder)
    assert dataset.added_count == 2
    assert dataset.graph.edge_count() == 1002
    assert dataset.rejections.total() == 0
    assert (folder / "transactions.csv").read_bytes() == original
    assert load_dataset(folder, include_added=False).graph.edge_count() == 1000


@pytest.mark.parametrize("share, devices", [(False, 2), (True, 1)])
def test_unknown_accounts_are_created(folder, share, devices):
    _, new = add_payments(load_dataset(folder), folder,
                          [Payment("ACC500001", "ACC500002", 500, TIME)], share)
    assert new == ["ACC500001", "ACC500002"]
    accounts = load_dataset(folder).accounts
    assert len({accounts.get(name).device_id for name in new}) == devices
    assert len({accounts.get(name).phone_id for name in new}) == 2


def test_one_bad_payment_means_nothing_is_saved(folder):
    good = Payment("ACC000001", "ACC000002", 500, TIME)
    for bad in (Payment("ACC000001", "ACC000001", 500, TIME),
                Payment("ACC000001", "ACC000003", 0, TIME), good):
        with pytest.raises(ValueError, match="Payment 2"):
            add_payments(load_dataset(folder), folder, [good, bad])
    assert not (folder / "added_transactions.csv").exists()


def test_same_payment_cannot_be_added_twice(folder):
    payment = Payment("ACC000001", "ACC000002", 500, TIME)
    add_payments(load_dataset(folder), folder, [payment])
    with pytest.raises(ValueError, match="already added"):
        add_payments(load_dataset(folder), folder, [payment])


def test_remove_added_leaves_generated_data(folder):
    add_payments(load_dataset(folder), folder, [Payment("ACC500001", "ACC000002", 5, TIME)])
    remove_added(folder)
    remove_added(folder)  # nothing left to remove is fine
    dataset = load_dataset(folder)
    assert (dataset.added_count, len(dataset.accounts)) == (0, 100)


def add_by_command(folder, capsys, sender, receiver, amount, time):
    code = cli.main(["add", "--data", str(folder), "--from", sender, "--to", receiver,
                     "--from-bank", bank_of(clean_account_id(sender)),
                     "--to-bank", bank_of(clean_account_id(receiver)),
                     "--amount", str(amount), "--time", time])
    return code, capsys.readouterr()


def test_loop_is_reported_only_when_the_last_payment_closes_it(folder, capsys):
    steps = [("500001", "500002", 9000, "2026-01-10T10:00:00"),
             ("500002", "500003", 8900, "2026-01-10T11:00:00"),
             ("500003", "500001", 8800, "2026-01-10T12:00:00")]
    for step in steps[:2]:
        assert "No new fraud pattern" in add_by_command(folder, capsys, *step)[1].out
    code, output = add_by_command(folder, capsys, *steps[2])
    assert code == 0
    assert "Checked all 103 accounts" in output.out
    assert "3 accounts have something new" in output.out
    assert "ACC500001   score 0 -> 40" in output.out


def test_command_errors(folder, capsys):
    code, output = add_by_command(folder, capsys, "1", "2", 5, "today")
    assert code == 1 and "--time must look like" in output.err
    code, output = add_by_command(folder, capsys, "1", "2", "nan", "2026-01-10T10:00:00")
    assert code == 1 and "not a number" in output.err


def test_evaluation_ignores_added_payments(folder, capsys):
    cli.main(["evaluate", "--data", str(folder)])
    before = capsys.readouterr().out
    add_payments(load_dataset(folder), folder,
                 plan_payments(["ACC500001", "ACC500002", "ACC500003"], 9000, TIME, 60,
                               0.95, CIRCLE))
    cli.main(["evaluate", "--data", str(folder)])
    assert capsys.readouterr().out == before


def test_every_account_needs_its_right_bank(folder):
    dataset = load_dataset(folder)
    payment = Payment("ACC000001", "ACC500001", 500, TIME)
    for banks, message in (({}, "Choose a bank for ACC000001"),
                           ({"ACC000001": "HBL"}, "Choose a bank for ACC500001"),
                           ({"ACC000001": "HBL", "ACC500001": "Moon Bank"}, "Choose a bank"),
                           ({"ACC000001": "UBL", "ACC500001": "HBL"}, "is at HBL, not at UBL")):
        with pytest.raises(ValueError, match=message):
            engine.add_payments(dataset, folder, [payment], banks)
    assert not (folder / "added_transactions.csv").exists()
    engine.add_payments(dataset, folder, [payment],
                        {"ACC000001": "HBL", "ACC500001": "Meezan Bank"})
    assert load_dataset(folder).accounts.get("ACC500001").bank == "Meezan Bank"


def test_every_bank_gets_accounts(folder):
    banks = {account.bank for _, account in load_dataset(folder).accounts.items()}
    assert banks == set(config.BANKS)
