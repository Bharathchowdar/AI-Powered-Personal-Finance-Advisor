"""SQLite persistence layer for FinWise AI.

All SQL statements are strictly parameterized to prevent SQL injection.
No banking credentials, passwords, or account numbers are ever stored.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Generator

import pandas as pd

from utils import (
    DEFAULT_DB_PATH,
    build_transaction_fingerprint,
    validate_budget_fields,
    validate_savings_goal_fields,
    validate_transaction_fields,
)

# Log operational errors only — never log full transaction descriptions or user amounts.
logger = logging.getLogger("finwise.database")


class DatabaseError(RuntimeError):
    """Raised when a local SQLite operation fails."""


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    if db_path is None:
        return DEFAULT_DB_PATH
    return Path(db_path)


@contextmanager
def get_connection(db_path: str | Path | None = None) -> Generator[sqlite3.Connection, None, None]:
    """Yield a configured SQLite connection with foreign keys and row factory enabled."""
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        if conn is not None:
            conn.rollback()
        logger.error("SQLite operation failed (%s)", type(exc).__name__)
        raise DatabaseError(f"Local database error: {exc}") from exc
    finally:
        if conn is not None:
            conn.close()


def init_db(db_path: str | Path | None = None) -> None:
    """Create database tables and indexes if they do not already exist."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS Transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                type TEXT NOT NULL CHECK(type IN ('income', 'expense')),
                category TEXT NOT NULL,
                amount REAL NOT NULL CHECK(amount > 0),
                description TEXT NOT NULL DEFAULT '',
                fingerprint TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_tx_date ON Transactions(date);
            CREATE INDEX IF NOT EXISTS idx_tx_type ON Transactions(type);
            CREATE INDEX IF NOT EXISTS idx_tx_category ON Transactions(category);
            CREATE INDEX IF NOT EXISTS idx_tx_fingerprint ON Transactions(fingerprint);

            CREATE TABLE IF NOT EXISTS Budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                month TEXT NOT NULL,
                category TEXT NOT NULL,
                budget_limit REAL NOT NULL CHECK(budget_limit >= 0),
                updated_at TEXT NOT NULL,
                UNIQUE(month, category)
            );

            CREATE INDEX IF NOT EXISTS idx_budgets_month ON Budgets(month);

            CREATE TABLE IF NOT EXISTS SavingsGoals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                target_amount REAL NOT NULL CHECK(target_amount > 0),
                saved_amount REAL NOT NULL DEFAULT 0 CHECK(saved_amount >= 0),
                target_date TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS SavingsContributions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                goal_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                amount REAL NOT NULL CHECK(amount > 0),
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (goal_id) REFERENCES SavingsGoals(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_contrib_goal ON SavingsContributions(goal_id);

            CREATE TABLE IF NOT EXISTS Users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_login_at TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_users_username ON Users(username);
            CREATE INDEX IF NOT EXISTS idx_users_email ON Users(email);
            """
        )


# ---------------------------------------------------------------------------
# Transactions CRUD
# ---------------------------------------------------------------------------
def add_transaction(
    tx_date: Any,
    tx_type: Any,
    category: Any,
    amount: Any,
    description: Any = "",
    db_path: str | Path | None = None,
) -> int:
    """Validate and insert a single transaction. Returns the new transaction ID."""
    clean = validate_transaction_fields(tx_date, tx_type, category, amount, description)
    now = _now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO Transactions (date, type, category, amount, description, fingerprint, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean["date"],
                clean["type"],
                clean["category"],
                clean["amount"],
                clean["description"],
                clean["fingerprint"],
                now,
                now,
            ),
        )
        return int(cursor.lastrowid)


def bulk_insert_transactions(
    records: list[dict[str, Any]],
    skip_duplicates: bool = True,
    db_path: str | Path | None = None,
) -> dict[str, int]:
    """Insert validated transaction records efficiently inside a single transaction.

    Returns counts: {'inserted': n, 'skipped_duplicates': m}.
    """
    if not records:
        return {"inserted": 0, "skipped_duplicates": 0}

    now = _now_iso()
    inserted = 0
    skipped = 0

    with get_connection(db_path) as conn:
        existing_fps: set[str] = set()
        if skip_duplicates:
            rows = conn.execute("SELECT DISTINCT fingerprint FROM Transactions").fetchall()
            existing_fps = {row["fingerprint"] for row in rows}

        seen_batch: set[str] = set()
        to_insert: list[tuple[Any, ...]] = []

        for rec in records:
            clean = validate_transaction_fields(
                rec["date"],
                rec["type"],
                rec["category"],
                rec["amount"],
                rec.get("description", ""),
            )
            fp = clean["fingerprint"]
            if skip_duplicates and (fp in existing_fps or fp in seen_batch):
                skipped += 1
                continue
            seen_batch.add(fp)
            to_insert.append(
                (
                    clean["date"],
                    clean["type"],
                    clean["category"],
                    clean["amount"],
                    clean["description"],
                    fp,
                    now,
                    now,
                )
            )

        if to_insert:
            conn.executemany(
                """
                INSERT INTO Transactions (date, type, category, amount, description, fingerprint, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                to_insert,
            )
            inserted = len(to_insert)

    return {"inserted": inserted, "skipped_duplicates": skipped}


def update_transaction(
    tx_id: int,
    tx_date: Any,
    tx_type: Any,
    category: Any,
    amount: Any,
    description: Any = "",
    db_path: str | Path | None = None,
) -> bool:
    """Update an existing transaction by ID. Returns True if a row was updated."""
    clean = validate_transaction_fields(tx_date, tx_type, category, amount, description)
    now = _now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE Transactions
            SET date = ?, type = ?, category = ?, amount = ?, description = ?, fingerprint = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                clean["date"],
                clean["type"],
                clean["category"],
                clean["amount"],
                clean["description"],
                clean["fingerprint"],
                now,
                int(tx_id),
            ),
        )
        return cursor.rowcount > 0


