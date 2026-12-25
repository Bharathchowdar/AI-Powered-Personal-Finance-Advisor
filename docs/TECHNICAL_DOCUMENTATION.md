# FinWise AI — Technical Documentation

**Project Name:** FinWise AI — Personal Finance Advisor  
**Document Type:** Technical Architecture & Developer Reference  
**Version:** 1.0  
**Date:** 24 December 2026  
**Runtime:** Python 3.11.5 | Windows (PowerShell / VS Code)  

---

## 1. Technology Stack & Verified Versions

| Layer | Technology | Installed Version | Constraint (`requirements.txt`) | Purpose |
| --- | --- | --- | --- | --- |
| **Language** | Python | `3.11.5` | `>=3.11` | Backend logic, validation, financial engine, tests |
| **Frontend / UI** | Streamlit | `1.69.0` | `>=1.50.0,<2.0.0` | Multipage UI, forms, tables, theming, navigation |
| **Database** | SQLite 3 (stdlib `sqlite3`) | Built-in | — | Local ACID persistence (`finwise.db`, WAL mode) |
| **Data Processing** | Pandas | `2.3.3` | `>=2.2.0,<3.0.0` | Tabular filtering, grouping, pivots, CSV parsing |
| **Numerical Ops** | NumPy | `2.4.6` | `>=1.26.0,<3.0.0` | Cumulative spending sums & vectorized math |
| **Visualization** | Plotly | `5.24.1` | `>=5.24.0,<6.0.0` | Interactive bar, donut, line, and stacked charts |
| **Local AI (Optional)** | Ollama (`urllib.request`) | External / optional | Stdlib only | Local LLM natural-language explanations |
| **Testing** | Pytest | `8.4.2` | `>=8.3.0,<9.0.0` | Unit & integration test suite |

No React, Next.js, Node.js, FastAPI, paid APIs, or API keys are used.

---

## 2. System Architecture

FinWise AI follows a clean **4-layer local monolith** with strict separation of concerns:

```mermaid
flowchart TD
    subgraph UI["Presentation Layer (Streamlit 1.69.0)"]
        APP["app.py (st.navigation + Theme CSS)"]
        PAGES["pages/*.py (8 Feature Modules)"]
    end

    subgraph SVC["Business Logic Layer (Pure Python)"]
        FE["finance_engine.py (Decimal Math & CSV Validator)"]
        AI["ai_advisor.py (Rule Engine + Optional Ollama)"]
        UT["utils.py (Constants, Validators, INR, CSS, Chart Theme)"]
    end

    subgraph DATA["Persistence Layer (SQLite 3)"]
        DB["database.py (Parameterized CRUD & Deduplication)"]
        SQLITE[("finwise.db (WAL + Foreign Keys)")]
    end

    subgraph EXT["Optional Local Service"]
        OLLAMA["Ollama HTTP Server (localhost:11434)"]
    end

    APP --> PAGES
    PAGES --> FE
    PAGES --> AI
    PAGES --> DB
    PAGES --> UT
    AI --> FE
    AI --> UT
    AI -. "Opt-in JSON summary only" .-> OLLAMA
    FE --> UT
    DB --> UT
    DB --> SQLITE
```

### Design Principles
- **Zero business logic in UI templates:** Pages invoke `database.py`, `finance_engine.py`, and `ai_advisor.py` directly.
- **Deterministic core:** Financial calculations always run in Python (`Decimal` with `ROUND_HALF_UP`) — never delegated to an LLM.
- **Graceful degradation:** Every page handles empty datasets, zero denominators, `NaN`, missing CSV columns, invalid inputs, and missing Ollama installations without crashing.
- **Testability:** `database.py` accepts an explicit `db_path` parameter on every function so Pytest tests run cleanly in isolated `tmp_path` SQLite files.

---

## 3. Repository Structure

