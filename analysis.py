# analysis.py - the main script for this project
# Ayush Ghosh, Business Analyst Intern (Malta)
#
# Reads data/*.csv, runs the SQL in queries.sql with DuckDB, saves
# results + charts, and makes the Power BI file.
# All numbers in the README come from results/headline_metrics.csv.
#
# Things I had to be careful about (leakage, learned this the hard way
# reading about it): features only use Jan-Sep 2025, churn is defined
# on Oct-Dec, and the planted risky label is ONLY used to score the
# rules at the end. Its not a feature and its not in the Power BI file.
#
# run generate_data.py first, then this

import json
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # so charts save without opening windows
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).parent
os.chdir(ROOT)  # queries.sql uses paths relative to the project folder
(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "charts").mkdir(exist_ok=True)
seed = 42

players = pd.read_csv("data/players.csv", parse_dates=["registration_date"])
pm = pd.read_csv("data/player_month.csv")
labels = pd.read_csv("data/held_out_risky_labels.csv")  # only for scoring rules, see top

numbers = {}  # collect everything for headline_metrics.csv

def save(key, value):
    numbers[key] = value


# monthly KPIs first, sanity check the data loaded properly
save("registered_players", int(len(players)))
save("ever_active_players", int(pm["player_id"].nunique()))
save("player_month_rows", int(len(pm)))
save("total_deposits_eur", round(float(pm["deposits_eur"].sum()), 2))
save("total_ngr_proxy_eur", round(float(pm["net_gaming_revenue_eur"].sum()), 2))
save("risky_label_prevalence_pct", round(100 * float(labels["risky_play_label"].mean()), 2))
save("risky_label_players", int(labels["risky_play_label"].sum()))

monthly = (pm.groupby("month")
             .agg(monthly_active_players=("player_id", "nunique"),
                  deposits_eur=("deposits_eur", "sum"),
                  withdrawals_eur=("withdrawals_eur", "sum"),
                  ngr_proxy_eur=("net_gaming_revenue_eur", "sum"),
                  sessions=("sessions", "sum"),
                  avg_night_sessions_share=("night_sessions_share", "mean"))
             .reset_index())
monthly["ngr_per_active_player"] = monthly["ngr_proxy_eur"] / monthly["monthly_active_players"]
monthly.round(2).to_csv("results/monthly_kpis.csv", index=False)
print("monthly kpis ok, actives in Dec:", int(monthly.monthly_active_players.iloc[-1]))
save("dec_2025_active_players", int(monthly.loc[monthly.month == "2025-12",
                                               "monthly_active_players"].iloc[0]))
save("avg_monthly_active_players", round(float(monthly["monthly_active_players"].mean()), 1))

# one row per player, then RFM segments
player = (pm.groupby("player_id")
            .agg(active_months=("month", "nunique"),
                 last_active_month=("month", "max"),
                 total_deposits=("deposits_eur", "sum"),
                 total_withdrawals=("withdrawals_eur", "sum"),
                 total_bets=("bets_eur", "sum"),
                 total_ngr=("net_gaming_revenue_eur", "sum"),
                 total_bonus=("bonus_eur", "sum"),
                 total_sessions=("sessions", "sum"),
                 avg_session_minutes=("avg_session_minutes", "mean"),
                 avg_night_share=("night_sessions_share", "mean"),
                 total_failed_deposits=("failed_deposits", "sum"),
                 total_limit_hits=("deposit_limit_hits", "sum"))
            .reset_index())
player = players.merge(player, on="player_id", how="left")
for col in ["active_months", "total_deposits", "total_withdrawals", "total_bets",
            "total_ngr", "total_bonus", "total_sessions",
            "total_failed_deposits", "total_limit_hits"]:
    player[col] = player[col].fillna(0)
player["active_in_dec"] = (player["last_active_month"] == "2025-12").astype(int)
# recency: 0 means active in Dec. never active gets 12
last_month_num = pd.to_numeric(player["last_active_month"].str.slice(5, 7), errors="coerce")
player["recency_months"] = (12 - last_month_num).fillna(12)

