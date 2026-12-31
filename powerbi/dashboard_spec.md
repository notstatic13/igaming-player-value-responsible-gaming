# Power BI dashboard spec

Ayush Ghosh. This is the spec for the dashboard I would build from this
project. I have not faked a .pbix file, the dataset and DAX are here so
anyone (including future me) can build it in Power BI Desktop in an hour or so.

Dataset: `../data/powerbi_player_level.csv` - one row per player, 20,000 rows.
Segment, RFM scores, LTV proxy, flag counts, churn flag. The planted risky
label is deliberately NOT in this file. If a dashboard needs the answer key
to look good, its cheating.

For monthly trend pages, also load `../data/player_month.csv` and join on
player_id (one to many, players -> player_month). I would make a small date
table for month instead of using the text month column directly. TODO.

## Page 1 - Overview

For a manager who has 30 seconds.
Cards: registered players, ever active, total NGR proxy, NGR per active,
top 10% NGR share.
Line chart: monthly actives and NGR proxy (from player_month).
Slicers: country, channel, preferred game.
Note on the page itself: synthetic data, NGR is a proxy. Put it in the
subtitle so nobody screenshots the cards without context.

## Page 2 - Player value

Bar: segment share of players vs share of NGR (Champions 13% / 67% is the story).
Table: channel with mean AND median LTV proxy side by side. Mean alone is
misleading, I learned that in this project.
Table: High Value At Risk players (451) - player_id, recency, LTV proxy,
risk_flag_count. RG flag column must be visible before anyone sends offers.
Slicers: segment, channel.

## Page 3 - Retention

Cards: churn rate (31.7%), players active Jan-Sep.
Matrix: segment x recency_months, count of players.
Bar: churn rate by segment.
Small text box: model ROC-AUC 0.724, precision 0.463. Good enough to rank a
worklist, not good enough for automatic bonuses. Half the flagged players
would have stayed anyway.

## Page 4 - Responsible gaming

Cards: deposit limit uptake, soft intervention queue (2+ flags),
human review queue (3+ flags, 981 players), self-exclusion rate.
Bar: flag count distribution (0 to 7).
Table: queue sizes by channel and game, so RG team can see where load comes from.
Important rule for this page: show queues and rates, never a per-player
"risky" verdict from a score. A human reviews, the dashboard just sizes
the work. Also no bonus/CRM visuals on this page, keep it seperate.

## Refresh / honesty notes

- Data is synthetic and static, refresh is just re-running analysis.py and
  reloading the csv.
- LTV and CAC are assumptions, label them on visuals ("assumed CAC").
- If this was real: row level security so only RG team sees player-level
  RG table, GDPR check, and definitions signed off with RG + CRM leads.
  Thats the BA part nobody puts in portfolio projects lol.
