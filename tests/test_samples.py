import pytest

from khoj.detectors import run_detectors
from khoj.generator import generate_dataset, write_dataset
from khoj.loader import load_dataset
from khoj.samples import add_samples, sample_accounts


@pytest.fixture
def folder(tmp_path):
    write_dataset(generate_dataset(1000, seed=42), tmp_path)
    return tmp_path


def test_there_are_25_different_accounts():
    assert len({sample.account_id for sample in sample_accounts()}) == 25


def test_every_sample_gets_exactly_the_expected_flag(folder):
    before = len(run_detectors(load_dataset(folder)).flags)
    add_samples(load_dataset(folder), folder)
    dataset = load_dataset(folder)
    assert len(dataset.accounts) == 125
    flags = run_detectors(dataset).flags
    for sample in sample_accounts():
        found = [flag.signal for flag in flags if flag.account_id == sample.account_id]
        assert found == ([sample.expected] if sample.expected else [])
    assert len(flags) == before + 12  # nobody else is affected


def test_samples_cannot_be_added_twice(folder):
    add_samples(load_dataset(folder), folder)
    saved = (folder / "added_transactions.csv").read_bytes()
    with pytest.raises(ValueError, match="already exists"):
        add_samples(load_dataset(folder), folder)
    assert (folder / "added_transactions.csv").read_bytes() == saved
