# 💹 FinWise AI — Personal Finance Advisor



.\.venv\Scripts\python.exe -m streamlit run app.py

**FinWise AI** is a local-first, privacy-respecting personal finance management web application built with **Python**, **Streamlit**, **SQLite**, **Pandas**, **NumPy**, **Plotly**, and optional **Ollama** local LLM integration.

It helps individuals track income and expenses, set monthly category budgets, monitor explicitly recorded savings goals, import/export CSV files safely, and receive transparent, explainable financial insights.

> **Educational Disclaimer:** Financial insights are for educational purposes only. FinWise AI does not provide investment recommendations, guaranteed returns, or personalized tax advice.

---

## 1. Business Problem & Objectives

### Business Problem

People often struggle to understand where their money goes when income and spending records are scattered across notes, messages, and bank statements. Without structured categorization, budgets, and clear summaries, spotting overspending and planning savings becomes difficult.

### Project Objectives

- Provide a single, clean dashboard for monthly income, expenses, net balance, budgets, and savings goals.
- Enable easy entry, editing, deletion, filtering, and CSV import/export of financial records.
- Highlight overspending and spending patterns using deterministic, transparent rules.
- Keep all data stored locally in SQLite with zero cloud uploads or banking credential storage.
- Support optional natural-language explanations using a local **Ollama** model without letting the AI invent numbers.

---

## 2. Key Features

| Module                            | What It Does                                                                                                                                                                                                                                                                 |
| --------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **1. Home Dashboard**       | Displays live KPIs (Income, Expenses, Net Balance, Estimated Surplus Rate, Savings Goal Progress, Budget Utilization), interactive income-vs-expense bar chart, expense donut chart, cumulative spending trend, recent transactions, budget alerts, and AI insights preview. |
| **2. Income Management**    | Add, edit, delete (with confirmation), filter by date/source, and view history across `Salary`, `Freelancing`, `Business`, `Investments`, and `Other`.                                                                                                             |
| **3. Expense Tracker**      | Full CRUD, keyword search, category & date filters, quick expense CSV upload, category summaries, highest spending category highlight, and monthly expense trend chart.                                                                                                      |
| **4. Budget Management**    | Set/modify monthly category limits, copy budgets from previous month, monitor utilization progress bars, overspending alerts (e.g., `Budget Exceeded! Rs. 1,200.00 / 124.0%`), and zero-safe `"Not set"` display.                                                        |
| **5. AI Financial Advisor** | Deterministic Python rule-based recommendation engine citing exact totals and trigger rules, plus optional local **Ollama** natural-language summary with automatic fallback and numeric verification check.                                                           |
| **6. Savings Goal Tracker** | Create/edit/delete goals and record **explicit** savings contributions (with contribution audit log). Never assumes unspent income is saved.                                                                                                                           |
| **7. Financial Analytics**  | Date-range filters, interactive Plotly visualizations (Income vs Expense, Spending Distribution, Budget Comparison, Savings Progress), numeric tables, and downloadable CSV reports.                                                                                         |
| **8. CSV Import & Export**  | Downloadable template, column/date/category/positive-amount validation, full row-by-row preview, inline correction editor for invalid rows, SHA-256 fingerprint duplicate prevention, and CSV/SQLite exports.                                                                |
| **9. Data Management**      | Parameterized SQLite CRUD, empty database by default, explicit fictional demo data loader, SQLite `.db` backup download, and confirmation-guarded reset controls.                                                                                                          |

---

## 3. Technology Stack

- **Frontend:** Streamlit (`st.navigation`, `st.Page`, Classic Executive Banking theme: deep forest green, charcoal & warm gold)
- **Backend Logic:** Python 3.11+ (`Decimal` precision for currency arithmetic)
- **Database:** SQLite (`WAL` mode, foreign keys, indexed parameterized queries)
- **Data Processing:** Pandas & NumPy
- **Visualizations:** Plotly
- **AI Integration:** Deterministic rule-based engine + optional local **Ollama** (`http://localhost:11434`)
- **Testing:** Pytest

