# DAX measures

For the table loaded from data/powerbi_player_level.csv, call it `Players`.
Monthly ones need the player_month table loaded too, call it `PlayerMonth`.
I wrote these to match the definitions in results/kpi_specification.csv.
Check the churn one carefully, denominator is Jan-Sep actives only, not
everyone. That mistake is easy to make.

```dax
Registered Players = COUNTROWS ( Players )

Ever Active Players =
CALCULATE ( COUNTROWS ( Players ), Players[active_months] > 0 )

Total NGR Proxy = SUM ( Players[total_ngr] )

NGR per Active Player =
DIVIDE ( [Total NGR Proxy], [Ever Active Players] )

Mean LTV Proxy = AVERAGE ( Players[ltv_proxy_eur] )

Median LTV Proxy = MEDIAN ( Players[ltv_proxy_eur] )
// show both. mean 816 vs median 124.50, big difference

Deposit Limit Uptake =
DIVIDE (
    CALCULATE ( COUNTROWS ( Players ), Players[deposit_limit_set] = 1 ),
    [Registered Players]
)

Self Exclusion Rate =
DIVIDE (
    CALCULATE ( COUNTROWS ( Players ), Players[self_excluded_ever] = 1 ),
    [Registered Players]
)

Soft Intervention Queue =
CALCULATE ( COUNTROWS ( Players ), Players[soft_intervention_flag] = 1 )
// 2+ flags, in-product nudge tier

Human Review Queue =
CALCULATE ( COUNTROWS ( Players ), Players[human_review_flag] = 1 )
// 3+ flags, should be 981

Priority Queue =
CALCULATE ( COUNTROWS ( Players ), Players[risk_flag_count] >= 4 )

Avg Risk Flags = AVERAGE ( Players[risk_flag_count] )

Churn Rate =
DIVIDE (
    CALCULATE ( COUNTROWS ( Players ), Players[churned_oct_dec] = 1 ),
    CALCULATE ( COUNTROWS ( Players ), NOT ISBLANK ( Players[churned_oct_dec] ) )
)
// churned_oct_dec is blank for players not active Jan-Sep, so denominator
// is Jan-Sep actives only. Expected 31.7%

Champions Share of NGR =
DIVIDE (
    CALCULATE ( [Total NGR Proxy], Players[segment] = "Champions" ),
    [Total NGR Proxy]
)
// expected about 67.1%

High Value At Risk Players =
CALCULATE ( COUNTROWS ( Players ), Players[segment] = "High Value At Risk" )
// 451, check RG flags before any retention offer to these

Monthly Active Players =
DISTINCTCOUNT ( PlayerMonth[player_id] )
// use with month on axis, from player_month.csv

Monthly NGR Proxy = SUM ( PlayerMonth[net_gaming_revenue_eur] )

Limit Hit Rate =
DIVIDE (
    CALCULATE (
        DISTINCTCOUNT ( PlayerMonth[player_id] ),
        PlayerMonth[deposit_limit_hits] >= 1
    ),
    [Monthly Active Players]
)
```

Sanity checks after loading: Registered = 20,000, Human Review Queue = 981,
Churn Rate = 31.7%, Champions Share of NGR = 67.1%. If those dont match,
a filter or relationship is wrong somewhere.
