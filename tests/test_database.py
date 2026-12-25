"""Automated tests for SQLite database CRUD, duplicate protection, and persistence."""

from __future__ import annotations

from pathlib import Path

import pytest

from database import (
    add_savings_goal,
    add_transaction,
    authenticate_user,
    bulk_insert_transactions,
    copy_budgets_to_month,
    count_users,
    create_user,
    delete_all_transactions,
    delete_budget,
    delete_savings_goal,
    delete_transaction,
    export_db_bytes,
    get_available_months,
    get_budgets_df,
    get_db_stats,
    get_existing_fingerprints,
    get_savings_contributions_df,
    get_savings_goals_df,
    get_transaction_by_id,
    get_transactions_df,
    init_db,
    record_savings_contribution,
    reset_all_data,
    update_savings_goal,
    update_transaction,
    upsert_budget,
)
from finance_engine import parse_csv_bytes, validate_csv_dataframe
from utils import SAMPLE_CSV_PATH


@pytest.fixture()
def temp_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_finwise.db"
    init_db(db_file)
    return db_file


def test_database_starts_empty_and_persists_crud(temp_db: Path):
    stats = get_db_stats(temp_db)
    assert stats == {
        "transactions": 0,
        "budgets": 0,
        "savings_goals": 0,
        "savings_contributions": 0,
    }

    # Create
    inc_id = add_transaction("2026-12-01", "income", "Salary", 40000, "Monthly pay", db_path=temp_db)
    exp_id = add_transaction("2026-12-03", "expense", "Food", 2500, "Groceries", db_path=temp_db)
    assert inc_id != exp_id

    # Read
    tx = get_transaction_by_id(exp_id, db_path=temp_db)
    assert tx is not None
    assert tx["category"] == "Food"
    assert tx["amount"] == 2500.0

    # Filter & search
    found = get_transactions_df(tx_type="expense", search_text="grocer", db_path=temp_db)
    assert len(found) == 1
    assert int(found.iloc[0]["id"]) == exp_id

    # Update
    updated = update_transaction(exp_id, "2026-12-03", "expense", "Food", 3100, "Groceries + dairy", db_path=temp_db)
    assert updated is True
    tx_after = get_transaction_by_id(exp_id, db_path=temp_db)
    assert tx_after["amount"] == 3100.0
    assert tx_after["description"] == "Groceries + dairy"

    # Delete
    deleted = delete_transaction(inc_id, db_path=temp_db)
    assert deleted is True
    assert get_transaction_by_id(inc_id, db_path=temp_db) is None
    assert get_db_stats(temp_db)["transactions"] == 1


def test_duplicate_csv_imports_are_prevented(temp_db: Path):
    sample_df = parse_csv_bytes(SAMPLE_CSV_PATH.read_bytes())

    # First import inserts all records
    first_val = validate_csv_dataframe(sample_df, existing_fingerprints=get_existing_fingerprints(temp_db))
    first_ins = bulk_insert_transactions(first_val["valid_rows"], skip_duplicates=True, db_path=temp_db)
    assert first_ins["inserted"] == len(sample_df)
    assert first_ins["skipped_duplicates"] == 0

    # Second upload detects every row as a duplicate and inserts 0 new rows
    second_val = validate_csv_dataframe(sample_df, existing_fingerprints=get_existing_fingerprints(temp_db))
    assert len(second_val["valid_rows"]) == 0
    assert len(second_val["duplicate_rows"]) == len(sample_df)

    second_ins = bulk_insert_transactions(sample_df.to_dict("records"), skip_duplicates=True, db_path=temp_db)
    assert second_ins["inserted"] == 0
    assert second_ins["skipped_duplicates"] == len(sample_df)
    assert get_db_stats(temp_db)["transactions"] == len(sample_df)


def test_budgets_crud_and_copy(temp_db: Path):
    upsert_budget("2026-11", "Food", 5000, db_path=temp_db)
    upsert_budget("2026-11", "Rent", 15000, db_path=temp_db)
    # Upsert overwrites cleanly
    upsert_budget("2026-11", "Food", 5500, db_path=temp_db)

    b_nov = get_budgets_df("2026-11", db_path=temp_db)
    assert len(b_nov) == 2
    assert float(b_nov.loc[b_nov["category"] == "Food", "budget_limit"].iloc[0]) == 5500.0

    # Copy to next month
    copied = copy_budgets_to_month("2026-11", "2026-12", db_path=temp_db)
    assert copied == 2
    assert "2026-12" in get_available_months(temp_db)

    # Zero budget allowed safely
    upsert_budget("2026-12", "Utilities", 0, db_path=temp_db)
    b_dec = get_budgets_df("2026-12", db_path=temp_db)
    assert float(b_dec.loc[b_dec["category"] == "Utilities", "budget_limit"].iloc[0]) == 0.0

    # Delete
    assert delete_budget("2026-12", "Rent", db_path=temp_db) is True
    assert len(get_budgets_df("2026-12", db_path=temp_db)) == 2