active = player[player["active_months"] > 0].copy()


def score_1_to_5(series, higher_is_better=True):
    # tried qcut first, it crashed on ties. rank percentile works
    pct = series.rank(pct=True, method="average")
    if not higher_is_better:
        pct = 1 - pct
    return np.clip(np.ceil(pct * 5), 1, 5).astype(int)


active["r_score"] = score_1_to_5(active["recency_months"], higher_is_better=False)
active["f_score"] = score_1_to_5(active["active_months"] * 100 + active["total_sessions"])
active["m_score"] = score_1_to_5(active["total_ngr"])


def get_segment(row):
    # order matters here, first match wins
    if row.r_score >= 4 and row.f_score >= 4 and row.m_score == 5:
        return "Champions"
    if row.m_score == 5 and row.r_score <= 2:
        return "High Value At Risk"
    if row.f_score >= 4 and row.m_score >= 3 and row.r_score >= 3:
        return "Loyal Regulars"
    if row.r_score <= 2 and row.f_score >= 3:
        return "At Risk"
    if row.r_score == 1:
        return "Dormant"
    return "Casual / Developing"


active["segment"] = active.apply(get_segment, axis=1)
player = player.merge(active[["player_id", "r_score", "f_score", "m_score", "segment"]],
                      on="player_id", how="left")
player["segment"] = player["segment"].fillna("Never Active")

seg = (player.groupby("segment")
             .agg(players=("player_id", "count"), ngr=("total_ngr", "sum"),
                  deposits=("total_deposits", "sum"),
                  avg_active_months=("active_months", "mean"))
             .reset_index())
seg["pct_players"] = 100 * seg["players"] / seg["players"].sum()
seg["pct_ngr"] = 100 * seg["ngr"] / seg["ngr"].sum()
seg = seg.sort_values("ngr", ascending=False)
seg.round(2).to_csv("results/segment_summary.csv", index=False)
for name in ["Champions", "High Value At Risk", "Dormant"]:
    row = seg[seg.segment == name].iloc[0]
    key = name.lower().replace(" ", "_")
    save(f"segment_{key}_players", int(row.players))
    save(f"segment_{key}_pct_ngr", round(float(row.pct_ngr), 1))

# how much revenue comes from the top 1/5/10% ?
ranked_ngr = active.sort_values("total_ngr", ascending=False)["total_ngr"].to_numpy()
for pct in [1, 5, 10]:
    k = max(1, int(round(len(ranked_ngr) * pct / 100)))
    save(f"top_{pct}pct_ngr_share_pct",
        round(100 * float(ranked_ngr[:k].sum() / ranked_ngr.sum()), 1))
pd.DataFrame([{"top_pct_of_active_players": p,
               "ngr_share_pct": numbers[f"top_{p}pct_ngr_share_pct"]}
              for p in [1, 5, 10]]).to_csv("results/value_concentration.csv", index=False)

# LTV proxy. very rough: 2025 NGR + a bonus if still active in Dec
# (avg monthly NGR x 6 x 0.70). those numbers are my assumption, not fact.
# same for CAC below, I made those up as a scenario
player["avg_monthly_ngr"] = np.where(player.active_months > 0,
                                     player.total_ngr / player.active_months, 0)
player["ltv_proxy_eur"] = player.total_ngr + np.where(
    player.active_in_dec == 1, player.avg_monthly_ngr * 6 * 0.70, 0)
assumed_cac = {"Organic": 50, "Referral": 80, "Social": 180,
               "Paid Search": 300, "Affiliate": 350}

channel = (player.groupby("acquisition_channel")
                 .agg(registered_players=("player_id", "count"),
                      ngr=("total_ngr", "sum"),
                      mean_ltv_proxy=("ltv_proxy_eur", "mean"),
                      median_ltv_proxy=("ltv_proxy_eur", "median"),
                      deposit_limit_uptake=("deposit_limit_set", "mean"),
                      self_exclusion_rate=("self_excluded_ever", "mean"))
                 .reset_index())