```text
AI-Powered Personal Finance Advisor/
├── .streamlit/
│   └── config.toml                 # Light base, forest-green/alabaster theme, telemetry off
├── docs/
│   ├── FUNCTIONAL_DOCUMENTATION.md # Business & functional specification
│   └── TECHNICAL_DOCUMENTATION.md  # This document
├── app.py                          # Entry point: page config, init_db, CSS, st.navigation
├── utils.py                        # Shared constants, validation, INR/pct formatting, CSS & Plotly theme
├── database.py                     # SQLite schema, connection manager, CRUD, backup, reset
├── finance_engine.py               # Decimal calculations, trends, budget/goal math, CSV pipeline
├── ai_advisor.py                   # Rule-based insight generator + optional Ollama HTTP client
├── requirements.txt                # Dependency version ranges
├── README.md                       # Quick-start & project overview
├── .gitignore                      # Ignores .venv, *.db, caches, secrets
├── finwise.db                      # Runtime SQLite DB (gitignored; starts empty)
├── pages/
│   ├── dashboard.py                # Module 1: Home Dashboard
│   ├── income.py                   # Module 2: Income Management
│   ├── expenses.py                 # Module 3: Expense Tracker
│   ├── budgets.py                  # Module 4: Budget Management
│   ├── ai_insights.py              # Module 5: AI Financial Advisor
│   ├── savings.py                  # Module 6: Savings Goal Tracker
│   ├── analytics.py                # Module 7: Financial Analytics & CSV Reports
│   └── data_management.py          # Modules 8 & 9: CSV Import/Export, Demo Data, Backup & Reset
├── sample_data/
│   └── sample_transactions.csv     # 82 fictional transactions (Jul–Dec 2026)
└── tests/
    ├── test_database.py            # SQLite CRUD, dedup, cascades, SQLi, backup & reset tests
    └── test_finance_engine.py      # Calculations, zero-safety, CSV, AI rules & fallback tests
```

---

## 4. Database Design (`database.py`)

### 4.1 Entity-Relationship Diagram

```mermaid
erDiagram
    Transactions {
        INTEGER id PK "AUTOINCREMENT"
        TEXT date "NOT NULL (YYYY-MM-DD)"
        TEXT type "NOT NULL CHECK('income','expense')"
        TEXT category "NOT NULL"
        REAL amount "NOT NULL CHECK(> 0)"
        TEXT description "NOT NULL DEFAULT ''"
        TEXT fingerprint "NOT NULL (SHA-256 hex)"
        TEXT created_at "NOT NULL (ISO timestamp)"
        TEXT updated_at "NOT NULL (ISO timestamp)"
    }

    Budgets {
        INTEGER id PK "AUTOINCREMENT"
        TEXT month "NOT NULL (YYYY-MM)"
        TEXT category "NOT NULL"
        REAL budget_limit "NOT NULL CHECK(>= 0)"
        TEXT updated_at "NOT NULL (ISO timestamp)"
    }

    SavingsGoals {
        INTEGER id PK "AUTOINCREMENT"
        TEXT title "NOT NULL"
        REAL target_amount "NOT NULL CHECK(> 0)"
        REAL saved_amount "NOT NULL DEFAULT 0 CHECK(>= 0)"
        TEXT target_date "NOT NULL (YYYY-MM-DD)"
        TEXT notes "NOT NULL DEFAULT ''"
        TEXT created_at "NOT NULL (ISO timestamp)"
        TEXT updated_at "NOT NULL (ISO timestamp)"
    }

    SavingsContributions {
        INTEGER id PK "AUTOINCREMENT"
        INTEGER goal_id FK "NOT NULL -> SavingsGoals(id) ON DELETE CASCADE"
        TEXT date "NOT NULL (YYYY-MM-DD)"
        REAL amount "NOT NULL CHECK(> 0)"
        TEXT note "NOT NULL DEFAULT ''"
        TEXT created_at "NOT NULL (ISO timestamp)"
    }

    SavingsGoals ||--o{ SavingsContributions : "has audited contributions"
```

### 4.2 Constraints & Indexes
- **Connection pragmas** (applied inside `get_connection()` context manager):
  - `PRAGMA foreign_keys = ON;`
  - `PRAGMA journal_mode = WAL;`
  - `timeout=15.0`, `sqlite3.Row` row factory, automatic `commit()` / `rollback()` / `close()`.
- **Unique constraint:** `Budgets` enforces `UNIQUE(month, category)` with `ON CONFLICT(month, category) DO UPDATE`.
- **Indexes:**
  - `idx_tx_date` on `Transactions(date)`
  - `idx_tx_type` on `Transactions(type)`
  - `idx_tx_category` on `Transactions(category)`
  - `idx_tx_fingerprint` on `Transactions(fingerprint)`
  - `idx_budgets_month` on `Budgets(month)`
  - `idx_contrib_goal` on `SavingsContributions(goal_id)`
