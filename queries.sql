-- queries.sql - DuckDB queries for this project (synthetic data)
-- Ayush Ghosh
-- run from project folder: duckdb < queries.sql
-- analysis.py also runs these and saves results/sql_q1.csv etc
-- paths are relative to the project folder, that tripped me up once


-- Q1 monthly trend, actives / deposits / NGR per active
SELECT
    month,
    COUNT(DISTINCT player_id) AS monthly_active_players,
    ROUND(SUM(deposits_eur), 0) AS deposits_eur,
    ROUND(SUM(withdrawals_eur), 0)                              AS withdrawals_eur,
    ROUND(SUM(net_gaming_revenue_eur), 0)                       AS ngr_proxy_eur,
    ROUND(SUM(net_gaming_revenue_eur)
          / COUNT(DISTINCT player_id), 2)                       AS ngr_per_active_player,
    ROUND(SUM(deposits_eur) / COUNT(DISTINCT player_id), 2)     AS deposits_per_active_player,
    ROUND(AVG(night_sessions_share), 3)                         AS avg_night_sessions_share
FROM read_csv_auto('data/player_month.csv')
GROUP BY month
ORDER BY month;

-- Q2 by channel. LEFT JOIN so never-active players still count,
-- inner join made the per-player numbers look better than they are
SELECT
    p.acquisition_channel,
    COUNT(DISTINCT p.player_id)                                 AS registered_players,
    COUNT(DISTINCT pm.player_id)                                AS ever_active_players,
    ROUND(SUM(pm.deposits_eur), 0)                              AS deposits_eur,
    ROUND(SUM(pm.net_gaming_revenue_eur), 0)                    AS ngr_proxy_eur,
    ROUND(SUM(pm.net_gaming_revenue_eur)
          / COUNT(DISTINCT p.player_id), 2)                     AS ngr_per_registered_player,
    ROUND(AVG(p.deposit_limit_set), 3)                          AS deposit_limit_uptake,
    ROUND(AVG(p.self_excluded_ever), 4)                         AS self_exclusion_rate
FROM read_csv_auto('data/players.csv') p
LEFT JOIN read_csv_auto('data/player_month.csv') pm USING (player_id)
GROUP BY p.acquisition_channel
ORDER BY ngr_per_registered_player DESC;

-- Q3 by country (expecting mostly noise here, and it was)
SELECT
    p.country,
    COUNT(DISTINCT p.player_id)                                 AS registered_players,
    ROUND(SUM(pm.net_gaming_revenue_eur), 0)                    AS ngr_proxy_eur,
    ROUND(SUM(pm.net_gaming_revenue_eur)
          / COUNT(DISTINCT p.player_id), 2)                     AS ngr_per_registered_player,
    ROUND(AVG(p.deposit_limit_set), 3)                          AS deposit_limit_uptake,
    ROUND(AVG(p.reality_check_optin), 3)                        AS reality_check_uptake,
    ROUND(AVG(p.self_excluded_ever), 4)                         AS self_exclusion_rate
FROM read_csv_auto('data/players.csv') p
LEFT JOIN read_csv_auto('data/player_month.csv') pm USING (player_id)
GROUP BY p.country
ORDER BY ngr_proxy_eur DESC;

-- Q4 game mix, share of players vs share of NGR
WITH game_totals AS (
    SELECT
        p.preferred_game,
        COUNT(DISTINCT p.player_id)                             AS players,
        SUM(pm.net_gaming_revenue_eur)                          AS ngr
    FROM read_csv_auto('data/players.csv') p
    LEFT JOIN read_csv_auto('data/player_month.csv') pm USING (player_id)
    GROUP BY p.preferred_game
)
SELECT
    preferred_game,
    players,
    ROUND(100.0 * players / SUM(players) OVER (), 1)            AS pct_of_players,
    ROUND(ngr, 0)                                               AS ngr_proxy_eur,
    ROUND(100.0 * ngr / SUM(ngr) OVER (), 1)                    AS pct_of_ngr
FROM game_totals
ORDER BY ngr DESC;

-- Q5 top 1/5/10% share of NGR. the whale dependence question
WITH player_ngr AS (
    SELECT player_id, SUM(net_gaming_revenue_eur) AS ngr
    FROM read_csv_auto('data/player_month.csv')
    GROUP BY player_id
),
ranked AS (
    SELECT ngr,
           ROW_NUMBER() OVER (ORDER BY ngr DESC) * 1.0
               / COUNT(*) OVER ()                               AS pct_rank
    FROM player_ngr
)
SELECT
    ROUND(100.0 * SUM(CASE WHEN pct_rank <= 0.01 THEN ngr ELSE 0 END) / SUM(ngr), 1) AS top_1pct_ngr_share,
    ROUND(100.0 * SUM(CASE WHEN pct_rank <= 0.05 THEN ngr ELSE 0 END) / SUM(ngr), 1) AS top_5pct_ngr_share,
    ROUND(100.0 * SUM(CASE WHEN pct_rank <= 0.10 THEN ngr ELSE 0 END) / SUM(ngr), 1) AS top_10pct_ngr_share,
    COUNT(*)                                                    AS ever_active_players