### Additional Documentation
- [Functional Documentation](docs/FUNCTIONAL_DOCUMENTATION.md) — Business rules, BRD v1.0 traceability, all 9 module specs, AI rule catalog, validations, and acceptance criteria.
- [Technical Documentation](docs/TECHNICAL_DOCUMENTATION.md) — System architecture, ER diagram, API reference, Ollama sequence flow, security, performance, and test suite details.

---

## 4. Project Folder Structure

```text
AI-Powered Personal Finance Advisor/
├── app.py                        # Streamlit entry point, theming & navigation
├── database.py                   # SQLite schema, parameterized CRUD, backups
├── finance_engine.py             # Deterministic calculations & CSV validator
├── ai_advisor.py                 # Rule-based insights & optional Ollama client
├── utils.py                      # Constants, INR formatting, validation & CSS
├── requirements.txt              # Compatible Python dependencies
├── README.md                     # Project documentation
├── .gitignore                    # Excludes venv, local .db, caches, secrets
│
├── pages/
│   ├── dashboard.py              # Module 1: Home Dashboard
│   ├── income.py                 # Module 2: Income Management
│   ├── expenses.py               # Module 3: Expense Tracker
│   ├── budgets.py                # Module 4: Budget Management
│   ├── ai_insights.py            # Module 5: AI Financial Advisor
│   ├── savings.py                # Module 6: Savings Goal Tracker
│   ├── analytics.py              # Module 7: Financial Analytics
│   └── data_management.py        # Modules 8 & 9: CSV & Data Management
│
├── tests/
│   ├── test_finance_engine.py    # Unit tests: math, CSV, AI fallback
│   └── test_database.py          # Unit tests: SQLite CRUD, dedup, backup
│
└── sample_data/
    └── sample_transactions.csv   # Fictional dataset (Jul–Dec 2026)
```

---

## 5. Windows Setup & Running Instructions (PowerShell)

Open the project folder in **VS Code**, open a **PowerShell** terminal, and run:

```powershell
# 1. Create a virtual environment
python -m venv .venv

# 2. Install required dependencies
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Launch the Streamlit application
.\.venv\Scripts\python.exe -m streamlit run app.py
```

By default, Streamlit opens the application at:

- **Local URL:** `http://localhost:8501`

---

## 6. Database Explanation

FinWise AI creates a local SQLite database file (`finwise.db`) automatically on first launch with **zero sample records** pre-loaded.

### Tables

1. **`Transactions`**: `id`, `date`, `type` (`income`/`expense`), `category`, `amount` (`> 0`), `description`, `fingerprint` (SHA-256 hash for duplicate detection), `created_at`, `updated_at`.
2. **`Budgets`**: `id`, `month` (`YYYY-MM`), `category`, `budget_limit` (`>= 0`), `updated_at` — unique on `(month, category)`.
3. **`SavingsGoals`**: `id`, `title`, `target_amount` (`> 0`), `saved_amount` (`>= 0`), `target_date`, `notes`, `created_at`, `updated_at`.
4. **`SavingsContributions`**: `id`, `goal_id` (FK → `SavingsGoals.id` with `ON DELETE CASCADE`), `date`, `amount` (`> 0`), `note`, `created_at`.

### Security & Privacy Practices

- All SQL queries are parameterized (prevents SQL injection).
- No fake login system, banking passwords, card numbers, or account credentials are stored.
- Application logging never writes raw transaction descriptions or amounts.
- Users can export a CSV or `.db` backup and wipe local data at any time.

---

## 7. Financial Calculation Formulas