- **Exception Wrapping:** `sqlite3.Error` is caught, rolled back, logged by exception *type name only* (never leaking descriptions/amounts), and re-raised as `DatabaseError`.

### 4.3 Fingerprint Design (`build_transaction_fingerprint`)
```text
payload = f"{iso_date}|{tx_type.lower()}|{amount_paise}|{category.lower()}|{normalized_desc}"
fingerprint = hashlib.sha256(payload.encode("utf-8")).hexdigest()
```
- `amount_paise` converts `Decimal` amount to integer paise (`int(to_decimal(amount) * 100)`) to avoid floating-point representation drift (e.g., `100.1` vs `100.10`).
- `fingerprint` is indexed **non-uniquely** so legitimate manual duplicates (e.g., two identical coffees on the same day) can still be recorded manually, while CSV imports (`bulk_insert_transactions(..., skip_duplicates=True)`) and `validate_csv_dataframe()` strictly detect and skip duplicates both against existing DB records and within the same uploaded CSV batch.

---

## 5. Module-by-Module API Reference

### 5.1 `utils.py`
**Constants:**
- `APP_NAME`, `APP_TAGLINE`, `EDUCATIONAL_DISCLAIMER`, `DATA_SOURCE_NOTE`
- `PROJECT_ROOT`, `DEFAULT_DB_PATH` (`finwise.db`), `SAMPLE_CSV_PATH`
- `INCOME_SOURCES` (5), `EXPENSE_CATEGORIES` (10), `DISCRETIONARY_CATEGORIES` (`Shopping`, `Entertainment`, `Subscriptions`, `Food`)
- `REQUIRED_CSV_COLUMNS` (`date`, `type`, `category`, `amount`, `description`), `TRANSACTION_TYPES` (`income`, `expense`)
- `THEME_COLORS` (dict), `CHART_PALETTE` (10-color executive palette), `CUSTOM_CSS`

**Functions:**
- `to_decimal(value, default="0") -> Decimal` — Parses numbers/strings (strips commas and `Rs.`/`INR`/`₹` prefixes), verifies finiteness, quantizes to `0.01` with `ROUND_HALF_UP`.
- `round_money(value) -> float` — Float rounded via `to_decimal`.
- `_format_indian_integer(num_str) -> str` — Indian numbering comma grouping (`12,34,567`).
- `format_inr(amount, show_sign=False) -> str` — Formats as `Rs. 25,000.00` or `-Rs. 1,200.00`.
- `format_pct(value, decimals=1, not_set_label="Not set") -> str` — Safe against `None`, `NaN`, and `Inf`.
- `parse_date_string(raw) -> str` — Normalizes 7 accepted formats into ISO `YYYY-MM-DD`.
- `month_key_from_date(iso_date)`, `month_label(month_key)`, `previous_month_key(month_key)`, `current_month_key()`.
- `validate_transaction_fields(tx_date, tx_type, category, amount, description="") -> dict` — Canonicalizes and validates transaction; returns fields + `fingerprint`.
- `build_transaction_fingerprint(iso_date, tx_type, amount, category, description) -> str`.
- `validate_month_key(month_key)`, `validate_budget_fields(month_key, category, budget_limit)`, `validate_savings_goal_fields(title, target_amount, saved_amount, target_date, notes="")`.
- `escape_html(text) -> str` — Wraps `html.escape(..., quote=True)` to prevent XSS inside custom HTML cards.
- UI builders: `render_hero`, `render_kpi_card`, `render_progress_bar`, `render_insight_card`, `render_empty_state`, `style_plotly_fig`.

### 5.2 `database.py`
- **Exception:** `DatabaseError(RuntimeError)`
- **Connection & Setup:** `resolve_db_path`, `get_connection`, `init_db`
- **Transactions:** `add_transaction`, `bulk_insert_transactions`, `update_transaction`, `delete_transaction`, `delete_all_transactions`, `get_transaction_by_id`, `get_transactions_df`, `get_existing_fingerprints`, `get_available_months`, `check_duplicate_fingerprint`
- **Budgets:** `upsert_budget`, `get_budgets_df`, `delete_budget`, `copy_budgets_to_month`
- **Savings Goals & Contributions:** `add_savings_goal`, `update_savings_goal`, `record_savings_contribution`, `get_savings_goals_df`, `get_savings_contributions_df`, `delete_savings_goal`
- **Maintenance:** `get_db_stats`, `reset_all_data`, `export_db_bytes`

