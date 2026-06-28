-- =============================================================================
-- S&P 500 Sector Profitability & Capital Efficiency Analysis
-- =============================================================================
-- A multi-angle SQL investigation into which market sectors generate the most
-- value relative to their size — and whether large companies are actually more
-- efficient.
--
-- Dataset : S&P 500 constituents + Yahoo Finance financials (open PDDL licence)
-- Engine  : SQLite (syntax compatible with PostgreSQL with minor adjustments)
-- Author  : Kita
-- =============================================================================


-- =============================================================================
-- ANALYSIS 1: Sector-level profitability league table
-- =============================================================================
-- Question: Which GICS sectors have the highest average EBITDA margins,
-- and how much total earnings power do they represent?
-- Insight: Separates capital-light, high-margin sectors (e.g. Tech, Financials)
-- from asset-heavy, low-margin sectors (e.g. Energy, Utilities).
-- =============================================================================

SELECT
    gics_sector,
    COUNT(*)                                        AS company_count,

    -- Profitability
    ROUND(AVG(ebitda_margin) * 100, 2)              AS avg_ebitda_margin_pct,
    ROUND(MIN(ebitda_margin) * 100, 2)              AS min_ebitda_margin_pct,
    ROUND(MAX(ebitda_margin) * 100, 2)              AS max_ebitda_margin_pct,

    -- Scale of earnings
    ROUND(SUM(ebitda_bn), 1)                        AS total_ebitda_bn,

    -- Rank by margin
    RANK() OVER (ORDER BY AVG(ebitda_margin) DESC)  AS margin_rank

FROM companies
WHERE ebitda_margin IS NOT NULL
  AND gics_sector   IS NOT NULL
GROUP BY gics_sector
ORDER BY avg_ebitda_margin_pct DESC;

-- =============================================================================
-- ANALYSIS 2: Capital efficiency — earnings relative to market size
-- =============================================================================
-- Question: Which sectors generate the most earnings per dollar of market cap?
-- Metric:   Earnings yield (EPS / Price) — the inverse of P/E, more comparable
--           across sectors because it's expressed as a percentage return.
-- Insight:  High earnings yield = more "value" per dollar invested.
--           Low yield often signals growth expectations priced in (Tech, Health).
-- =============================================================================

SELECT
    gics_sector,
    COUNT(*)                                            AS company_count,

    -- Earnings yield (higher = more earnings per $ of market cap)
    ROUND(AVG(earnings_yield) * 100, 2)                AS avg_earnings_yield_pct,
    ROUND(AVG(earnings_yield) * 100, 2)                AS median_earnings_yield_pct,

    -- P/E for context (inverse of earnings yield)
    ROUND(AVG(pe_ratio), 1)                            AS avg_pe_ratio,

    -- Price-to-book: how many $ of market value per $ of book value
    ROUND(AVG(pb_ratio), 2)                            AS avg_pb_ratio,

    -- Dividend yield: cash returned to shareholders
    ROUND(AVG(dividend_yield) * 100, 2)                AS avg_dividend_yield_pct,

    RANK() OVER (ORDER BY AVG(earnings_yield) DESC)    AS efficiency_rank

FROM companies
WHERE earnings_yield IS NOT NULL
  AND gics_sector    IS NOT NULL
GROUP BY gics_sector
ORDER BY avg_earnings_yield_pct DESC;


-- =============================================================================
-- ANALYSIS 3: Revenue efficiency — which sectors squeeze the most value
--             from their revenue base?
-- =============================================================================
-- Question: Across sectors, how does the ratio of market cap to revenue (P/S)
--           compare, and which sectors have the fattest EBITDA margins?
-- Insight:  High P/S + high EBITDA margin = the market rewards scalable,
--           capital-light businesses. Low P/S + thin margin = commodity-like.
-- =============================================================================

SELECT
    gics_sector,
    COUNT(*)                                        AS company_count,

    -- Revenue efficiency
    ROUND(AVG(ps_ratio), 2)                         AS avg_price_to_sales,
    ROUND(AVG(ebitda_margin) * 100, 2)              AS avg_ebitda_margin_pct,

    -- Combined signal: if both are high, the sector is capital-light + scalable
    ROUND(AVG(ps_ratio) * AVG(ebitda_margin), 4)    AS scalability_score,

    -- Total estimated revenue base across sector ($bn)
    ROUND(SUM(revenue_est) / 1e9, 1)                AS total_revenue_est_bn,

    RANK() OVER (ORDER BY AVG(ps_ratio) * AVG(ebitda_margin) DESC) AS scalability_rank

FROM companies
WHERE ps_ratio      IS NOT NULL
  AND ebitda_margin IS NOT NULL
  AND gics_sector   IS NOT NULL
GROUP BY gics_sector
ORDER BY scalability_score DESC;


-- =============================================================================
-- ANALYSIS 4: Does size correlate with efficiency?
-- =============================================================================
-- Question: Are mega-cap companies actually more capital-efficient than
--           mid and small caps — or does size work against profitability?
-- Method:   Bucket companies into size bands, then compare EBITDA margin and
--           earnings yield across bands. Use a sector-controlled view to avoid
--           confounding (tech companies tend to be large AND high-margin).
-- =============================================================================