channel["assumed_cac_eur_scenario"] = channel["acquisition_channel"].map(assumed_cac)
channel["mean_ltv_to_assumed_cac"] = channel["mean_ltv_proxy"] / channel["assumed_cac_eur_scenario"]
channel["median_ltv_to_assumed_cac"] = channel["median_ltv_proxy"] / channel["assumed_cac_eur_scenario"]
channel = channel.sort_values("mean_ltv_proxy", ascending=False)
channel.round(3).to_csv("results/channel_summary.csv", index=False)
best_ch, worst_ch = channel.iloc[0], channel.iloc[-1]
save("best_channel_by_ltv_proxy", str(best_ch.acquisition_channel))
save("best_channel_mean_ltv_proxy_eur", round(float(best_ch.mean_ltv_proxy), 2))
save("worst_channel_by_ltv_proxy", str(worst_ch.acquisition_channel))
save("worst_channel_mean_ltv_proxy_eur", round(float(worst_ch.mean_ltv_proxy), 2))
save("overall_mean_ltv_proxy_eur", round(float(player.ltv_proxy_eur.mean()), 2))
save("overall_median_ltv_proxy_eur", round(float(player.ltv_proxy_eur.median()), 2))

for dim, fname in [("country", "country_summary.csv"),
                   ("preferred_game", "game_summary.csv")]:
    out = (player.groupby(dim)
                 .agg(registered_players=("player_id", "count"),
                      ngr=("total_ngr", "sum"),
                      mean_ltv_proxy=("ltv_proxy_eur", "mean"),
                      deposit_limit_uptake=("deposit_limit_set", "mean"),
                      self_exclusion_rate=("self_excluded_ever", "mean"))
                 .reset_index().sort_values("ngr", ascending=False))
    out["pct_ngr"] = 100 * out.ngr / out.ngr.sum()
    out.round(3).to_csv(f"results/{fname}", index=False)
    if dim == "preferred_game":
        slots = out[out.preferred_game == "Slots"].iloc[0]
        save("slots_pct_players", round(100 * float(slots.registered_players) / len(player), 1))
        save("slots_pct_ngr", round(float(slots.pct_ngr), 1))

# Jan-Sep features. Oct-Dec kept seperate for churn definition
early = pm[pm.month <= "2025-09"].copy()
late_ids = set(pm.loc[pm.month >= "2025-10", "player_id"])

feat = (early.groupby("player_id")
             .agg(active_months_9m=("month", "nunique"),
                  deposits_9m=("deposits_eur", "sum"),
                  withdrawals_9m=("withdrawals_eur", "sum"),
                  ngr_9m=("net_gaming_revenue_eur", "sum"),
                  deposit_count_9m=("deposit_count", "sum"),
                  sessions_9m=("sessions", "sum"),
                  avg_session_minutes_9m=("avg_session_minutes", "mean"),
                  avg_night_share_9m=("night_sessions_share", "mean"),
                  failed_deposits_9m=("failed_deposits", "sum"),
                  limit_hits_9m=("deposit_limit_hits", "sum"),
                  last_month_9m=("month", "max"))
             .reset_index())
# deposits going up over time? last 3 active months vs first 3
early_sorted = early.sort_values(["player_id", "month"])
first3 = early_sorted.groupby("player_id").head(3).groupby("player_id")["deposits_eur"].mean()
last3 = early_sorted.groupby("player_id").tail(3).groupby("player_id")["deposits_eur"].mean()
feat["deposit_escalation_ratio"] = feat.player_id.map(last3 / first3.replace(0, np.nan))
feat["withdrawal_ratio_9m"] = feat.withdrawals_9m / feat.deposits_9m.replace(0, np.nan)
feat["net_deposits_9m"] = feat.deposits_9m - feat.withdrawals_9m
feat = feat.merge(players, on="player_id", how="left")
feat["churned_oct_dec"] = (~feat.player_id.isin(late_ids)).astype(int)
save("players_active_jan_sep", int(len(feat)))
save("churn_rate_oct_dec_pct", round(100 * float(feat.churned_oct_dec.mean()), 1))