def delete_transaction(tx_id: int, db_path: str | Path | None = None) -> bool:
    """Delete a single transaction by ID. Returns True if deleted."""
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM Transactions WHERE id = ?", (int(tx_id),))
        return cursor.rowcount > 0


def delete_all_transactions(db_path: str | Path | None = None) -> int:
    """Delete all transactions from local storage. Returns number of deleted rows."""
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM Transactions")
        return cursor.rowcount


def get_transaction_by_id(tx_id: int, db_path: str | Path | None = None) -> dict[str, Any] | None:
    """Fetch one transaction by ID."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, date, type, category, amount, description, fingerprint, created_at, updated_at FROM Transactions WHERE id = ?",
            (int(tx_id),),
        ).fetchone()
        return dict(row) if row else None


def get_transactions_df(
    tx_type: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    categories: list[str] | None = None,
    search_text: str | None = None,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    """Query transactions with optional parameterized filters and return a DataFrame."""
    clauses: list[str] = []
    params: list[Any] = []

    if tx_type:
        clauses.append("type = ?")
        params.append(tx_type.lower())
    if start_date:
        clauses.append("date >= ?")
        params.append(str(start_date))
    if end_date:
        clauses.append("date <= ?")
        params.append(str(end_date))
    if categories:
        placeholders = ",".join("?" for _ in categories)
        clauses.append(f"category IN ({placeholders})")
        params.extend(categories)
    if search_text and search_text.strip():
        like = f"%{search_text.strip()}%"
        clauses.append("(description LIKE ? OR category LIKE ?)")
        params.extend([like, like])

    sql = (
        "SELECT id, date, type, category, amount, description, fingerprint, created_at, updated_at "
        "FROM Transactions"
    )
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY date DESC, id DESC"

    with get_connection(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()

    columns = [
        "id",
        "date",
        "type",
        "category",
        "amount",
        "description",
        "fingerprint",
        "created_at",
        "updated_at",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame([dict(r) for r in rows], columns=columns)


def get_existing_fingerprints(db_path: str | Path | None = None) -> set[str]:
    """Return the set of all stored transaction fingerprints for duplicate detection."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT DISTINCT fingerprint FROM Transactions").fetchall()
        return {r["fingerprint"] for r in rows}