-- 4A: Headline — efficiency by size band
SELECT
    size_band,
    COUNT(*)                                    AS company_count,
    ROUND(AVG(market_cap_bn), 1)                AS avg_market_cap_bn,
    ROUND(AVG(ebitda_margin) * 100, 2)          AS avg_ebitda_margin_pct,
    ROUND(AVG(earnings_yield) * 100, 2)         AS avg_earnings_yield_pct,
    ROUND(AVG(pb_ratio), 2)                     AS avg_pb_ratio,
    ROUND(AVG(dividend_yield) * 100, 2)         AS avg_dividend_yield_pct

FROM companies
WHERE size_band     IS NOT NULL
  AND ebitda_margin IS NOT NULL
GROUP BY size_band
ORDER BY CASE size_band
    WHEN 'Mega (>$200bn)'     THEN 1
    WHEN 'Large ($50-200bn)'  THEN 2
    WHEN 'Mid ($10-50bn)'     THEN 3
    WHEN 'Small (<$10bn)'     THEN 4
END;


-- 4B: Sector-controlled — efficiency by size within each GICS sector
-- Reveals whether the size-efficiency relationship holds after controlling
-- for sector composition bias.
SELECT
    gics_sector,
    size_band,
    COUNT(*)                                    AS company_count,
    ROUND(AVG(ebitda_margin) * 100, 2)          AS avg_ebitda_margin_pct,
    ROUND(AVG(earnings_yield) * 100, 2)         AS avg_earnings_yield_pct

FROM companies
WHERE size_band     IS NOT NULL
  AND ebitda_margin IS NOT NULL
  AND gics_sector   IS NOT NULL
GROUP BY gics_sector, size_band
HAVING COUNT(*) >= 3
ORDER BY gics_sector,
         CASE size_band
             WHEN 'Mega (>$200bn)'    THEN 1
             WHEN 'Large ($50-200bn)' THEN 2
             WHEN 'Mid ($10-50bn)'    THEN 3
             WHEN 'Small (<$10bn)'    THEN 4
         END;


-- =============================================================================
-- ANALYSIS 5: Top and bottom performers within each sector
-- =============================================================================
-- Question: Within every GICS sector, who are the capital efficiency leaders
--           and laggards — and by how much do they diverge from the sector mean?
-- Method:   Window functions to rank within sector and compute deviation from
--           sector average. Surfaces outliers that drive or drag the sector mean.
-- =============================================================================

WITH sector_avgs AS (
    SELECT
        gics_sector,
        AVG(ebitda_margin)   AS sector_avg_margin,
        AVG(earnings_yield)  AS sector_avg_yield
    FROM companies
    WHERE ebitda_margin  IS NOT NULL
      AND earnings_yield IS NOT NULL
      AND gics_sector    IS NOT NULL
    GROUP BY gics_sector
),
ranked AS (
    SELECT
        c.symbol,
        c.company_name,
        c.gics_sector,
        c.gics_sub_industry,
        c.market_cap_bn,
        c.size_band,
        ROUND(c.ebitda_margin  * 100, 2)  AS ebitda_margin_pct,
        ROUND(c.earnings_yield * 100, 2)  AS earnings_yield_pct,

        -- Deviation from sector mean (in percentage points)
        ROUND((c.ebitda_margin - s.sector_avg_margin) * 100, 2)   AS margin_vs_sector_avg,
        ROUND((c.earnings_yield - s.sector_avg_yield) * 100, 2)   AS yield_vs_sector_avg,

        -- Within-sector ranking
        RANK() OVER (
            PARTITION BY c.gics_sector
            ORDER BY c.ebitda_margin DESC
        ) AS margin_rank_in_sector,

        COUNT(*) OVER (
            PARTITION BY c.gics_sector
        ) AS total_in_sector

    FROM companies c
    JOIN sector_avgs s ON c.gics_sector = s.gics_sector
    WHERE c.ebitda_margin  IS NOT NULL
      AND c.earnings_yield IS NOT NULL
),
top_and_bottom AS (
    SELECT *
    FROM ranked
    WHERE margin_rank_in_sector <= 3
       OR margin_rank_in_sector >= (total_in_sector - 2)
)
SELECT *
FROM top_and_bottom
ORDER BY gics_sector, margin_rank_in_sector;


-- =============================================================================
-- BONUS: Dividend sustainability check
-- =============================================================================
-- Question: Which high-dividend companies look stretched — paying out more
--           than their earnings can support?
-- Metric:   Dividend yield vs earnings yield. If dividend yield > earnings yield,
--           the payout may be unsustainable.
-- =============================================================================

SELECT
    symbol,
    company_name,
    gics_sector,
    ROUND(dividend_yield * 100, 2)                    AS dividend_yield_pct,
    ROUND(earnings_yield * 100, 2)                    AS earnings_yield_pct,
    ROUND((dividend_yield - earnings_yield) * 100, 2) AS excess_yield_pp,
    market_cap_bn,
    size_band

FROM companies
WHERE dividend_yield IS NOT NULL
  AND earnings_yield IS NOT NULL
  AND dividend_yield > earnings_yield
  AND dividend_yield > 0.02
ORDER BY excess_yield_pp DESC
LIMIT 20;