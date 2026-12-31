# Makes the fake player data for this project.
# 20,000 players, Jan-Dec 2025. Seed is fixed (42) so I get the same
# numbers every run, otherwise my README kept going out of date lol.
#
# Files it writes into data/:
#   players.csv               one row per player
#   player_month.csv          one row per player per active month
#   held_out_risky_labels.csv the planted risky label. Kept seperate on
#                             purpose - in real life you dont have this.
#                             analysis.py only uses it at the end to check
#                             if the rules would have caught anyone.
#
# Important bit I had to get my head around: high value != risky.
# Some big spenders are fine, some small depositors are in trouble.
# So player type (casual/regular/high_value) and risk are seperate things here.
# NGR is just turnover x assumed margin, a proxy, not real accounting NGR.
# Countries are a Malta/EU mix for illustration, real operators are licensed
# market by market.
#
# run: python generate_data.py

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
N_PLAYERS = 20000
YEAR = 2025
out_dir = Path(__file__).parent / "data"
out_dir.mkdir(parents=True, exist_ok=True)

rng = np.random.default_rng(SEED)


def pick(options, probs, size):
    # small helper, I kept typing this out
    return rng.choice(np.array(options, dtype=object), size=size, p=probs)


# basic player stuff first
countries = ["Malta", "Germany", "Italy", "Spain", "Netherlands",
             "Sweden", "Ireland", "Finland", "Other EU"]
country_p = [0.18, 0.18, 0.14, 0.12, 0.10, 0.08, 0.08, 0.06, 0.06]

age_bands = ["18-24", "25-34", "35-44", "45-54", "55+"]
age_p = [0.16, 0.34, 0.27, 0.15, 0.08]

channels = ["Organic", "Paid Search", "Affiliate", "Social", "Referral"]
channel_p = [0.30, 0.25, 0.25, 0.12, 0.08]

games = ["Slots", "Sportsbook", "Casino Table", "Poker", "Bingo"]
game_p = [0.45, 0.25, 0.15, 0.08, 0.07]
# rough house margin per game, only used for the NGR proxy
game_margin = {"Slots": 0.055, "Sportsbook": 0.065, "Casino Table": 0.030,
               "Poker": 0.045, "Bingo": 0.080}

player_type = pick(["casual", "regular", "high_value"], [0.70, 0.24, 0.06], N_PLAYERS)
country = pick(countries, country_p, N_PLAYERS)
age_band = pick(age_bands, age_p, N_PLAYERS)
channel = pick(channels, channel_p, N_PLAYERS)
preferred_game = pick(games, game_p, N_PLAYERS)

# registration dates spread Jul 2024 to Sep 2025 so most players have
# a few months of history. note to self: cohort query uses this
reg_month_offset = rng.choice(np.arange(-6, 10), size=N_PLAYERS,
                              p=np.array([4, 4, 5, 5, 6, 6, 10, 10, 10, 9, 8, 7, 6, 4, 3, 3]) / 100)
reg_dates = pd.to_datetime("2025-01-01") + pd.to_timedelta(reg_month_offset * 30 + rng.integers(0, 28, N_PLAYERS), unit="D")

# now the planted risky label.
# built from drivers I chose (young, slots, night play, loss chasing,
# affiliate) plus noise, so no rule can score 100%. that would be suspicious.
night_tendency = np.clip(rng.beta(2, 6, N_PLAYERS)  # most people play in daytime
                         + np.where(age_band == "18-24", 0.10, 0.0), 0, 0.95)
loss_chasing = np.clip(rng.beta(2, 5, N_PLAYERS), 0, 1)

logit = (
    -4.55
    + np.where(age_band == "18-24", 0.55, 0.0)
    + np.where(age_band == "25-34", 0.25, 0.0)
    + np.where(preferred_game == "Slots", 0.65, 0.0)
    + np.where(channel == "Affiliate", 0.35, 0.0)
    + np.where(channel == "Social", 0.20, 0.0)
    + 2.1 * night_tendency
    + 1.7 * loss_chasing
    + rng.normal(0, 0.55, N_PLAYERS)  # noise, real life is messy
)
risk_probability = 1 / (1 + np.exp(-logit))
risky_label = (rng.random(N_PLAYERS) < risk_probability).astype(int)

# RG tools: risky players less likely to set a limit themselves,
# more likely to self-exclude later. planted on purpose, analysis should find it.
deposit_limit_set = (rng.random(N_PLAYERS) <
                     np.where(risky_label == 1, 0.16, 0.34)).astype(int)
reality_check_optin = (rng.random(N_PLAYERS) <
                       np.where(risky_label == 1, 0.22, 0.41)).astype(int)
self_excluded_ever = (rng.random(N_PLAYERS) <
                      np.where(risky_label == 1, 0.14, 0.012)).astype(int)

players = pd.DataFrame({
    "player_id": [f"P{i:05d}" for i in range(1, N_PLAYERS + 1)],
    "country": country,
    "age_band": age_band,
    "acquisition_channel": channel,
    "preferred_game": preferred_game,
    "registration_date": reg_dates.strftime("%Y-%m-%d"),
    "deposit_limit_set": deposit_limit_set,
    "reality_check_optin": reality_check_optin,
    "self_excluded_ever": self_excluded_ever,
})
# hidden stuff stays in memory only, not saved to players.csv
hidden = pd.DataFrame({
    "player_type": player_type,
    "night_tendency": night_tendency,
    "loss_chasing": loss_chasing,
    "risky_label": risky_label,
    "reg_month": reg_dates.month + (reg_dates.year - YEAR) * 12,  # <=1 means pre-2025
})

