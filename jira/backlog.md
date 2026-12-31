# Jira backlog - taking this analysis into delivery

Ayush Ghosh. The analysis is done, this is how I would write it up as work
for a real team. `jira_import.csv` in this folder can be imported into Jira
(External System Import > CSV) - Summary, Issue Type, Priority, Story Points,
Description, Acceptance Criteria, Labels.

I tried to write stories like a BA would, with acceptance criteria a tester
could actually check. Estimates are story points, my guesses, a real team
would re-estimate in refinement.

## Epics

1. **Tiered responsible gaming intervention** - the main recommendation.
   2+ flags soft nudge, 3+ flags human review, 4+ priority. Back-test:
   human review queue 981 players, precision 30%, recall 24.6% (planted
   label, so optimistic - real thresholds need re-tuning on real data).
2. **Churn worklist for CRM** - ranked list, not auto-bonuses. Model AUC
   0.724, precision 0.463, so A/B test before spending.
3. **Player value dashboard (Power BI)** - spec in ../powerbi/, plus the
   Excel workbook as interim reporting.
4. **Data and definitions** - KPI sign-off, data quality checks. Boring,
   but if definitions arent agreed the dashboard just starts arguments.

## Sprint plan (my suggestion, 2 week sprints)

Sprint 1: KPI definitions signed off, flag calculation job (Jan-Sep style
rolling window), RG queue table + basic dashboard page. Goal: RG team can
see queue size daily.
Sprint 2: soft intervention in product (reality check + limit prompt),
human review workflow in CRM tool, audit log of interventions.
Sprint 3: churn worklist + A/B test setup, High Value At Risk list with
RG check gate before offers, channel reporting with median LTV.
Sprint 4: threshold tuning review with RG lead, fairness check by age band
and country, retro and next quarter backlog.

## Risks / dependencies I would flag in refinement

- No ground truth risky label in real life. Validate against self-exclusion,
  complaints, manual review outcomes. Each proxy is biased, say so.
- Legal/compliance review for RG interventions and any demographic features.
- CRM must not bonus human-review-flagged players. Needs a hard gate, not
  a guideline in a wiki page.
- Queue staffing: 981 cases at 25 min each is about 409 hours. If RG team
  cant staff that, threshold discussion happens before launch, not after.
