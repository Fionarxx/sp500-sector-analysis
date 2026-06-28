# S&P 500 Sector Profitability and Capital Efficiency Analysis

---

## How to Run

**1. Install dependencies**

```bash
pip3 install requests pandas
```

**2. Build the database**

```bash
python3 scripts/setup_database.py
```

This downloads the raw CSVs from GitHub, merges and engineers the features, and writes `data/sp500.db` and `data/sp500_clean.csv`.

**3. Run the SQL analysis**

Open `data/sp500.db` in VS Code using the SQLTools extension. Open `sql/analysis.sql`, highlight each query block and press `Cmd+E` to run it. Export as needed in desired format.

---

## Key Findings

- **Information Technology and Communication Services** post the highest EBITDA margins, reflecting capital-light, software-driven business models — some sub-industries exceed 40% margins.
- **Energy and Utilities** show the thinnest margins, consistent with asset-heavy infrastructure and commodity price exposure.
- On **earnings yield**, Financials and Energy sectors appear cheapest relative to market cap — but this partly reflects their structurally lower P/E multiples rather than pure efficiency gains.
- The **size-efficiency relationship is not linear**: mega-cap companies do show higher margins on average, but sector composition drives most of this effect. Within sectors, mid-caps frequently match or outperform mega-caps on earnings yield.
- The **dividend sustainability check** surfaces a small cluster of high-yield names where dividend yield exceeds earnings yield — a potential flag for analysts monitoring payout ratios.

---

## Tools & Languages

- **Python** — data ingestion, cleaning, feature engineering (`pandas`, `sqlite3`, `requests`)
- **SQL (SQLite)** — all analytical queries; uses window functions (`RANK`, `PARTITION BY`, `COUNT OVER`)
- **Data** — open licence CSV sources, no API key or subscription required

---

## Potential Extensions

- Add a second year of data to compute YoY margin change by sector
- Pull FRED macro data (interest rates, CPI) to contextualise sector performance across rate cycles
- Build a Power BI or Tableau dashboard on top of `sp500_clean.csv`
- Extend to full income statement data using `yfinance` for more precise margin calculation

---

## Licence

Code: MIT. Data: [Open Data Commons PDDL](http://opendatacommons.org/licenses/pddl/1.0/).

---

## Author

Fiona ~ Experimenting with SQL