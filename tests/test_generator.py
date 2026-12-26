import re

import pytest

from khoj import cli, config
from khoj.generator import generate_dataset, write_dataset

FILES = (config.TRANSACTIONS_FILE, config.ACCOUNTS_FILE,
         config.BLACKLIST_FILE, config.GROUND_TRUTH_FILE)


@pytest.fixture(scope="module")
def data():
    return generate_dataset(10_000, seed=42)


def members_by_pattern(data, pattern_type):
    groups = {}
    for pattern_id, kind, account_id, role in data.ground_truth:
        if kind == pattern_type:
            groups.setdefault(pattern_id, []).append((account_id, role))
    return groups


def test_same_seed_gives_identical_files(tmp_path):
    write_dataset(generate_dataset(1000, seed=7), tmp_path / "a")
    write_dataset(generate_dataset(1000, seed=7), tmp_path / "b")
    write_dataset(generate_dataset(1000, seed=8), tmp_path / "c")
    for name in FILES:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    assert ((tmp_path / "a" / FILES[0]).read_bytes()
            != (tmp_path / "c" / FILES[0]).read_bytes())


@pytest.mark.parametrize("seed", range(20))
def test_smallest_size_works_for_many_seeds(seed):
    small = generate_dataset(1000, seed)
    assert len(small.transactions) == 1000
    assert len(small.accounts) == 100


def test_size_and_basic_validity(data):
    assert len(data.transactions) == 10_000
    assert len(data.accounts) == 1000
    known = {a.account_id for a in data.accounts}
    times = [t.timestamp for t in data.transactions]
    assert times == sorted(times)
    assert len({t.txn_id for t in data.transactions}) == 10_000
    for t in data.transactions:
        assert t.sender_id != t.receiver_id
        assert t.amount > 0
        assert t.sender_id in known and t.receiver_id in known


def test_identifiers_are_obviously_fake(data):
    for account in data.accounts:
        assert re.fullmatch(r"ACC\d{6}", account.account_id)
        assert re.fullmatch(r"DEV\d{5}", account.device_id)
        assert re.fullmatch(r"SIM\d{5}", account.phone_id)


def test_account_type_does_not_reveal_fraud(data):
    guilty = {row[2] for row in data.ground_truth}
    types = {a.account_type for a in data.accounts if a.account_id in guilty}
    innocent_people = [a for a in data.accounts
                       if a.account_type == "personal" and a.account_id not in guilty]
    assert types == {"personal"}
    assert len(innocent_people) > len(guilty)


def test_loops_really_return_to_the_origin(data):
    transfers = {}
    for t in data.transactions:
        transfers.setdefault((t.sender_id, t.receiver_id), []).append(t)
    loops = members_by_pattern(data, "circular_loop")
    assert loops
    for rows in loops.values():
        members = [account for account, _ in rows]
        assert 3 <= len(members) <= 6
        for i, sender in enumerate(members):
            assert (sender, members[(i + 1) % len(members)]) in transfers


def test_rings_are_connected_and_some_only_transitively(data):
    account_by_id = {a.account_id: a for a in data.accounts}
    transitive = 0
    rings = members_by_pattern(data, "shared_identity")
    for rows in rings.values():
        members = [account_by_id[account] for account, _ in rows]
        assert 3 <= len(members) <= 8
        for left, right in zip(members, members[1:]):
            assert (left.device_id == right.device_id
                    or left.phone_id == right.phone_id)
        first, last = members[0], members[-1]
        if first.device_id != last.device_id and first.phone_id != last.phone_id:
            transitive += 1
    assert 0 < transitive < len(rings)


def test_funnels_have_one_mule_and_many_senders(data):
    funnels = members_by_pattern(data, "rapid_funnel")
    assert funnels
    for rows in funnels.values():
        roles = [role for _, role in rows]
        assert roles.count("mule") == 1
        assert roles.count("sender") >= 5
        assert roles.count("cash_out") >= 1


def test_lookalike_families_exist_and_are_not_labelled(data):
    ring_members = {row[2] for row in data.ground_truth if row[1] == "shared_identity"}
    by_device = {}
    for account in data.accounts:
        by_device.setdefault(account.device_id, []).append(account.account_id)
    families = [ids for ids in by_device.values()
                if len(ids) >= 3 and not ring_members & set(ids)]
    assert families


def test_blacklist_does_not_simply_list_the_answers(data):
    guilty = {row[2] for row in data.ground_truth}
    accounts = [value for kind, value in data.blacklist if kind == "account"]
    assert any(value not in guilty for value in accounts)


def test_cli_rejects_bad_size_with_a_message(tmp_path, capsys):
    code = cli.main(["generate", "--transactions", "5", "--out", str(tmp_path)])
    assert code == 1
    assert "between 1000 and 100000" in capsys.readouterr().err