# the 7 flags. thresholds are my picks, a real RG team would tune these
feat["flag_failed_deposits"] = (feat.failed_deposits_9m >= 3).astype(int)
feat["flag_limit_hits"] = (feat.limit_hits_9m >= 2).astype(int)
feat["flag_night_play"] = (feat.avg_night_share_9m > 0.35).astype(int)
feat["flag_long_sessions"] = (feat.avg_session_minutes_9m > 75).astype(int)
feat["flag_frequent_deposits"] = (feat.deposit_count_9m >= 25).astype(int)
feat["flag_escalation"] = ((feat.deposit_escalation_ratio > 1.5)
                           & (feat.active_months_9m >= 4)).astype(int)
feat["flag_high_net_loss"] = ((feat.net_deposits_9m > 2000)
                              & (feat.withdrawal_ratio_9m < 0.20)).astype(int)
flag_cols = [c for c in feat.columns if c.startswith("flag_")]
feat["risk_flag_count"] = feat[flag_cols].sum(axis=1)

# back-test the rules against the planted label
check_df = feat.merge(labels[["player_id", "risky_play_label"]], on="player_id", how="left")
save("risky_prevalence_among_jan_sep_active_pct",
    round(100 * float(check_df.risky_play_label.mean()), 2))

rules = {
    ">=1 flag (very sensitive)": check_df.risk_flag_count >= 1,
    ">=2 flags (soft-intervention tier)": check_df.risk_flag_count >= 2,
    ">=3 flags (human-review tier)": check_df.risk_flag_count >= 3,
    ">=4 flags (very specific)": check_df.risk_flag_count >= 4,
    "Severe single trigger (failed>=6 or limit hits>=4)":
        (check_df.failed_deposits_9m >= 6) | (check_df.limit_hits_9m >= 4),
}
rows = []
for name, pred in rules.items():
    y, p = check_df.risky_play_label, pred.astype(int)
    rows.append({
        "rule": name, "players_flagged": int(p.sum()),
        "pct_of_active_flagged": round(100 * float(p.mean()), 2),
        "true_positives": int(((p == 1) & (y == 1)).sum()),
        "false_positives": int(((p == 1) & (y == 0)).sum()),
        "false_negatives": int(((p == 0) & (y == 1)).sum()),
        "precision": round(float(precision_score(y, p, zero_division=0)), 3),
        "recall": round(float(recall_score(y, p, zero_division=0)), 3),
        "f1": round(float(f1_score(y, p, zero_division=0)), 3),
    })
backtest = pd.DataFrame(rows)
backtest.to_csv("results/risk_rule_backtest.csv", index=False)
print(backtest[["rule","precision","recall"]].to_string(index=False))
rec = backtest[backtest.rule.str.contains("human-review")].iloc[0]
save("human_review_rule_players_flagged", int(rec.players_flagged))
save("human_review_rule_precision", float(rec.precision))
save("human_review_rule_recall", float(rec.recall))
save("human_review_rule_f1", float(rec.f1))
for _, r in backtest.iterrows():
    slug = r.rule.split(" ")[0].replace(">=", "ge").replace("Severe", "severe")
    save(f"rule_{slug}_precision", float(r.precision))
    save(f"rule_{slug}_recall", float(r.recall))

# which single flags actually carry signal
single = []
for c in flag_cols:
    single.append({"indicator": c, "players_flagged": int(check_df[c].sum()),
                   "precision": round(float(precision_score(
                       check_df.risky_play_label, check_df[c], zero_division=0)), 3),
                   "recall": round(float(recall_score(
                       check_df.risky_play_label, check_df[c], zero_division=0)), 3)})
