import pytest

from khoj.generator import generate_dataset, write_dataset
from khoj.loader import DataError, load_dataset
from khoj.models import format_timestamp, parse_timestamp

GOOD_ROW = "T1,A,B,100,2026-01-01T10:00:00,RAAST"


def write_files(folder, transaction_rows, account_rows=None, blacklist_rows=()):
    if account_rows is None:
        account_rows = ["A,personal,D1,S1,HBL", "B,merchant,D2,S2,UBL"]
    files = {
        "transactions.csv":
            ["txn_id,sender_id,receiver_id,amount,timestamp,channel", *transaction_rows],
        "accounts.csv": ["account_id,account_type,device_id,phone_id,bank", *account_rows],
        "blacklist.csv": ["entry_type,value", *blacklist_rows],
    }
    for name, lines in files.items():
        (folder / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_good_row_loads_into_every_structure(tmp_path):
    write_files(tmp_path, [GOOD_ROW], blacklist_rows=["device,D9"])
    dataset = load_dataset(tmp_path)
    assert len(dataset.transactions) == 1
    assert dataset.accounts.get("B").account_type == "merchant"
    assert dataset.graph.outgoing("A")[0].target == "B"
    assert dataset.blacklist == [("device", "D9")]
    assert dataset.rejections.total() == 0


@pytest.mark.parametrize("bad_row, reason", [
    ("T2,A,,100,2026-01-01T10:00:00,RAAST", "missing field"),
    ("T2,A,B,100", "missing field"),
    ("T2,A,B,100,2026-01-01T10:00:00,RAAST,extra", "too many fields"),
    ("T2,A,B,0,2026-01-01T10:00:00,RAAST", "non-positive amount"),
    ("T2,A,B,-5,2026-01-01T10:00:00,RAAST", "non-positive amount"),
    ("T2,A,B,lots,2026-01-01T10:00:00,RAAST", "amount is not a number"),
    ("T2,A,B,nan,2026-01-01T10:00:00,RAAST", "amount is not a number"),
    ("T2,A,B,inf,2026-01-01T10:00:00,RAAST", "amount is not a number"),
    ("T2,A,B,100,yesterday,RAAST", "invalid timestamp"),
    ("T2,A,B,100,2026-02-30T10:00:00,RAAST", "invalid timestamp"),
    ("T2,A,B,100,2026-01-01,RAAST", "invalid timestamp"),
    ("T2,A,B,100,2026-01-01T10:00:00+05:00,RAAST", "invalid timestamp"),
    ("T2,A,A,100,2026-01-01T10:00:00,RAAST", "self-transfer"),
    ("T1,A,B,100,2026-01-01T10:00:00,RAAST", "duplicate transaction ID"),
    ("T2,A,B,100,2026-01-01T10:00:00,CASH", "unknown channel"),
])
def test_bad_row_is_counted_and_loading_carries_on(tmp_path, bad_row, reason):
    last_row = "T3,B,A,50,2026-01-02T10:00:00,JAZZCASH"
    write_files(tmp_path, [GOOD_ROW, bad_row, last_row])
    dataset = load_dataset(tmp_path)
    assert [t.txn_id for t in dataset.transactions] == ["T1", "T3"]
    assert dataset.rejections.count("transactions.csv", reason) == 1
    assert dataset.rejections.total() == 1


def test_bad_account_and_blacklist_rows(tmp_path):
    write_files(tmp_path, [],
                account_rows=["A,personal,D1,S1,HBL", "A,personal,D2,S2,HBL",
                              "C,personal,,S3,HBL", "E,robot,D4,S4,HBL",
                              "F,personal,D5,S5,No Such Bank"],
                blacklist_rows=["email,x", "phone,S1"])
    dataset = load_dataset(tmp_path)
    assert list(dataset.accounts) == ["A"]
    assert dataset.accounts.get("A").device_id == "D1"
    assert dataset.blacklist == [("phone", "S1")]
    assert dataset.rejections.count("accounts.csv", "unknown bank") == 1
    assert dataset.rejections.total() == 5


def test_rows_are_sorted_by_time(tmp_path):
    write_files(tmp_path, ["T1,A,B,1,2026-01-03T00:00:00,RAAST",
                           "T2,A,B,1,2026-01-01T00:00:00,RAAST",
                           "T3,A,B,1,2026-01-02T00:00:00,RAAST"])
    dataset = load_dataset(tmp_path)
    assert [e.txn_id for e in dataset.graph.outgoing("A")] == ["T2", "T3", "T1"]


def test_missing_file_and_wrong_header(tmp_path):
    with pytest.raises(DataError, match="File not found"):
        load_dataset(tmp_path)
    write_files(tmp_path, [GOOD_ROW])
    (tmp_path / "accounts.csv").write_text("name,age\n", encoding="utf-8")
    with pytest.raises(DataError, match="Wrong header"):
        load_dataset(tmp_path)


def test_file_saved_by_excel_with_hidden_mark(tmp_path):
    write_files(tmp_path, [GOOD_ROW])
    path = tmp_path / "transactions.csv"
    path.write_text(path.read_text(encoding="utf-8"), encoding="utf-8-sig")
    assert len(load_dataset(tmp_path).transactions) == 1


def test_generated_data_loads_with_nothing_rejected(tmp_path):
    data = generate_dataset(1000, seed=3)
    write_dataset(data, tmp_path)
    (tmp_path / "ground_truth.csv").unlink()  # the loader must not need it
    dataset = load_dataset(tmp_path)
    assert dataset.rejections.total() == 0
    assert dataset.graph.edge_count() == 1000
    assert dataset.graph.vertex_count() == 100
    assert dataset.transactions == data.transactions


def test_timestamp_round_trip():
    text = "2026-01-05T14:30:07"
    assert format_timestamp(parse_timestamp(text)) == text