def test_savings_goals_and_explicit_contributions(temp_db: Path):
    goal_id = add_savings_goal(
        title="Buy Laptop",
        target_amount=60000,
        saved_amount=20000,
        target_date="2027-12-31",
        notes="Work laptop upgrade",
        db_path=temp_db,
    )
    # Initial saved amount logged as an explicit contribution
    contribs = get_savings_contributions_df(goal_id, db_path=temp_db)
    assert len(contribs) == 1
    assert float(contribs.iloc[0]["amount"]) == 20000.0

    # Add explicit contribution
    record_savings_contribution(goal_id, "2026-12-15", 5000, "December transfer", db_path=temp_db)
    goals = get_savings_goals_df(db_path=temp_db)
    assert float(goals.iloc[0]["saved_amount"]) == 25000.0
    assert len(get_savings_contributions_df(goal_id, db_path=temp_db)) == 2

    # Edit goal
    update_savings_goal(goal_id, "Buy Laptop Pro", 65000, 25000, "2027-12-31", "Upgraded target", db_path=temp_db)
    goals_after = get_savings_goals_df(db_path=temp_db)
    assert goals_after.iloc[0]["title"] == "Buy Laptop Pro"
    assert float(goals_after.iloc[0]["target_amount"]) == 65000.0

    # Delete goal cascades contributions
    assert delete_savings_goal(goal_id, db_path=temp_db) is True
    assert get_savings_goals_df(db_path=temp_db).empty
    assert get_savings_contributions_df(goal_id, db_path=temp_db).empty


def test_sql_injection_safety_and_reset(temp_db: Path):
    payload = "'; DROP TABLE Transactions; --"
    tx_id = add_transaction("2026-12-01", "expense", "Other", 100, payload, db_path=temp_db)
    tx = get_transaction_by_id(tx_id, db_path=temp_db)
    assert tx is not None
    assert tx["description"] == payload

    # Backup export returns valid SQLite header bytes
    db_bytes = export_db_bytes(temp_db)
    assert db_bytes.startswith(b"SQLite format 3")

    # Clear transactions only vs full reset
    upsert_budget("2026-12", "Food", 4000, db_path=temp_db)
    assert delete_all_transactions(temp_db) == 1
    assert get_db_stats(temp_db)["transactions"] == 0
    assert get_db_stats(temp_db)["budgets"] == 1

    reset_all_data(temp_db)
    assert get_db_stats(temp_db) == {
        "transactions": 0,
        "budgets": 0,
        "savings_goals": 0,
        "savings_contributions": 0,
    }


def test_user_registration_and_salted_auth(temp_db: Path):
    assert count_users(temp_db) == 0

    user = create_user(
        full_name="Bharath G",
        username="Bharath.G",
        email="Bharath@Example.com",
        password="StrongPassword!1",
        db_path=temp_db,
    )
    assert count_users(temp_db) == 1
    assert user["username"] == "bharath.g"
    assert user["email"] == "bharath@example.com"
    assert "password_hash" not in user

    # Duplicate username or email rejected
    with pytest.raises(ValueError, match="already registered"):
        create_user("Other User", "bharath.g", "other@example.com", "AnotherPass!2", db_path=temp_db)
    with pytest.raises(ValueError, match="already registered"):
        create_user("Other User", "other.u", "bharath@example.com", "AnotherPass!2", db_path=temp_db)

    # Weak password rejected
    with pytest.raises(ValueError, match="at least 8 characters"):
        create_user("Short Pw", "shortpw", "short@example.com", "12345", db_path=temp_db)

    # Login succeeds by username OR email; wrong password returns None
    auth_by_user = authenticate_user("BHARATH.G", "StrongPassword!1", db_path=temp_db)
    auth_by_email = authenticate_user("bharath@example.com", "StrongPassword!1", db_path=temp_db)
    assert auth_by_user is not None and auth_by_user["id"] == user["id"]
    assert auth_by_email is not None and auth_by_email["id"] == user["id"]
    assert authenticate_user("bharath.g", "WrongPassword!", db_path=temp_db) is None
    assert authenticate_user("nobody", "StrongPassword!1", db_path=temp_db) is None

    # Resetting financial data preserves local user accounts
    reset_all_data(temp_db)
    assert count_users(temp_db) == 1