pd.DataFrame(single).sort_values("precision", ascending=False) \
  .to_csv("results/single_indicator_performance.csv", index=False)

# logistic regression comparison. TODO try a tree model later and compare
num_features = ["active_months_9m", "deposits_9m", "deposit_count_9m", "sessions_9m",
                "avg_session_minutes_9m", "avg_night_share_9m", "failed_deposits_9m",
                "limit_hits_9m", "deposit_escalation_ratio", "withdrawal_ratio_9m",
                "net_deposits_9m", "risk_flag_count"]
X = pd.get_dummies(check_df[num_features + ["age_band", "preferred_game",
                                          "acquisition_channel", "country",
                                          "deposit_limit_set", "reality_check_optin"]],
                   columns=["age_band", "preferred_game", "acquisition_channel", "country"],
                   drop_first=True, dtype=float)
X = X.replace([np.inf, -np.inf], np.nan).fillna(X.median(numeric_only=True))


def try_logistic(y, name):
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.25, random_state=seed, stratify=y)
    model = make_pipeline(StandardScaler(),
                          LogisticRegression(max_iter=1000, class_weight="balanced"))
    model.fit(X_tr, y_tr)
    prob = model.predict_proba(X_te)[:, 1]
    pred = (prob >= 0.5).astype(int)
    metrics = {"model": name, "test_players": int(len(y_te)),
               "positive_rate_pct": round(100 * float(y_te.mean()), 2),
               "roc_auc": round(float(roc_auc_score(y_te, prob)), 3),
               "pr_auc": round(float(average_precision_score(y_te, prob)), 3),
               "precision_at_0.5": round(float(precision_score(y_te, pred, zero_division=0)), 3),
               "recall_at_0.5": round(float(recall_score(y_te, pred, zero_division=0)), 3),
               "f1_at_0.5": round(float(f1_score(y_te, pred, zero_division=0)), 3)}
    coef = pd.Series(model.named_steps["logisticregression"].coef_[0],
                     index=X.columns).sort_values(key=abs, ascending=False)
    return metrics, coef


churn_metrics, churn_coef = try_logistic(check_df.churned_oct_dec, "churn_oct_dec")
risk_metrics, risk_coef = try_logistic(check_df.risky_play_label, "risky_play_label")
pd.DataFrame([churn_metrics]).to_csv("results/churn_model_metrics.csv", index=False)
pd.DataFrame([risk_metrics]).to_csv("results/risk_model_metrics.csv", index=False)
churn_coef.head(12).rename("coefficient").to_csv("results/churn_top_coefficients.csv")
risk_coef.head(12).rename("coefficient").to_csv("results/risk_top_coefficients.csv")
save("churn_model_roc_auc", churn_metrics["roc_auc"])
save("churn_model_precision", churn_metrics["precision_at_0.5"])
save("churn_model_recall", churn_metrics["recall_at_0.5"])
save("risk_model_roc_auc", risk_metrics["roc_auc"])
save("risk_model_pr_auc", risk_metrics["pr_auc"])
save("risk_model_precision", risk_metrics["precision_at_0.5"])
save("risk_model_recall", risk_metrics["recall_at_0.5"])

# RG funnel - who sets limits, who self-excludes
rg = players.merge(labels[["player_id", "risky_play_label"]], on="player_id")
rg_summary = (rg.groupby("risky_play_label")
                .agg(players=("player_id", "count"),
                     deposit_limit_uptake=("deposit_limit_set", "mean"),
                     reality_check_uptake=("reality_check_optin", "mean"),
                     self_exclusion_rate=("self_excluded_ever", "mean"))
                .reset_index())
