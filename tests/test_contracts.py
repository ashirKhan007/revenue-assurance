import pytest

from revenue_assurance.config import ConfigError, Database
from revenue_assurance.contracts import CONTRACTS, ContractError, check_file

PAYMENTS = next(c for c in CONTRACTS if c.table == "order_payments")


def test_good_files_pass_even_with_a_byte_order_mark(files):
    for contract in CONTRACTS:
        assert check_file(contract, files.folder).name == contract.file_name


def test_missing_column_is_named(files):
    files.write("order_payments", [], columns=PAYMENTS.columns[:-1])
    with pytest.raises(ContractError, match=r"missing \['payment_value'\]"):
        check_file(PAYMENTS, files.folder)


def test_swapped_columns_are_refused(files):
    files.write("order_payments", [], columns=PAYMENTS.columns[::-1])
    with pytest.raises(ContractError, match="order changed"):
        check_file(PAYMENTS, files.folder)


def test_missing_and_empty_files_are_refused(files):
    files.path("order_payments").write_text("")
    with pytest.raises(ContractError, match="columns do not match"):
        check_file(PAYMENTS, files.folder)
    files.path("order_payments").unlink()
    with pytest.raises(ContractError, match="file not found"):
        check_file(PAYMENTS, files.folder)


def test_password_is_required(monkeypatch):
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    with pytest.raises(ConfigError):
        Database.from_env()