- **Total Income** = Sum of all `income` transactions in the selected period.
- **Total Expenses** = Sum of all `expense` transactions in the selected period.
- **Net Balance** = `Total Income - Total Expenses` *(not necessarily bank account balance)*.
- **Estimated Surplus Rate** = `(Net Balance / Total Income) × 100` *(displayed as `N/A` when income is zero; labeled as estimated surplus rate, not actual cash saved)*.
- **Budget Utilization** = `(Category Expenses / Category Budget) × 100` *(displayed as `Not set` when budget is zero or unset)*.
- **Savings Goal Progress** = `(Recorded Savings / Target Amount) × 100` *(contributions must be explicitly recorded)*.

All currency values use **INR** formatting (e.g., `Rs. 25,000.00`, `Rs. 1,25,000.00`) computed with `Decimal` rounding (`ROUND_HALF_UP`).

---

## 8. Sample CSV Format & Demo Data

Required CSV columns:

```csv
date,type,category,amount,description
2026-12-01,income,Salary,50000,Monthly salary credit
2026-12-02,expense,Rent,15000,Apartment rent
2026-12-04,expense,Food,1850,Grocery shopping
```

- **Supported dates:** `YYYY-MM-DD`, `DD-MM-YYYY`, `DD/MM/YYYY`, `YYYY/MM/DD`
- **Supported types:** `income`, `expense`
- **Income sources:** `Salary`, `Freelancing`, `Business`, `Investments`, `Other`
- **Expense categories:** `Food`, `Rent`, `Shopping`, `Transportation`, `Utilities`, `Entertainment`, `Healthcare`, `Education`, `Subscriptions`, `Other`

### How to Load Fictional Sample Data

1. Launch FinWise AI (`http://localhost:8501`).
2. Open **CSV & Data Management** from the sidebar.
3. Go to the **Sample Demo Data** tab.
4. Click **Load Fictional Sample Data** to import the fictional Jul–Dec 2026 dataset (`sample_data/sample_transactions.csv`). Clicking it again will not create duplicates.

---

## 9. Optional Ollama Setup (Local AI Explanations)

FinWise AI works **100% offline** using the deterministic rule-based engine even without Ollama. To enable natural-language summaries locally:

1. Install [Ollama](https://ollama.com/download) for Windows.
2. Pull a lightweight model in PowerShell:
   ```powershell
   ollama pull llama3.2
   ```
3. Ensure Ollama is running (`ollama serve` if not already running as a background app).
4. In FinWise AI, navigate to **AI Financial Advisor**, click **Check Ollama Status**, select your model, check the local opt-in privacy box, and click **Generate Natural-Language Explanation**.

Only aggregated monthly numbers and rule triggers are sent to `http://localhost:11434` — never raw transaction descriptions or credentials. A post-generation check flags any numeric values not present in the verified Python summary.

---

## 10. Running Automated Tests

Run the Pytest suite from the project root:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Tests verify:

1. Income, expense, and net balance calculations (including BRD acceptance criteria).
2. Zero-income and empty-database handling.
3. Category breakdown, highest category, and monthly trends.
4. Budget utilization (`124%` / `Rs. 1,200.00` overrun) and zero-budget safety.
5. Savings goal progress and explicit contribution tracking.
6. Input validation and INR formatting.
7. CSV missing-column, invalid-row, and duplicate-import protection.
8. SQLite CRUD persistence, SQL injection safety, backup export, and reset.
9. AI rule-based insight accuracy, privacy filtering, and Ollama fallback handling.

---

## 11. Screenshots

> Run the app locally with the fictional sample dataset to capture screenshots for your presentation:

- `Dashboard` — KPI cards, monthly income vs expenses, expense donut, daily trend, and insights preview.
- `Budgets` — Category progress bars and overspending alert banners.
- `AI Financial Advisor` — Transparent rule cards and optional Ollama local summary.
- `CSV & Data Management` — Validation preview table and inline invalid-row correction editor.

---

## 12. Future Enhancements

- Multi-user authentication and per-user data isolation (if deployed beyond local single-user use).
- Recurring transaction reminders and automatic rule-based categorization suggestions (opt-in).
- Custom user-defined categories and tags.
- Annual tax-year summary exports (educational record keeping only).
- PDF report export alongside CSV reports.