rg_summary.round(4).to_csv("results/rg_funnel_by_planted_label.csv", index=False)
risky_row = rg_summary[rg_summary.risky_play_label == 1].iloc[0]
safe_row = rg_summary[rg_summary.risky_play_label == 0].iloc[0]
save("deposit_limit_uptake_risky_pct", round(100 * float(risky_row.deposit_limit_uptake), 1))
save("deposit_limit_uptake_non_risky_pct", round(100 * float(safe_row.deposit_limit_uptake), 1))
save("self_exclusion_risky_pct", round(100 * float(risky_row.self_exclusion_rate), 1))
save("self_exclusion_non_risky_pct", round(100 * float(safe_row.self_exclusion_rate), 2))
save("overall_deposit_limit_uptake_pct",
    round(100 * float(players.deposit_limit_set.mean()), 1))
save("overall_self_excluded_players", int(players.self_excluded_ever.sum()))

# KPI definitions table. boring but this is where teams argue
kpi_spec = pd.DataFrame([
    ["Monthly Active Players", "Distinct players with >=1 active month row in month",
     "player_month", "Monthly", "Growth / engagement"],
    ["NGR proxy", "SUM(bets x game margin), proxy not accounting NGR",
     "player_month.net_gaming_revenue_eur", "Monthly", "Revenue"],
    ["NGR per Active Player", "NGR proxy / Monthly Active Players",
     "Derived", "Monthly", "Revenue quality"],
    ["Deposit Limit Uptake", "Players with deposit_limit_set=1 / registered players",
     "players", "Monthly", "Responsible gaming"],
    ["Limit Hit Rate", "Players with >=1 deposit_limit_hits in month / actives",
     "player_month", "Monthly", "Responsible gaming"],
    ["Risk Flag Rate (>=3 flags)", "Players tripping >=3 Jan-Sep indicators / actives",
     "Derived in analysis.py", "Monthly (rolling 9m)", "Responsible gaming"],
    ["Intervention Precision", "Flagged players confirmed risky / all flagged (back-test)",
     "Held-out label (synthetic only)", "Per rule change", "Responsible gaming"],
    ["Churn Rate (Oct-Dec)", "Jan-Sep actives with no Oct-Dec activity / Jan-Sep actives",
     "player_month", "Quarterly", "Retention"],
    ["LTV Proxy", "2025 NGR + Dec-active bonus (avg monthly NGR x6 x0.70 scenario)",
     "Derived in analysis.py", "Monthly", "Player value"],
    ["Top 10% NGR Share", "NGR of top decile of active players / total NGR",
     "player_month", "Monthly", "Concentration risk"],
], columns=["kpi", "definition", "source", "cadence", "owner_area"])
kpi_spec.to_csv("results/kpi_specification.csv", index=False)

# Power BI file. no planted label in here, on purpose
powerbi = player.merge(
    feat[["player_id", "risk_flag_count", "churned_oct_dec"] + flag_cols],
    on="player_id", how="left")
powerbi["risk_flag_count"] = powerbi["risk_flag_count"].fillna(0).astype(int)
powerbi["soft_intervention_flag"] = (powerbi.risk_flag_count >= 2).astype(int)
powerbi["human_review_flag"] = (powerbi.risk_flag_count >= 3).astype(int)
for col in powerbi.select_dtypes(include="number").columns:
    powerbi[col] = powerbi[col].round(2)
powerbi.to_csv("data/powerbi_player_level.csv", index=False)
save("powerbi_rows", int(len(powerbi)))

# run the SQL file in DuckDB
import duckdb
sql_text = Path("queries.sql").read_text()
# note to self: strip comment lines first, comments have semicolons in them
# and splitting on ; broke everything the first time
code_lines = [ln for ln in sql_text.splitlines() if not ln.strip().startswith("--")]
statements = [s.strip() for s in "\n".join(code_lines).split(";") if s.strip()]
con = duckdb.connect()
for i, stmt in enumerate(statements, start=1):
    con.execute(stmt).fetchdf().to_csv(f"results/sql_q{i}.csv", index=False)
save("sql_queries_executed", len(statements))
print(f"sql done, {len(statements)} queries ran ok")

# charts
plt.rcParams.update({"figure.dpi": 140, "axes.titlesize": 11, "axes.labelsize": 9})

