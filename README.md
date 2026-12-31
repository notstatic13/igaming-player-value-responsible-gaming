# iGaming player value + responsible gaming

Ayush Ghosh, Business Analyst Intern based in Malta. This is a portfolio project I made to practise the kind of analysis iGaming companies in Malta actually do - player value, churn, and responsible gaming flags.

Quick note before anything else: the data is synthetic. I generated 20,000 fake players myself (seed 42, so anyone can reproduce it). Real player data is obviously not something I can get, and I don't want to pretend these numbers are market facts. What I wanted to show is the method.

Tools: SQL with DuckDB, Python (pandas, scikit-learn, matplotlib), Excel workbook, Power BI dashboard spec with DAX, and a Jira backlog for how I'd take this into delivery. BA work is not just the analysis bit.

## Why I picked this

Malta has a lot of iGaming companies, so I kept seeing the same two questions in job posts. Which players are actually worth money? And how do you spot risky play early without flagging half your player base?

Those two pull in opposite directions a bit. Your best players and your riskiest players overlap, but they're not the same people. That part interested me. A big spender can be totally fine. Someone depositing small amounts at 3am every night, chasing losses, might not be.

## The data

- 20,000 players, Jan to Dec 2025, about 100k player-month rows
- channels: organic, paid search, affiliate, social, referral
- games: slots, sportsbook, casino table, poker, bingo
- deposits came to roughly €31.9m, NGR proxy €11.7m (proxy = turnover x assumed margin, it's not real accounting NGR, I just needed something consistent)
- I planted a "risky play" label in about 6.6% of players and kept it in a separate file. The analysis never uses it as a feature, only at the end to check if my rules would have caught those players. That's the whole point of the back-test.

Monthly actives averaged around 8,400.

![Monthly actives](charts/01_monthly_actives_ngr.png)

## What I found

### Revenue depends on very few players

This was the biggest thing. Top 1% of players = 25.7% of NGR proxy. Top 10% = 72.1%.

I did an RFM segmentation (recency, frequency, monetary, scored 1-5). The Champions group is 2,626 players, 13% of everyone, and they make 67.1% of the money. On the other side there are 3,308 dormant players worth 1.5% combined. Spending premium CRM budget on them makes no sense.

There's also a group I called High Value At Risk - only 451 players but 6% of NGR, and they've started going quiet. If I worked at an operator that's the list I'd want. But carefully, check RG flags before sending them bonus offers. That felt important to write down.

Mean LTV proxy was €816, median was €124.50. If someone asks "what's a player worth" and you only give the mean, you're misleading them. I learned that one properly here.

![Concentration](charts/02_value_concentration_deciles.png)
![Segments](charts/03_rfm_segments.png)

### Channels don't differ as much as I expected

Mean LTV by channel only ranged from €782 (affiliate) to €866 (paid search). So channel alone doesn't create better players in my data. What separates them is acquisition cost and the RG side - affiliate players had worse self-exclusion numbers.

My CAC figures (€50 organic up to €350 affiliate) are assumptions, I made them up as a scenario, they're labelled that way in the code. With real CAC you'd redo this part. My takeaway was just: don't scale affiliate spend because volume looks good, ask affiliates to report limit uptake and self-exclusion too.

Country differences were basically noise. I didn't plant a country effect, so I'm not going to invent a country strategy from noise. Saying "no signal here" is also an answer.

Slots were 45% of players but 64.5% of NGR. Part of that is how I generated the data (higher turnover for slots), so don't quote that share as real. The operational point stands though, slots is where most of the RG monitoring load will be.

![Channel LTV vs CAC](charts/05_channel_ltv_vs_assumed_cac.png)

### Churn

Defined churn as: active Jan-Sep, nothing Oct-Dec. That was 31.7% of players.

Logistic regression on Jan-Sep behaviour only (no leakage from the churn period, I was careful about that). ROC-AUC 0.724, precision 0.463, recall 0.726.

My read: good enough to rank a retention list, not good enough to auto-send bonuses. Half the people it flags would have stayed anyway. Use cheap interventions first and A/B test.

### Responsible gaming rules

I made 7 indicators you could actually observe: failed deposits, hitting deposit limits, night play share, long sessions, very frequent deposits, deposits escalating over time, and high net deposits with almost no withdrawals.

Then tested different thresholds against the planted label:

| Rule | Flagged | Precision | Recall |
|---|---:|---:|---:|
| 1+ flags | 9,923 | 0.101 | 0.839 |
| 2+ flags | 3,472 | 0.172 | 0.500 |
| 3+ flags | 981 | 0.300 | 0.246 |
| 4+ flags | 209 | 0.531 | 0.093 |

![Precision recall](charts/04_risk_rule_precision_recall.png)

One threshold doesn't work. 1+ catches most risky players but flags 9,923 people, 90% false positives. No team can review that.

What I'd actually recommend is tiers:
- 2+ flags: soft stuff in the product. Reality check, prompt to set a deposit limit, cooling-off info. Cheap if you're wrong, so low precision is ok.
- 3+ flags (or one severe trigger like 6+ failed deposits): human review. Around 1,000 cases, that's workable.
- 4+ flags: priority queue. Precision 53% but recall only 9%, so it's a fast lane, not a safety net.

Also, deposit limit uptake was 15.5% among risky players vs 34.4% among everyone else. The people who need limits most are least likely to set them on their own. So prompting at registration and at the first soft flag matters more than another banner nobody reads.

I also ran a model on the same features and it got AUC 0.966, which looks amazing and is basically cheating - the behaviour was generated from the label, so of course the model finds it. I kept it in as a comparison but I wouldn't use it as the trigger. Rules are explainable to a regulator and to the player. A model score isn't, really.

## KPIs I defined

Full list in results/kpi_specification.csv. The main ones: monthly active players, NGR proxy, NGR per active, deposit limit uptake, risk flag rate, intervention precision, churn rate, LTV proxy, top 10% NGR share. Writing definitions down sounds boring but it's where teams waste the most time arguing.

## Excel, Power BI and Jira

Analysis nobody opens is useless, so I also made the stakeholder versions:

- **Excel** - `excel/igaming_ba_workbook.xlsx`. KPI dashboard, segment and channel summaries, monthly KPIs, and an RG tier calculator where you pick a flag threshold (yellow cell) and it shows precision, recall and how many review hours that queue means. Formulas, not just pasted values, click around and check.
- **Power BI** - `powerbi/dashboard_spec.md` and `powerbi/dax_measures.md`. Dataset is data/powerbi_player_level.csv, one row per player, planted label deliberately not in it. I did not fake a .pbix, the spec and DAX are there to build it properly. Pages: overview, player value, retention, responsible gaming queues. The RG page should show queue sizes and rates, never a "this player is risky" verdict from a score.
- **Jira** - `jira/backlog.md` and `jira/jira_import.csv` (importable into Jira). Epics and stories with acceptance criteria for the tiered RG intervention, churn worklist and dashboard, plus a sprint plan. Writing the stories made me think about staffing and compliance gates, not just charts.

## Screenshots

So you don't have to download everything just to see what it looks like. Excel ones are real renders of my workbook. The Power BI and Jira ones are previews I built from my own spec and backlog - I don't have a live Power BI workspace or Jira board for this, and I'm not going to pretend otherwise. Numbers are the same synthetic ones from the analysis.

Excel KPI dashboard:

![Excel KPI dashboard](excel/excel_kpi_dashboard.png)

Excel RG tier calculator (pick a threshold, queue size and review hours update):

![Excel RG tier calculator](excel/excel_rg_calculator.png)

Power BI dashboard preview (mock from `powerbi/dashboard_spec.md`, not a live Power BI screenshot):

![Power BI dashboard preview](powerbi/dashboard_preview.png)

Jira backlog board preview (rendered from `jira/jira_import.csv`, not a live Jira screenshot):

![Jira backlog board preview](jira/board_preview.png)

## Limitations, honestly

- Synthetic data. Patterns were planted by me, so this validates method, not the market.
- Rule scores are optimistic because behaviour came from the label. Real life has no ground truth label, operators use proxies like self-exclusion and manual review, all biased in their own ways.
- NGR, LTV and CAC are proxies/assumptions. LTV = 2025 NGR plus a made-up uplift for December-active players (avg monthly NGR x 6 x 0.7).
- No causal claims. Everything here is descriptive or predictive. Interventions need A/B tests.
- Player-month grain, so no within-session detail. No affordability data, no cross-operator self-exclusion.
- RG flags should trigger support, not punishment. False positives cost real players something.

## Running it

```bash
pip install -r requirements.txt
python generate_data.py
python analysis.py
```

analysis.py runs the 9 SQL queries in queries.sql through DuckDB and saves outputs to results/, charts to charts/. Numbers in this README come from results/headline_metrics.csv.

## Files

```
generate_data.py   makes the synthetic data
queries.sql        9 DuckDB queries
analysis.py        segmentation, churn, RG back-test, charts
data/              players, player months, held-out labels, Power BI file
results/           metrics and SQL outputs
charts/            the 5 charts above
excel/             BA workbook with KPI dashboard + RG tier calculator
powerbi/           dashboard spec + DAX measures
jira/              backlog + jira_import.csv
excel/powerbi/jira folders also hold their screenshots
```

Feedback welcome, especially from people working in iGaming analytics in Malta. I'm still learning this stuff.