*Atomicity notes:*
- `bulk_insert_transactions` loads existing fingerprints once and inserts all new rows inside one SQLite transaction using `executemany`.
- `add_savings_goal` inserts both the goal and its initial contribution record (when `saved_amount > 0`) in one transaction.
- `record_savings_contribution` logs the contribution and increments `SavingsGoals.saved_amount` atomically using `Decimal` arithmetic.

### 5.3 `finance_engine.py`
- **Filtering:** `filter_df_by_month`, `filter_df_by_date_range`, `available_months_in_df`
- **Core Metrics:** `_decimal_sum`, `calculate_summary`, `calculate_category_breakdown`, `get_highest_spending_category`, `calculate_monthly_trends`, `calculate_daily_spending_trend`
- **Budgets:** `calculate_budget_status`, `calculate_overall_budget_summary`
- **Savings Goals:** `calculate_savings_goal_progress`, `calculate_overall_savings_summary`
- **CSV Pipeline:** `build_sample_csv_template`, `parse_csv_bytes`, `validate_csv_dataframe`, `dataframe_to_csv_bytes`

*Pandas `NaN` safeguard:* When a DataFrame column contains floats alongside `None`, Pandas converts `None` to `np.float64('nan')`. Both `format_pct()` and `render_progress_bar()` in `utils.py` and card rendering in `pages/budgets.py` check `math.isnan()` explicitly so zero/unset budgets always render `"Not set"` cleanly rather than `"nan%"`.

### 5.4 `ai_advisor.py`
- **Defaults:** `DEFAULT_OLLAMA_URL = "http://localhost:11434"`, `DEFAULT_OLLAMA_MODEL = "llama3.2:latest"`
- **Deterministic Layer:** `build_financial_snapshot`, `generate_rule_based_insights`
- **Ollama Layer:** `_normalize_ollama_url`, `check_ollama_status`, `_build_safe_ollama_prompt`, `_extract_numeric_tokens`, `generate_ollama_explanation`

---

## 6. Local Ollama Integration & Guardrails

```mermaid
sequenceDiagram
    participant U as User (Browser)
    participant P as pages/ai_insights.py
    participant A as ai_advisor.py
    participant F as finance_engine.py
    participant O as Ollama (localhost:11434)

    U->>P: Select month & view advisor
    P->>A: generate_rule_based_insights(...)
    A->>F: Compute summary, budgets, trends, goals
    F-->>A: Verified Decimal-rounded metrics
    A-->>P: Deterministic insights + triggers
    P-->>U: Render rule-based cards (always works offline)

    U->>P: Check opt-in checkbox & click Generate
    P->>A: generate_ollama_explanation(analysis, model, url)
    A->>O: GET /api/tags (2.5s timeout)
    alt Ollama unreachable or model missing
        O--xA: Error / missing model
        A-->>P: success=False, mode="rule_based_fallback"
        P-->>U: Friendly fallback warning (keep rule cards)
    else Model available
        A->>O: POST /api/chat (aggregated JSON summary only, temp=0.2)
        O-->>A: Natural-language explanation
        A->>A: Compare numeric tokens >= 100 against source prompt
        A-->>P: success=True + text + unverified_numbers[]
        P-->>U: Render explanation (+ warning if unverified numbers found)
    end
```

### Privacy & Hallucination Guardrails
1. **No Raw Personal Text:** `_build_safe_ollama_prompt()` sends *only* aggregated JSON (totals, ratios, top 5 category totals, exceeded budget summaries, goal totals, rule titles/triggers). Transaction descriptions (e.g., merchant or employer names) are **never** included.
2. **Explicit Opt-In:** The generate button stays disabled until the user checks the privacy opt-in checkbox.
3. **Low Temperature (`0.2`):** Reduces creative drift in numeric citations.
4. **Post-Generation Check:** `_extract_numeric_tokens()` flags any numeric token `≥ 100` (other than the current calendar year) in Ollama's output that did not appear in the verified input JSON.
5. **Model Matching:** Supports exact names (`llama3.2:latest`) and tagless prefixes (`llama3.2`).