fig, ax1 = plt.subplots(figsize=(8, 4))
ax1.bar(monthly.month, monthly.monthly_active_players, color="#4C78A8", alpha=0.75,
        label="Monthly active players")
ax1.set_ylabel("Monthly active players"); ax1.tick_params(axis="x", rotation=45)
ax2 = ax1.twinx()
ax2.plot(monthly.month, monthly.ngr_proxy_eur / 1e6, color="#E45756", marker="o",
         label="NGR proxy (EUR m)")
ax2.set_ylabel("NGR proxy (EUR m)")
ax1.set_title("Monthly actives and NGR proxy (synthetic data)")
fig.tight_layout(); fig.savefig("charts/01_monthly_actives_ngr.png"); plt.close(fig)

deciles = pd.qcut(active.total_ngr.rank(method="first"), 10, labels=False)
decile_share = active.groupby(deciles).total_ngr.sum()
decile_share = 100 * decile_share / decile_share.sum()
fig, ax = plt.subplots(figsize=(8, 4))
ax.bar([f"D{i+1}" for i in decile_share.index], decile_share, color="#4C78A8")
ax.set_xlabel("Player decile by NGR, D10 = top players")
ax.set_ylabel("% of total NGR proxy")
ax.set_title("Most revenue comes from the top decile")
for i, v in enumerate(decile_share):
    ax.text(i, v + 0.6, f"{v:.1f}%", ha="center", fontsize=8)
fig.tight_layout(); fig.savefig("charts/02_value_concentration_deciles.png"); plt.close(fig)

seg_plot = seg[seg.segment != "Never Active"].sort_values("pct_ngr")
fig, ax = plt.subplots(figsize=(8, 4.2))
y = np.arange(len(seg_plot))
ax.barh(y - 0.2, seg_plot.pct_players, height=0.4, label="% of registered players", color="#BAB0AC")
ax.barh(y + 0.2, seg_plot.pct_ngr, height=0.4, label="% of NGR proxy", color="#4C78A8")
ax.set_yticks(y, seg_plot.segment); ax.set_xlabel("% share"); ax.legend()
ax.set_title("Segments: % of players vs % of revenue")
fig.tight_layout(); fig.savefig("charts/03_rfm_segments.png"); plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 4))
x = np.arange(len(backtest))
ax.bar(x - 0.2, backtest.precision, width=0.4, label="Precision", color="#54A24B")
ax.bar(x + 0.2, backtest.recall, width=0.4, label="Recall", color="#E45756")
ax.set_xticks(x, [r.replace(" (", "\n(") for r in backtest.rule], fontsize=7.5)
ax.set_ylabel("Score vs planted label"); ax.set_ylim(0, 1); ax.legend()
ax.set_title("RG rules: precision vs recall")
fig.tight_layout(); fig.savefig("charts/04_risk_rule_precision_recall.png"); plt.close(fig)

ch_plot = channel.sort_values("mean_ltv_proxy")
fig, ax = plt.subplots(figsize=(8, 4))
y = np.arange(len(ch_plot))
ax.barh(y, ch_plot.mean_ltv_proxy, color="#4C78A8", label="Mean LTV proxy (EUR)")
ax.scatter(ch_plot.assumed_cac_eur_scenario, y, color="#E45756", zorder=5,
           label="Assumed CAC, scenario only (EUR)")
ax.set_yticks(y, ch_plot.acquisition_channel); ax.set_xlabel("EUR per registered player")
ax.legend(); ax.set_title("LTV by channel vs assumed CAC")
fig.tight_layout(); fig.savefig("charts/05_channel_ltv_vs_assumed_cac.png"); plt.close(fig)

# save the headline numbers, README quotes these
pd.DataFrame(sorted(numbers.items()), columns=["metric", "value"]) \
  .to_csv("results/headline_metrics.csv", index=False)
print(json.dumps(numbers, indent=2))
print("\nall done, check results/ and charts/")