def get_available_months(db_path: str | Path | None = None) -> list[str]:
    """Return sorted descending list of distinct YYYY-MM months present in transactions or budgets."""
    with get_connection(db_path) as conn:
        tx_months = conn.execute(
            "SELECT DISTINCT substr(date, 1, 7) AS m FROM Transactions"
        ).fetchall()
        b_months = conn.execute("SELECT DISTINCT month AS m FROM Budgets").fetchall()
    months = {r["m"] for r in tx_months if r["m"]} | {r["m"] for r in b_months if r["m"]}
    return sorted(months, reverse=True)


# ---------------------------------------------------------------------------
# Budgets CRUD
# ---------------------------------------------------------------------------
def upsert_budget(
    month: str,
    category: str,
    budget_limit: Any,
    db_path: str | Path | None = None,
) -> int:
    """Create or update a monthly category budget limit."""
    clean = validate_budget_fields(month, category, budget_limit)
    now = _now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO Budgets (month, category, budget_limit, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(month, category) DO UPDATE SET
                budget_limit = excluded.budget_limit,
                updated_at = excluded.updated_at
            """,
            (clean["month"], clean["category"], clean["budget_limit"], now),
        )
        row = conn.execute(
            "SELECT id FROM Budgets WHERE month = ? AND category = ?",
            (clean["month"], clean["category"]),
        ).fetchone()
        return int(row["id"])


def get_budgets_df(month: str | None = None, db_path: str | Path | None = None) -> pd.DataFrame:
    """Retrieve budgets, optionally filtered to a single YYYY-MM month."""
    with get_connection(db_path) as conn:
        if month:
            rows = conn.execute(
                "SELECT id, month, category, budget_limit, updated_at FROM Budgets WHERE month = ? ORDER BY category ASC",
                (month,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, month, category, budget_limit, updated_at FROM Budgets ORDER BY month DESC, category ASC"
            ).fetchall()
    columns = ["id", "month", "category", "budget_limit", "updated_at"]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame([dict(r) for r in rows], columns=columns)


def delete_budget(month: str, category: str, db_path: str | Path | None = None) -> bool:
    """Delete a budget limit for a month/category pair."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM Budgets WHERE month = ? AND category = ?",
            (month, category),
        )
        return cursor.rowcount > 0


def copy_budgets_to_month(
    source_month: str,
    target_month: str,
    db_path: str | Path | None = None,
) -> int:
    """Copy all budget limits from source_month into target_month (overwriting matching categories)."""
    src = get_budgets_df(source_month, db_path=db_path)
    if src.empty:
        return 0
    count = 0
    for _, row in src.iterrows():
        upsert_budget(target_month, row["category"], row["budget_limit"], db_path=db_path)
        count += 1
    return count