---

## 7. Streamlit Execution & State Management Patterns

- **Entry point (`app.py`):**
  1. `st.set_page_config(...)` called first.
  2. `init_db()` ensures schema exists without loading sample data.
  3. `st.markdown(CUSTOM_CSS, unsafe_allow_html=True)` injects the global design system.
  4. `st.navigation(pages, position="sidebar")` registers 8 `st.Page(...)` modules across 3 groups.
  5. `nav.run()` executes the selected page; sidebar footer reads live `get_db_stats()`.
- **Flash Messages:** After mutating SQLite, pages write `st.session_state["<module>_flash"] = (kind, message)` and call `st.rerun()`, popping and rendering the message at the top of the next run.
- **Duplicate Submission Protection:** Forms use `clear_on_submit=True` for add/contribute forms and unique widget keys (`f"edit_income_form_{chosen_id}"`, `f"bud_in_{sel_month}_{cat}"`).
- **Two-Step Delete Confirmation:** Delete actions store a pending ID in session state (`inc_confirm_delete_id`, `exp_confirm_delete_id`, `bud_confirm_rm`, `sav_confirm_delete_id`) and require clicking **Confirm Delete** before executing SQL `DELETE`.
- **Streamlit 1.69.0 Compatibility:** Uses `width="stretch"` across `st.dataframe`, `st.plotly_chart`, `st.button`, `st.download_button`, and `st.data_editor` (replacing deprecated `use_container_width=True`).

---

## 8. UI / Design System Implementation

### Native Theme (`.streamlit/config.toml`)
```toml
[theme]
base = "light"
primaryColor = "#12352B"
backgroundColor = "#F7F5F0"
secondaryBackgroundColor = "#FFFFFF"
textColor = "#1B2420"
font = "sans serif"

[browser]
gatherUsageStats = false
```

### CSS Token System (`utils.py`)
- **Theme:** Classic Executive Banking (deep forest green `#12352B`, forest rail `#091914→#0B1D17`, charcoal `#1B2420`, brushed gold `#B8933A` / `#D4B05E`, warm alabaster `#F7F5F0`, emerald `#1E6B52`, burgundy `#9E2A2B`, antique bronze `#A66A14`).
- **Typography:** Google Fonts `Playfair Display` (headings, hero, KPI values, wordmark) and `Plus Jakarta Sans` (body, labels, tables, inputs) with `font-variant-numeric: tabular-nums` on KPI values.
- **Border Radii:** Hero banners `22px`, KPI/content cards & forms `20px`, insight cards & expanders `18px`, tabs `16px`, buttons & sidebar links `12px`, badges/progress bars `999px`.
- **Accessibility:** Readable contrast across dark sidebar and light alabaster cards, plus numeric tables accompanying interactive Plotly charts.

---

## 9. Security & Privacy Architecture

| Concern | Mitigation Implemented |
| --- | --- |
| **SQL Injection** | 100% parameterized queries (`?` placeholders) across `database.py`. Tested with `'; DROP TABLE Transactions; --`. |
| **HTML / XSS Injection** | Every user string injected into custom HTML cards passes through `escape_html()` (`html.escape(..., quote=True)`). |
| **Sensitive Data Exposure** | Zero banking passwords, card numbers, account numbers, or login credentials stored. |
| **Log Leakage** | `finwise.database` logs only exception class names — never transaction descriptions or amounts. |
| **External Data Egress** | Local-only SQLite storage; optional Ollama calls target user-configured local endpoint only after explicit opt-in and strip all raw descriptions. |
| **CSV Injection / Malformed Files** | Explicit encoding decoding, header check, strict type/category/amount validation, max 250-char descriptions, no silent imports. |
| **Git Hygiene** | `.gitignore` excludes `.venv/`, `*.db`, `*.db-wal`, `*.db-shm`, `__pycache__/`, `.pytest_cache/`, `.env`, `.streamlit/secrets.toml`. |

---

## 10. Performance Characteristics

- Target requirement (BRD v1.0): usable with **10,000+ local entries**.
- **Database:** Indexed `date`, `type`, `category`, and `fingerprint` columns; WAL journaling for smooth concurrent reads; single-transaction `executemany` bulk inserts with `O(n)` set lookup for duplicate fingerprints.
- **UI Rendering:** `pages/expenses.py` renders up to 500 most recent matching rows in the grid (300 in edit selector) while calculating KPI totals over 100% of matching records.

