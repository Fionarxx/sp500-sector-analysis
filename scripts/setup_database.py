"""
setup_database.py
-----------------
Downloads S&P 500 constituent and financials data from public GitHub sources,
merges GICS sector classifications, engineers key capital efficiency metrics,
and loads everything into a local SQLite database ready for SQL analysis.

Data sources (open licence - PDDL):
  - constituents-financials.csv  : price, market cap, EBITDA, P/E, P/S, P/B, EPS
  - constituents.csv             : proper GICS Sector + Sub-Industry labels

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  HOW TO RUN THIS IN VS CODE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  BEFORE RUNNING — install dependencies once:
  Open the VS Code terminal (Terminal → New Terminal) and run:

      pip3 install requests pandas

  TO RUN THIS SCRIPT:
  Option A (recommended): In the terminal, type:

      python3 scripts/setup_database.py

  Option B: With this file open in VS Code, click the
  Play button (▷) in the top-right corner of the editor.

  WHAT IT DOES:
  1. Downloads two CSVs from GitHub (requires internet)
  2. Merges and cleans the data
  3. Engineers derived financial metrics
  4. Writes data/sp500.db  (your SQLite database)
  5. Writes data/sp500_clean.csv  (flat file for Power BI / Tableau)

  Run this once. After that, work entirely in analysis.sql.

  AFTER RUNNING:
  - Connect SQLTools to data/sp500.db (see README for steps)
  - Open sql/analysis.sql and run each block with Ctrl+E (Cmd+E on Mac)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  EXTENSIONS YOU NEED IN VS CODE (install via Extensions sidebar):
    1. SQLTools            — run SQL queries against your database
    2. SQLTools SQLite     — the SQLite driver for SQLTools
    3. SQLite Viewer       — browse .db files visually (by Florian Klampfer)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

import sqlite3
import requests
import pandas as pd
import io
import os
import sys


# ── Paths ──────────────────────────────────────────────────────────────────────
# os.path.dirname(__file__) gets the folder this script lives in (scripts/)
# ".." steps up one level to the project root, then into data/
# This means the paths work regardless of where you run the script from.

DB_PATH  = os.path.join(os.path.dirname(__file__), "..", "data", "sp500.db")
CSV_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "sp500_clean.csv")


# ── Source URLs ────────────────────────────────────────────────────────────────
# Both datasets are hosted on GitHub under the Open Data Commons PDDL licence.
# No API key or account required — these are plain CSV files fetched over HTTPS.

URL_FIN = (
    "https://raw.githubusercontent.com/datasets/"
    "s-and-p-500-companies-financials/main/data/constituents-financials.csv"
)
URL_GICS = (
    "https://raw.githubusercontent.com/datasets/"
    "s-and-p-500-companies/main/data/constituents.csv"
)


# ── Helper: download a CSV from a URL into a pandas DataFrame ─────────────────
def download_csv(url: str) -> pd.DataFrame:
    """
    Fetches a CSV from the given URL and returns it as a DataFrame.
    Raises an error if the download fails (e.g. no internet connection).
    """
    print(f"  Downloading: {url.split('/')[-1]} ...", end=" ", flush=True)
    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()  # raises an error if HTTP status is 4xx or 5xx
    except requests.exceptions.ConnectionError:
        print("\n\n  ERROR: Could not connect to the internet.")
        print("  Make sure you're online and try again.\n")
        sys.exit(1)
    except requests.exceptions.Timeout:
        print("\n\n  ERROR: The download timed out. Try again in a moment.\n")
        sys.exit(1)

    df = pd.read_csv(io.StringIO(r.text))
    print(f"OK  ({len(df):,} rows)")
    return df


# ── Step 1: Download and merge the two datasets ────────────────────────────────
def build_dataset() -> pd.DataFrame:
    """
    Downloads both source CSVs, merges them on ticker symbol,
    cleans the data, and engineers the derived metrics used in analysis.sql.
    Returns a single clean DataFrame.
    """

    print("\n[1/3] Fetching data ...")
    df_fin  = download_csv(URL_FIN)   # financials: price, market cap, EBITDA etc.
    df_gics = download_csv(URL_GICS)  # GICS classification: sector + sub-industry


    # ── Clean column names ────────────────────────────────────────────────────
    # Rename to snake_case so they work cleanly in SQL without needing quotes.
    # e.g. "Price/Earnings" becomes pe_ratio

    print("\n[2/3] Merging & cleaning ...")

    df_fin.rename(columns={
        "Symbol":         "symbol",
        "Name":           "company_name",
        "Sector":         "sub_industry_raw",  # sub-industry label, replaced below
        "Price":          "price",
        "Price/Earnings": "pe_ratio",
        "Dividend Yield": "dividend_yield",
        "Earnings/Share": "eps",               # earnings per share
        "52 Week Low":    "week52_low",
        "52 Week High":   "week52_high",
        "Market Cap":     "market_cap",        # raw USD (e.g. 83294183424)
        "EBITDA":         "ebitda",            # raw USD
        "Price/Sales":    "ps_ratio",
        "Price/Book":     "pb_ratio",
        "SEC Filings":    "sec_url",
    }, inplace=True)

    # Keep only the columns we need from the GICS file, then rename them
    df_gics = df_gics[["Symbol", "GICS Sector", "GICS Sub-Industry", "Founded"]].rename(columns={
        "Symbol":            "symbol",
        "GICS Sector":       "gics_sector",       # e.g. "Information Technology"
        "GICS Sub-Industry": "gics_sub_industry",  # e.g. "Semiconductors"
        "Founded":           "founded",
    })

    # Merge: left join means we keep all rows from df_fin and attach GICS labels
    # where the ticker symbol matches. Companies with no GICS match get NaN.
    df = df_fin.merge(df_gics, on="symbol", how="left")


    # ── Drop rows we can't use ────────────────────────────────────────────────
    # We need market_cap, ebitda, and gics_sector for every core metric.
    # Rows missing any of these can't meaningfully participate in the analysis.

    before = len(df)
    df.dropna(subset=["market_cap", "ebitda", "gics_sector"], inplace=True)
    dropped = before - len(df)
    print(f"  Dropped {dropped} rows with missing core fields. Remaining: {len(df):,}")


    # ── Derived metrics ───────────────────────────────────────────────────────
    # These are the engineered features that the SQL analysis queries rely on.
    # Each one is explained below.

    # REVENUE ESTIMATE ($)
    # The dataset doesn't include revenue directly, but we can back it out:
    # Price/Sales ratio = Market Cap / Revenue  →  Revenue = Market Cap / P/S
    # Only calculated where ps_ratio exists and is positive (avoid division by zero).
    df["revenue_est"] = df.apply(
        lambda r: r["market_cap"] / r["ps_ratio"]
        if pd.notna(r["ps_ratio"]) and r["ps_ratio"] > 0 else None,
        axis=1
    )

    # EBITDA MARGIN (%)
    # How much of revenue is retained as EBITDA (operating profit proxy).
    # Formula: EBITDA / Revenue. Higher = more profitable per $ of revenue.
    df["ebitda_margin"] = df.apply(
        lambda r: r["ebitda"] / r["revenue_est"]
        if pd.notna(r["revenue_est"]) and r["revenue_est"] > 0 else None,
        axis=1
    )

    # SHARES OUTSTANDING
    # Derived from: Market Cap = Share Price x Shares Outstanding
    # So: Shares Outstanding = Market Cap / Price
    df["shares_outstanding"] = df.apply(
        lambda r: r["market_cap"] / r["price"]
        if pd.notna(r["price"]) and r["price"] > 0 else None,
        axis=1
    )

    # NET INCOME ESTIMATE ($)
    # EPS (earnings per share) x shares outstanding = total estimated net income.
    df["net_income_est"] = df.apply(
        lambda r: r["eps"] * r["shares_outstanding"]
        if pd.notna(r["eps"]) and pd.notna(r["shares_outstanding"]) else None,
        axis=1
    )

    # EARNINGS YIELD (%)
    # Formula: EPS / Price — the inverse of the P/E ratio.
    # Expressed as a % return: "for every $1 of market cap, how much do you earn?"
    # More comparable across sectors than raw P/E because it's on a common scale.
    df["earnings_yield"] = df.apply(
        lambda r: r["eps"] / r["price"]
        if pd.notna(r["eps"]) and pd.notna(r["price"]) and r["price"] > 0 else None,
        axis=1
    )

    # MARKET CAP & EBITDA IN $BN
    # The raw values are in full USD (e.g. 83,000,000,000).
    # Dividing by 1e9 (1 billion) makes them readable in query results.
    df["market_cap_bn"] = df["market_cap"] / 1e9
    df["ebitda_bn"]     = df["ebitda"]     / 1e9

    # SIZE BAND
    # Buckets each company into a market cap tier.
    # Used in Analysis 4 to compare efficiency across company sizes.
    def size_band(mcap_bn):
        if mcap_bn is None:
            return None
        if mcap_bn >= 200:
            return "Mega (>$200bn)"
        elif mcap_bn >= 50:
            return "Large ($50-200bn)"
        elif mcap_bn >= 10:
            return "Mid ($10-50bn)"
        else:
            return "Small (<$10bn)"

    df["size_band"] = df["market_cap_bn"].apply(size_band)

    # 52-WEEK PRICE RANGE (% of midpoint)
    # How wide is the stock's 52-week trading range relative to its midpoint?
    # A rough proxy for volatility / price stability.
    df["price_range_pct"] = df.apply(
        lambda r: ((r["week52_high"] - r["week52_low"]) / ((r["week52_high"] + r["week52_low"]) / 2)) * 100
        if pd.notna(r["week52_high"]) and pd.notna(r["week52_low"]) else None,
        axis=1
    )

    # Round all float columns to 4 decimal places for cleaner SQL output
    float_cols = [
        "price", "pe_ratio", "dividend_yield", "eps", "week52_low", "week52_high",
        "ps_ratio", "pb_ratio", "market_cap_bn", "ebitda_bn",
        "revenue_est", "ebitda_margin", "shares_outstanding",
        "net_income_est", "earnings_yield", "price_range_pct"
    ]
    for col in float_cols:
        if col in df.columns:
            df[col] = df[col].round(4)

    print(f"  Final dataset: {len(df):,} companies across {df['gics_sector'].nunique()} GICS sectors")
    return df


# ── Step 2: Load everything into SQLite ───────────────────────────────────────
def load_to_sqlite(df: pd.DataFrame) -> None:
    """
    Writes the cleaned DataFrame to a SQLite database file (data/sp500.db).
    Also creates a sector_summary VIEW for quick sector-level exploration,
    and saves a flat CSV copy for use in Power BI or Tableau.

    In VS Code: once this runs, connect SQLTools to data/sp500.db to query it.
    """

    print("\n[3/3] Loading to SQLite ...")

    # Create the data/ directory if it doesn't exist yet
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

    con = sqlite3.connect(DB_PATH)

    # Write the main companies table
    # if_exists="replace" means re-running the script refreshes the data cleanly
    df.drop(columns=["sub_industry_raw", "sec_url"], errors="ignore").to_sql(
        "companies", con, if_exists="replace", index=False
    )

    # Create a sector_summary VIEW
    # A VIEW is like a saved query — it doesn't store data, it runs the SELECT
    # every time you query it. Useful for quick sector-level checks in SQLTools.
    # You'll see it listed under "Views" in the SQLTools sidebar.
    con.execute("DROP VIEW IF EXISTS sector_summary")
    con.execute("""
        CREATE VIEW sector_summary AS
        SELECT
            gics_sector,
            COUNT(*)                          AS company_count,
            ROUND(AVG(market_cap_bn), 2)      AS avg_market_cap_bn,
            ROUND(SUM(market_cap_bn), 2)      AS total_market_cap_bn,
            ROUND(AVG(ebitda_margin), 4)      AS avg_ebitda_margin,
            ROUND(AVG(pe_ratio), 2)           AS avg_pe_ratio,
            ROUND(AVG(pb_ratio), 2)           AS avg_pb_ratio,
            ROUND(AVG(ps_ratio), 2)           AS avg_ps_ratio,
            ROUND(AVG(earnings_yield), 4)     AS avg_earnings_yield,
            ROUND(AVG(dividend_yield), 4)     AS avg_dividend_yield
        FROM companies
        WHERE gics_sector IS NOT NULL
        GROUP BY gics_sector
        ORDER BY total_market_cap_bn DESC
    """)

    con.commit()
    con.close()

    # Also save a flat CSV — useful if you want to load into Power BI or Tableau
    # without needing a database connection
    df.to_csv(CSV_PATH, index=False)

    print(f"  SQLite DB   -> {os.path.abspath(DB_PATH)}")
    print(f"  Clean CSV   -> {os.path.abspath(CSV_PATH)}")


# ── Entry point ───────────────────────────────────────────────────────────────
# This block only runs when you execute the script directly.
# It won't run if another script imports functions from this file.

if __name__ == "__main__":
    print("=" * 60)
    print("  S&P 500 Sector Profitability & Capital Efficiency")
    print("  Database Setup Script")
    print("=" * 60)

    df = build_dataset()
    load_to_sqlite(df)

    print("\n" + "=" * 60)
    print("  Setup complete.")
    print("=" * 60)
    print("""
  Next steps in VS Code:
  ──────────────────────
  1. Click the SQLTools icon in the left sidebar (cylinder icon)
  2. Click 'Add New Connection' -> select SQLite
  3. Point it to:  data/sp500.db
  4. Click 'Test Connection' -> Save Connection
  5. Open sql/analysis.sql
  6. Highlight a query block and press Ctrl+E (Cmd+E on Mac) to run it

  The 'companies' table has 1 row per company.
  The 'sector_summary' view has 1 row per GICS sector (11 rows total).
  Both are visible in the SQLTools sidebar under your connection.
    """)