# ---------------------------------------------------------------------------
# Savings Goals CRUD & Explicit Contributions
# ---------------------------------------------------------------------------
def add_savings_goal(
    title: str,
    target_amount: Any,
    saved_amount: Any,
    target_date: Any,
    notes: str = "",
    db_path: str | Path | None = None,
) -> int:
    """Create a new savings goal. If initial saved_amount > 0, record it explicitly."""
    clean = validate_savings_goal_fields(title, target_amount, saved_amount, target_date, notes)
    now = _now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO SavingsGoals (title, target_amount, saved_amount, target_date, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean["title"],
                clean["target_amount"],
                clean["saved_amount"],
                clean["target_date"],
                clean["notes"],
                now,
                now,
            ),
        )
        goal_id = int(cursor.lastrowid)
        if clean["saved_amount"] > 0:
            conn.execute(
                """
                INSERT INTO SavingsContributions (goal_id, date, amount, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (goal_id, datetime.now().date().isoformat(), clean["saved_amount"], "Initial recorded savings", now),
            )
        return goal_id


def update_savings_goal(
    goal_id: int,
    title: str,
    target_amount: Any,
    saved_amount: Any,
    target_date: Any,
    notes: str = "",
    db_path: str | Path | None = None,
) -> bool:
    """Update an existing savings goal."""
    clean = validate_savings_goal_fields(title, target_amount, saved_amount, target_date, notes)
    now = _now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE SavingsGoals
            SET title = ?, target_amount = ?, saved_amount = ?, target_date = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                clean["title"],
                clean["target_amount"],
                clean["saved_amount"],
                clean["target_date"],
                clean["notes"],
                now,
                int(goal_id),
            ),
        )
        return cursor.rowcount > 0


def record_savings_contribution(
    goal_id: int,
    contribution_date: Any,
    amount: Any,
    note: str = "",
    db_path: str | Path | None = None,
) -> int:
    """Explicitly record a savings contribution and increment the goal's saved_amount."""
    from utils import parse_date_string, to_decimal

    iso_date = parse_date_string(contribution_date)
    dec_amt = to_decimal(amount)
    if dec_amt <= 0:
        raise ValueError("Contribution amount must be greater than zero.")
    clean_note = str(note or "").strip()[:200]
    now = _now_iso()

    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id, saved_amount FROM SavingsGoals WHERE id = ?",
            (int(goal_id),),
        ).fetchone()
        if not existing:
            raise ValueError(f"Savings goal ID {goal_id} not found.")

        new_saved = float(to_decimal(existing["saved_amount"]) + dec_amt)
        cursor = conn.execute(
            """
            INSERT INTO SavingsContributions (goal_id, date, amount, note, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (int(goal_id), iso_date, float(dec_amt), clean_note, now),
        )
        conn.execute(
            "UPDATE SavingsGoals SET saved_amount = ?, updated_at = ? WHERE id = ?",
            (new_saved, now, int(goal_id)),
        )
        return int(cursor.lastrowid)


def get_savings_goals_df(db_path: str | Path | None = None) -> pd.DataFrame:
    """Return all savings goals ordered by target date."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, title, target_amount, saved_amount, target_date, notes, created_at, updated_at
            FROM SavingsGoals
            ORDER BY target_date ASC, id ASC
            """
        ).fetchall()
    columns = ["id", "title", "target_amount", "saved_amount", "target_date", "notes", "created_at", "updated_at"]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame([dict(r) for r in rows], columns=columns)


def get_savings_contributions_df(
    goal_id: int | None = None,
    db_path: str | Path | None = None,
) -> pd.DataFrame:
    """Return recorded savings contributions, optionally for a single goal."""
    with get_connection(db_path) as conn:
        if goal_id is not None:
            rows = conn.execute(
                """
                SELECT c.id, c.goal_id, g.title AS goal_title, c.date, c.amount, c.note, c.created_at
                FROM SavingsContributions c
                JOIN SavingsGoals g ON g.id = c.goal_id
                WHERE c.goal_id = ?
                ORDER BY c.date DESC, c.id DESC
                """,
                (int(goal_id),),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT c.id, c.goal_id, g.title AS goal_title, c.date, c.amount, c.note, c.created_at
                FROM SavingsContributions c
                JOIN SavingsGoals g ON g.id = c.goal_id
                ORDER BY c.date DESC, c.id DESC
                """
            ).fetchall()
    columns = ["id", "goal_id", "goal_title", "date", "amount", "note", "created_at"]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame([dict(r) for r in rows], columns=columns)


def delete_savings_goal(goal_id: int, db_path: str | Path | None = None) -> bool:
    """Delete a savings goal and cascade-delete its recorded contributions."""
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM SavingsGoals WHERE id = ?", (int(goal_id),))
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Database Stats, Backup & Full Reset
# ---------------------------------------------------------------------------
def get_db_stats(db_path: str | Path | None = None) -> dict[str, int]:
    """Return record counts across all tables."""
    with get_connection(db_path) as conn:
        tx_count = conn.execute("SELECT COUNT(*) FROM Transactions").fetchone()[0]
        budget_count = conn.execute("SELECT COUNT(*) FROM Budgets").fetchone()[0]
        goal_count = conn.execute("SELECT COUNT(*) FROM SavingsGoals").fetchone()[0]
        contrib_count = conn.execute("SELECT COUNT(*) FROM SavingsContributions").fetchone()[0]
    return {
        "transactions": int(tx_count),
        "budgets": int(budget_count),
        "savings_goals": int(goal_count),
        "savings_contributions": int(contrib_count),
    }