# player-months. these base numbers are my guesses, tuned till the
# totals looked like a mid-size operator and not something silly
base_deposit = {"casual": 45, "regular": 240, "high_value": 1400}
base_active_p = {"casual": 0.55, "regular": 0.82, "high_value": 0.93}
base_sessions = {"casual": 5, "regular": 13, "high_value": 22}
base_session_min = {"casual": 32, "regular": 48, "high_value": 65}

rows = []
for idx in range(N_PLAYERS):
    p = players.iloc[idx]
    lat = hidden.iloc[idx]  # hidden traits for this player
    ptype, risky = lat["player_type"], int(lat["risky_label"])
    # per-player multiplier so two 'regular' players arent identical
    indiv = rng.lognormal(mean=0.0, sigma=0.55)
    # monthly chance of stopping for good. risky players burn out faster
    hazard = {"casual": 0.055, "regular": 0.028, "high_value": 0.014}[ptype]
    if risky:
        hazard *= 1.8
    stopped = False
    escalation = 1.0  # risky deposits creep up over time

    for month in range(1, 13):
        if month < max(1, int(lat["reg_month"])):
            continue
        if stopped:
            continue
        if rng.random() < hazard and month > max(1, int(lat["reg_month"])):
            stopped = True
            continue
        active_p = base_active_p[ptype] + (0.04 if risky else 0.0)
        if rng.random() > min(active_p, 0.98):
            continue  # just a quiet month

        if risky:
            escalation *= rng.normal(1.035, 0.06)
        deposits = base_deposit[ptype] * indiv * escalation * rng.lognormal(0, 0.45)
        deposits = float(np.clip(deposits, 5, 25000))
        # risky players deposit little and often, that was the idea anyway
        dep_count = max(1, int(rng.poisson(1.5 + deposits / 220
                                           + (1.2 if risky else 0)
                                           + 2.0 * lat["loss_chasing"])))
        # risky players withdraw less, they just re-deposit it
        wd_ratio = np.clip(rng.beta(2.2, 3.2) * (0.65 if risky else 1.0), 0, 1.4)
        withdrawals = deposits * wd_ratio
        # turnover = deposits x multiple, winnings get re-bet
        turnover_multiple = {"Slots": 9, "Sportsbook": 3.2, "Casino Table": 6,
                             "Poker": 5, "Bingo": 4}[p["preferred_game"]]
        bets = deposits * turnover_multiple * rng.lognormal(0, 0.35)
        margin = game_margin[p["preferred_game"]] * rng.normal(1.0, 0.35)
        ngr = bets * margin  # sometimes negative, player won big that month

        sessions = max(1, int(rng.poisson(base_sessions[ptype] * (1.20 if risky else 1.0))))
        avg_min = float(np.clip(rng.normal(base_session_min[ptype] * (1.25 if risky else 1.0), 18), 5, 300))
        night_share = float(np.clip(lat["night_tendency"] + rng.normal(0, 0.07)
                                    + (0.05 if risky else 0), 0, 1))
        failed_deposits = int(rng.poisson(0.18 + (0.55 if risky else 0)
                                          + 0.9 * lat["loss_chasing"]))
        limit_hits = int(rng.poisson(0.10 + (0.40 if risky else 0))) if p["deposit_limit_set"] else \
            int(rng.poisson(0.02 + (0.15 if risky else 0)))
        reality_checks = int(sessions * rng.uniform(0.3, 0.9)) if p["reality_check_optin"] else \
            int(sessions * rng.uniform(0.0, 0.15))
        bonus = deposits * float(np.clip(rng.normal(0.06, 0.05), 0, 0.35))

        rows.append({
            "player_id": p["player_id"],
            "month": f"{YEAR}-{month:02d}",
            "deposits_eur": round(deposits, 2),
            "deposit_count": dep_count,
            "withdrawals_eur": round(float(withdrawals), 2),
            "bets_eur": round(float(bets), 2),
            "bet_count": int(max(1, bets / rng.uniform(2, 18))),
            "net_gaming_revenue_eur": round(float(ngr), 2),
            "bonus_eur": round(float(bonus), 2),
            "sessions": sessions,
            "active_days": int(np.clip(rng.poisson(sessions * 0.75) + 1, 1, 31)),
            "avg_session_minutes": round(avg_min, 1),
            "night_sessions_share": round(night_share, 3),
            "failed_deposits": failed_deposits,
            "deposit_limit_hits": limit_hits,
            "reality_checks_shown": reality_checks,
        })

player_month = pd.DataFrame(rows).sort_values(["player_id", "month"]).reset_index(drop=True)

labels = pd.DataFrame({
    "player_id": players["player_id"],
    "risky_play_label": risky_label,
    "_note": "planted_label_do_not_use_as_feature",
})

players.to_csv(out_dir / "players.csv", index=False)
player_month.to_csv(out_dir / "player_month.csv", index=False)
labels.to_csv(out_dir / "held_out_risky_labels.csv", index=False)

print("done generating")
print(f"players: {len(players):,}  player-month rows: {len(player_month):,}")
print(f"risky label: {risky_label.mean():.2%} ({risky_label.sum():,} players)")
print(f"total deposits EUR {player_month['deposits_eur'].sum():,.0f} | "
      f"total NGR proxy EUR {player_month['net_gaming_revenue_eur'].sum():,.0f}")
print(f"wrote {out_dir}/players.csv, player_month.csv, held_out_risky_labels.csv")