FROM ranked;

-- Q6 top 20 players by NGR, quick RFM style summary
SELECT
    player_id,
    MAX(month)                                                  AS last_active_month,
    COUNT(*)                                                    AS active_months,
    SUM(sessions)                                               AS total_sessions,
    ROUND(SUM(deposits_eur), 2)                                 AS total_deposits_eur,
    ROUND(SUM(net_gaming_revenue_eur), 2)                       AS total_ngr_proxy_eur,
    ROUND(AVG(night_sessions_share), 3)                         AS avg_night_share,
    SUM(failed_deposits)                                        AS total_failed_deposits,
    SUM(deposit_limit_hits)                                     AS total_limit_hits
FROM read_csv_auto('data/player_month.csv')
GROUP BY player_id
ORDER BY total_ngr_proxy_eur DESC
LIMIT 20;

-- Q7 RG tools vs self-exclusion
SELECT
    deposit_limit_set,
    reality_check_optin,
    COUNT(*)                                                    AS players,
    ROUND(AVG(self_excluded_ever), 4)                           AS self_exclusion_rate
FROM read_csv_auto('data/players.csv')
GROUP BY deposit_limit_set, reality_check_optin
ORDER BY deposit_limit_set, reality_check_optin;

-- Q8 how many players trip each flag, Jan-Sep only.
-- Oct-Dec left out so we dont peek at the future (leakage)
WITH jan_sep AS (
    SELECT *
    FROM read_csv_auto('data/player_month.csv')
    WHERE month BETWEEN '2025-01' AND '2025-09'
),
per_player AS (
    SELECT
        player_id,
        SUM(failed_deposits)                                    AS failed_deposits_9m,
        SUM(deposit_limit_hits)                                 AS limit_hits_9m,
        SUM(deposit_count)                                      AS deposit_count_9m,
        AVG(night_sessions_share)                               AS avg_night_share,
        AVG(avg_session_minutes)                                AS avg_session_minutes,
        SUM(deposits_eur) - SUM(withdrawals_eur)                AS net_deposits_9m,
        SUM(withdrawals_eur) / NULLIF(SUM(deposits_eur), 0)     AS withdrawal_ratio
    FROM jan_sep
    GROUP BY player_id
)
SELECT
    COUNT(*)                                                    AS players_active_jan_sep,
    SUM(CASE WHEN failed_deposits_9m >= 3 THEN 1 ELSE 0 END)    AS flag_failed_deposits,
    SUM(CASE WHEN limit_hits_9m >= 2 THEN 1 ELSE 0 END)         AS flag_limit_hits,
    SUM(CASE WHEN avg_night_share > 0.35 THEN 1 ELSE 0 END)     AS flag_night_play,
    SUM(CASE WHEN avg_session_minutes > 75 THEN 1 ELSE 0 END)   AS flag_long_sessions,
    SUM(CASE WHEN deposit_count_9m >= 25 THEN 1 ELSE 0 END)     AS flag_frequent_deposits,
    SUM(CASE WHEN net_deposits_9m > 2000
              AND withdrawal_ratio < 0.20 THEN 1 ELSE 0 END)    AS flag_high_net_loss_low_withdrawal
FROM per_player;

-- Q9 cohort check, still active in Dec? simple version for now
WITH cohorts AS (
    SELECT player_id, SUBSTR(CAST(registration_date AS VARCHAR), 1, 7) AS cohort_month
    FROM read_csv_auto('data/players.csv')
),
dec_active AS (
    SELECT DISTINCT player_id
    FROM read_csv_auto('data/player_month.csv')
    WHERE month = '2025-12'
)
SELECT
    c.cohort_month,
    COUNT(*)                                                    AS cohort_players,
    SUM(CASE WHEN d.player_id IS NOT NULL THEN 1 ELSE 0 END)    AS active_in_dec_2025,
    ROUND(AVG(CASE WHEN d.player_id IS NOT NULL THEN 1.0 ELSE 0 END), 3)
                                                                AS dec_retention_rate
FROM cohorts c
LEFT JOIN dec_active d USING (player_id)
GROUP BY c.cohort_month
ORDER BY c.cohort_month;