def reset_all_data(db_path: str | Path | None = None) -> None:
    """Clear all rows from every table while preserving schema."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM SavingsContributions")
        conn.execute("DELETE FROM SavingsGoals")
        conn.execute("DELETE FROM Budgets")
        conn.execute("DELETE FROM Transactions")


def export_db_bytes(db_path: str | Path | None = None) -> bytes:
    """Return raw bytes of the SQLite database file for local backup download."""
    path = resolve_db_path(db_path)
    if not path.exists():
        init_db(path)
    return path.read_bytes()


def check_duplicate_fingerprint(
    iso_date: str,
    tx_type: str,
    amount: float,
    category: str,
    description: str,
    db_path: str | Path | None = None,
) -> bool:
    """Check whether an identical transaction fingerprint already exists in the DB."""
    fp = build_transaction_fingerprint(iso_date, tx_type, amount, category, description)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM Transactions WHERE fingerprint = ? LIMIT 1",
            (fp,),
        ).fetchone()
    return row is not None


# ---------------------------------------------------------------------------
# Local App Authentication (Salted PBKDF2-HMAC-SHA256 — No Banking Credentials)
# ---------------------------------------------------------------------------
_PBKDF2_ITERATIONS = 200_000
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,32}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str) -> str:
    """Hash a password using a random 16-byte salt and PBKDF2-HMAC-SHA256."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        _PBKDF2_ITERATIONS,
    )
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored 'salt$hash' string in constant time."""
    if not password or not stored_hash or "$" not in stored_hash:
        return False
    salt, expected_hex = stored_hash.split("$", 1)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        _PBKDF2_ITERATIONS,
    )
    return hmac.compare_digest(dk.hex(), expected_hex)


def create_user(
    full_name: str,
    username: str,
    email: str,
    password: str,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Register a new local user account and return public profile metadata."""
    clean_name = re.sub(r"\s+", " ", str(full_name or "")).strip()
    if len(clean_name) < 2 or len(clean_name) > 80:
        raise ValueError("Full name must be between 2 and 80 characters.")

    clean_username = str(username or "").strip().lower()
    if not _USERNAME_RE.match(clean_username):
        raise ValueError(
            "Username must be 3–32 characters using letters, numbers, '.', '_', or '-'."
        )

    clean_email = str(email or "").strip().lower()
    if not _EMAIL_RE.match(clean_email) or len(clean_email) > 120:
        raise ValueError("Please enter a valid email address.")

    pw_hash = hash_password(password)
    now = _now_iso()

    with get_connection(db_path) as conn:
        dup_user = conn.execute(
            "SELECT 1 FROM Users WHERE username = ? LIMIT 1", (clean_username,)
        ).fetchone()
        if dup_user:
            raise ValueError(f"Username '{clean_username}' is already registered.")

        dup_email = conn.execute(
            "SELECT 1 FROM Users WHERE email = ? LIMIT 1", (clean_email,)
        ).fetchone()
        if dup_email:
            raise ValueError(f"Email '{clean_email}' is already registered.")

        cursor = conn.execute(
            """
            INSERT INTO Users (username, full_name, email, password_hash, created_at, last_login_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (clean_username, clean_name, clean_email, pw_hash, now, now),
        )
        user_id = int(cursor.lastrowid)

    return {
        "id": user_id,
        "username": clean_username,
        "full_name": clean_name,
        "email": clean_email,
        "created_at": now,
        "last_login_at": now,
    }


def authenticate_user(
    identifier: str,
    password: str,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Authenticate by username or email. Returns public profile dict or None."""
    clean_id = str(identifier or "").strip().lower()
    if not clean_id or not password:
        return None

    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, username, full_name, email, password_hash, created_at, last_login_at
            FROM Users
            WHERE username = ? OR email = ?
            LIMIT 1
            """,
            (clean_id, clean_id),
        ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None

        now = _now_iso()
        conn.execute(
            "UPDATE Users SET last_login_at = ? WHERE id = ?",
            (now, int(row["id"])),
        )

    return {
        "id": int(row["id"]),
        "username": row["username"],
        "full_name": row["full_name"],
        "email": row["email"],
        "created_at": row["created_at"],
        "last_login_at": now,
    }


def count_users(db_path: str | Path | None = None) -> int:
    """Return the number of registered local user accounts."""
    with get_connection(db_path) as conn:
        return int(conn.execute("SELECT COUNT(*) FROM Users").fetchone()[0])