---

## 11. Testing & Verification

### 11.1 Automated Pytest Suite (16 Tests)
Run with:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

| Test File | Test Function | What It Verifies |
| --- | --- | --- |
| `tests/test_database.py` | `test_database_starts_empty_and_persists_crud` | Empty init, add/read/filter/search/update/delete persistence |
| `tests/test_database.py` | `test_duplicate_csv_imports_are_prevented` | Repeated CSV import inserts 0 duplicates |
| `tests/test_database.py` | `test_budgets_crud_and_copy` | Upsert, copy-to-month, zero budget allowed, delete |
| `tests/test_database.py` | `test_savings_goals_and_explicit_contributions` | Initial & added contributions, edit, cascade delete |
| `tests/test_database.py` | `test_sql_injection_safety_and_reset` | SQLi string stored literally, valid SQLite backup bytes, clear vs reset |
| `tests/test_finance_engine.py` | `test_income_expense_and_net_balance_brd_acceptance` | Rs. 40,000 − Rs. 26,000 = Rs. 14,000, 35.0% surplus |
| `tests/test_finance_engine.py` | `test_zero_income_and_empty_dataframe_handling` | No `ZeroDivisionError` on empty or zero-income data |
| `tests/test_finance_engine.py` | `test_category_breakdown_and_highest_category` | Grouping, rounding, share %, top category |
| `tests/test_finance_engine.py` | `test_monthly_trends_calculation` | Multi-month pivot and surplus rate |
| `tests/test_finance_engine.py` | `test_budget_utilization_brd_acceptance` | Rs. 6,200 / Rs. 5,000 = 124.0%, Rs. 1,200 overrun, zero budget = `"Not set"` |
| `tests/test_finance_engine.py` | `test_savings_goal_progress_and_summary` | Progress %, remaining, months left, monthly pace, completed cap |
| `tests/test_finance_engine.py` | `test_inr_formatting_and_validation` | Indian grouping, canonicalization, negative/zero/invalid category rejections |
| `tests/test_finance_engine.py` | `test_csv_validation_missing_columns_and_invalid_rows` | Missing column check, duplicate & invalid row flagging |
| `tests/test_finance_engine.py` | `test_sample_csv_file_is_valid` | `sample_transactions.csv` has 0 invalid & 0 duplicate rows |
| `tests/test_finance_engine.py` | `test_ai_rule_based_insights_cite_exact_numbers` | Exact numbers cited, disclaimer present, description omitted from Ollama prompt |
| `tests/test_finance_engine.py` | `test_ollama_unavailable_falls_back_gracefully` | Offline server & missing model return `rule_based_fallback` |

**Latest Executed Results:**
- Pytest: **16 passed** (zero failures)
- `py_compile`: Passed across all Python source files
- Streamlit `AppTest` smoke suite: All **9 scripts** (`app.py` + 8 pages) executed with **zero exceptions and zero deprecation warnings**
- Server health probe: `http://127.0.0.1:8504/_stcore/health` returned **`HTTP 200 ok`**

---

## 12. Windows Setup, Run & Troubleshooting

### Setup & Launch (PowerShell)
```powershell
# Create virtual environment
python -m venv .venv

# Install dependencies
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Run automated tests
.\.venv\Scripts\python.exe -m pytest -v

# Start FinWise AI
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Default URL: `http://localhost:8501`

### Optional Ollama Setup
```powershell
# Install Ollama from https://ollama.com/download, then pull a model:
ollama pull llama3.2

# Verify available models:
ollama list
```

### Common Troubleshooting
| Issue | Resolution |
| --- | --- |
| `streamlit` not recognized | Invoke via `.\.venv\Scripts\python.exe -m streamlit run app.py` instead of bare `streamlit`. |
| Port `8501` already in use | Run with `--server.port 8502`. |
| Ollama not reachable | Ensure Ollama app is running or run `ollama serve` in a separate PowerShell window; check URL matches `http://localhost:11434`. |
| Model not installed error | Run `ollama pull <model_name>` or pick an installed model listed by **Check Ollama Status**. |
| Corrupted local DB during dev | Export CSV if needed, stop the server, delete `finwise.db`, and relaunch to reinitialize cleanly. |
