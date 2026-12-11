"""Extra DAX measures for the redesigned report pages (status badges, layer coordinates, window filters, decision reasoning)."""
import re
INRF = '"\\₹ #,0"'
BADGE = ('SWITCH ( {x}, "HEALTHY", UNICHAR ( 128994 ) & " HEALTHY", "NO_REPORTED_ISSUE", UNICHAR ( 128994 ) & " NO REPORTED ISSUE", '
         '"AT_RISK", UNICHAR ( 128992 ) & " AT RISK", "DEGRADED", UNICHAR ( 128992 ) & " DEGRADED", "CRITICAL", UNICHAR ( 128308 ) & " CRITICAL", '
         '"OK", UNICHAR ( 128994 ) & " OK", "ok", UNICHAR ( 128994 ) & " OK", "STALE", UNICHAR ( 128992 ) & " STALE", '
         '"FAILED", UNICHAR ( 128308 ) & " FAILED", "UNKNOWN", UNICHAR ( 9898 ) & " UNKNOWN", {x} )')


def badge(x):
    return BADGE.replace("{x}", x)


def LKF(n):
    """DAX text of a non-negative whole number in Indian (lakh/crore) grouping; n is a VAR name."""
    return (f'IF ( {n} >= 10000000, INT ( {n} / 10000000 ) & "," & FORMAT ( INT ( MOD ( {n}, 10000000 ) / 100000 ), "00" ) & "," & FORMAT ( INT ( MOD ( {n}, 100000 ) / 1000 ), "00" ) & "," & FORMAT ( MOD ( {n}, 1000 ), "000" ), '
            f'IF ( {n} >= 100000, INT ( {n} / 100000 ) & "," & FORMAT ( INT ( MOD ( {n}, 100000 ) / 1000 ), "00" ) & "," & FORMAT ( MOD ( {n}, 1000 ), "000" ), '
            f'IF ( {n} >= 1000, INT ( {n} / 1000 ) & "," & FORMAT ( MOD ( {n}, 1000 ), "000" ), {n} & "" ) ) )')


ONE_SVC = "HASONEVALUE ( pbi_dim_node[node_id] )"


REASON = """VAR best = [Best Option Cost INR]
VAR w = [Wait Cost INR]
VAR n_h = ROUND ( [Hourly Exposure INR], 0 )
VAR t_h = "₹ " & IF ( n_h >= 10000000, INT ( n_h / 10000000 ) & "," & FORMAT ( INT ( MOD ( n_h, 10000000 ) / 100000 ), "00" ) & "," & FORMAT ( INT ( MOD ( n_h, 100000 ) / 1000 ), "00" ) & "," & FORMAT ( MOD ( n_h, 1000 ), "000" ),
    IF ( n_h >= 100000, INT ( n_h / 100000 ) & "," & FORMAT ( INT ( MOD ( n_h, 100000 ) / 1000 ), "00" ) & "," & FORMAT ( MOD ( n_h, 1000 ), "000" ),
    IF ( n_h >= 1000, INT ( n_h / 1000 ) & "," & FORMAT ( MOD ( n_h, 1000 ), "000" ), n_h & "" ) ) )
VAR n_w = ROUND ( w, 0 )
VAR t_w = "₹ " & IF ( n_w >= 10000000, INT ( n_w / 10000000 ) & "," & FORMAT ( INT ( MOD ( n_w, 10000000 ) / 100000 ), "00" ) & "," & FORMAT ( INT ( MOD ( n_w, 100000 ) / 1000 ), "00" ) & "," & FORMAT ( MOD ( n_w, 1000 ), "000" ),
    IF ( n_w >= 100000, INT ( n_w / 100000 ) & "," & FORMAT ( INT ( MOD ( n_w, 100000 ) / 1000 ), "00" ) & "," & FORMAT ( MOD ( n_w, 1000 ), "000" ),
    IF ( n_w >= 1000, INT ( n_w / 1000 ) & "," & FORMAT ( MOD ( n_w, 1000 ), "000" ), n_w & "" ) ) )
VAR n_b = ROUND ( IF ( ISBLANK ( best ), 0, best ), 0 )
VAR t_b = "₹ " & IF ( n_b >= 10000000, INT ( n_b / 10000000 ) & "," & FORMAT ( INT ( MOD ( n_b, 10000000 ) / 100000 ), "00" ) & "," & FORMAT ( INT ( MOD ( n_b, 100000 ) / 1000 ), "00" ) & "," & FORMAT ( MOD ( n_b, 1000 ), "000" ),
    IF ( n_b >= 100000, INT ( n_b / 100000 ) & "," & FORMAT ( INT ( MOD ( n_b, 100000 ) / 1000 ), "00" ) & "," & FORMAT ( MOD ( n_b, 1000 ), "000" ),
    IF ( n_b >= 1000, INT ( n_b / 1000 ) & "," & FORMAT ( MOD ( n_b, 1000 ), "000" ), n_b & "" ) ) )
VAR n_s = ROUND ( ABS ( w - best ), 0 )
VAR t_s = "₹ " & IF ( n_s >= 10000000, INT ( n_s / 10000000 ) & "," & FORMAT ( INT ( MOD ( n_s, 10000000 ) / 100000 ), "00" ) & "," & FORMAT ( INT ( MOD ( n_s, 100000 ) / 1000 ), "00" ) & "," & FORMAT ( MOD ( n_s, 1000 ), "000" ),
    IF ( n_s >= 100000, INT ( n_s / 100000 ) & "," & FORMAT ( INT ( MOD ( n_s, 100000 ) / 1000 ), "00" ) & "," & FORMAT ( MOD ( n_s, 1000 ), "000" ),
    IF ( n_s >= 1000, INT ( n_s / 1000 ) & "," & FORMAT ( MOD ( n_s, 1000 ), "000" ), n_s & "" ) ) )
RETURN IF ( NOT HASONEVALUE ( pbi_dim_node[node_id] ), "Pick one service on the left to compare its options.",
    IF ( COUNTROWS ( pbi_cf_options ) = 0, "No mitigation model is configured for this service in config/assumptions.yaml, so no alternative is compared. Cost of waiting is a scenario estimate of " & t_w & ".",
    IF ( ISBLANK ( best ), "No feasible, safety-approved alternative is configured for this service, so waiting is the only modelled option (scenario estimate " & t_w & ").",
        "Waiting " & FORMAT ( [Outage Hours Value], "0.0" ) & " h at " & t_h & "/h costs " & t_w & ". Best fallback (" & [Best Option Name] & ") costs " & t_b
        & IF ( best < w, ", saving " & t_s & "; it pays off beyond " & FORMAT ( [Best Break-even Hours], "0.00" ) & " h of outage.",
               ", so waiting is cheaper by " & t_s & IF ( ISBLANK ( [Best Break-even Hours] ), "; at zero hourly exposure there is nothing to save, so no fallback can pay off.", "; a fallback only pays off beyond " & FORMAT ( [Best Break-even Hours], "0.00" ) & " h." ) )
        & " Scenario estimate from your assumptions; never executed automatically." ) ) )"""


def add_measures(M):
    M["pbi_node_state"] += [
        ("Node Count", "COUNTROWS ( pbi_node_state )", "0", None),
        ("Severity Rank", "MAX ( pbi_node_state[state_rank] )", "0", None),
        ("Nodes Affected", 'CALCULATE ( COUNTROWS ( pbi_node_state ), NOT pbi_node_state[state] IN { "HEALTHY", "NO_REPORTED_ISSUE" } ) + 0', "0", None),
        ("Max Depth", "MAX ( pbi_node_state[depth] )", "0", None),
        ("Node Badge", badge("SELECTEDVALUE ( pbi_node_state[state] )"), None, None),
        ("Layer X", 'SWITCH ( SELECTEDVALUE ( pbi_node_state[node_type] ), "component", 1, "node", 2, "service", 3, "client", 4 )', "0", None),
        ("Layer Y", """VAR t = SELECTEDVALUE ( pbi_node_state[node_type] )
VAR n = SELECTEDVALUE ( pbi_node_state[node_name] )
RETURN IF ( ISBLANK ( t ), BLANK (), COUNTROWS ( FILTER ( ALL ( pbi_node_state[node_type], pbi_node_state[node_name] ), pbi_node_state[node_type] = t && pbi_node_state[node_name] <= n ) ) )""", "0", None)]
    M["pbi_blast"] = [("Clients Exposed", "COUNTROWS ( pbi_blast ) + 0", "0", None),
                      ("Client Badge", badge("SELECTEDVALUE ( pbi_blast[state] )"), None, None)]
    M["pbi_vendor_mttr"] += [("MTTR Card", 'IF ( HASONEVALUE ( pbi_vendor_mttr[vendor_id] ), IF ( ISBLANK ( MAX ( pbi_vendor_mttr[mttr_median_hours] ) ), "n/a (no resolved incidents)", FORMAT ( MAX ( pbi_vendor_mttr[mttr_median_hours] ), "0.00" ) & " h" ), "Select one vendor" )', None, None), ("History Days", "MAX ( pbi_vendor_mttr[history_days] )", "0", None)]
    M["pbi_vendor_live"] += [
        ("Selected Vendor", 'SELECTEDVALUE ( pbi_vendor_live[vendor_name], "All vendors" )', None, None),
        ("Vendor Status Badge", 'IF ( HASONEVALUE ( pbi_vendor_live[vendor_id] ), ' + badge("SELECTEDVALUE ( pbi_vendor_live[live_state] )") + ', "Select one vendor" )', None, None)]
    M["pbi_fact_incident"] += [
        ("Incidents in Window", "VAR cutoff = TODAY () - [Trend Window Value]\nRETURN CALCULATE ( COUNTROWS ( pbi_fact_incident ), pbi_fact_incident[start_date_key] >= cutoff ) + 0", "0", None),
        ("Incidents Trend (Window)", "VAR cutoff = TODAY () - [Trend Window Value]\nVAR d = MAX ( pbi_dim_date[date_key] )\nRETURN IF ( d >= cutoff && d <= TODAY (), [Incidents] )", "0", None)]
    M["pbi_fact_kev"] += [
        ("KEV CVSS Unknown", "CALCULATE ( COUNTROWS ( pbi_fact_kev ), ISBLANK ( pbi_fact_kev[cvss_score] ) ) + 0", "0", None),
        ("CVSS Avg", "AVERAGE ( pbi_fact_kev[cvss_score] )", "0.0", None),
        ("EPSS Pctl Avg", "AVERAGE ( pbi_fact_kev[epss_percentile] )", "0.000", None)]
    M["pbi_sla"] += [
        ("SLA Rows", "COUNTROWS ( pbi_sla ) + 0", "0", None),
        ("SLA OK Rows", 'CALCULATE ( COUNTROWS ( pbi_sla ), pbi_sla[status] = "OK" ) + 0', "0", None),
        ("SLA Potentially Eligible", 'CALCULATE ( COUNTROWS ( pbi_sla ), LEFT ( pbi_sla[eligibility], 11 ) = "POTENTIALLY" ) + 0', "0", None)]
    M["pbi_ingest_runs"] += [
        ("Runs OK", 'CALCULATE ( COUNTROWS ( pbi_ingest_runs ), pbi_ingest_runs[status] = "ok" ) + 0', "0", None),
        ("Runs Failed", 'CALCULATE ( COUNTROWS ( pbi_ingest_runs ), pbi_ingest_runs[status] <> "ok" ) + 0', "0", None)]
    M["pbi_source_health"] = [
        ("Source Badge", badge("SELECTEDVALUE ( pbi_source_health[health] )"), None, None),
        ("Minutes Since Success", "MAX ( pbi_source_health[minutes_since_success] )", "0", None),
        ("Sources Listed", "COUNTROWS ( pbi_source_health ) + 0", "0", None)]
    M["pbi_cf_options"] += [
        ("Best Option Cost INR", "IF ( HASONEVALUE ( pbi_dim_node[node_id] ), MINX ( VALUES ( pbi_cf_options[option_id] ), [Option Cost INR] ) )", "\\₹ #,0", None),
        ("Best Option Saving INR", "IF ( ISBLANK ( [Best Option Cost INR] ), BLANK (), [Wait Cost INR] - [Best Option Cost INR] )", "\\₹ #,0", None),
        ("Best Break-even Hours", "IF ( ISBLANK ( [Best Option Cost INR] ), BLANK (), MINX ( TOPN ( 1, VALUES ( pbi_cf_options[name] ), IF ( ISBLANK ( [Option Cost INR] ), 1E+15, [Option Cost INR] ), ASC ), [Break-even Hours] ) )", "0.00", None),
        ("Best Option Name", "IF ( ISBLANK ( [Best Option Cost INR] ), BLANK (), CONCATENATEX ( TOPN ( 1, VALUES ( pbi_cf_options[name] ), IF ( ISBLANK ( [Option Cost INR] ), 1E+15, [Option Cost INR] ), ASC ), pbi_cf_options[name], \"\" ) )", None, None),
        ("Wait Cost Chart", "IF ( ISEMPTY ( pbi_cf_options ), BLANK (), [Wait Cost INR] )", "\\₹ #,0", None),
        ("Best Cost Card", f'''VAR best = [Best Option Cost INR]
VAR n = ROUND ( IF ( ISBLANK ( best ), 0, best ), 0 )
RETURN IF ( NOT {ONE_SVC}, "Select a service", IF ( COUNTROWS ( pbi_cf_options ) = 0, "Not configured", IF ( ISBLANK ( best ), "No approved option", "₹ " & {LKF("n")} ) ) )''', None, None),
        ("Saving Card", f'''VAR sv = [Best Option Saving INR]
VAR n = ROUND ( IF ( ISBLANK ( sv ), 0, ABS ( sv ) ), 0 )
RETURN IF ( NOT {ONE_SVC}, "Select a service", IF ( COUNTROWS ( pbi_cf_options ) = 0, "Not configured", IF ( ISBLANK ( sv ), "N/A", IF ( sv < 0, "- ", "" ) & "₹ " & {LKF("n")} ) ) )''', None, None),
        ("Break-even Card", '''VAR be = [Best Break-even Hours]
RETURN IF ( NOT HASONEVALUE ( pbi_dim_node[node_id] ), "Select a service", IF ( ISBLANK ( be ), "N/A", FORMAT ( be, "0.00" ) & " h" ) )''', None, None),
        ("Wait Cost Card", f'''VAR n = ROUND ( [Wait Cost INR], 0 )
RETURN "₹ " & {LKF("n")}''', None, None),
        ("Decision Label 2", '''VAR best = [Best Option Cost INR]
RETURN IF ( NOT HASONEVALUE ( pbi_dim_node[node_id] ), "Select one service",
    IF ( COUNTROWS ( pbi_cf_options ) = 0, "No mitigation model configured for this service",
    IF ( ISBLANK ( best ), "No feasible approved alternative configured; waiting is the only modelled option",
    IF ( best >= [Wait Cost INR], "Waiting is cheaper than the modelled alternatives", "Fallback beats waiting" ) ) ) )''', None, None),
        ("Decision Reason", REASON, None, None)]

    M["pbi_kpi"] += [
        ("Engine Age Min", "DATEDIFF ( MAX ( pbi_kpi[last_engine_at] ), MAX ( pbi_kpi[queried_at] ), MINUTE )", "0", None),
        ("Next Ingest At", "MAX ( pbi_kpi[last_ingest_at] ) + 15 / 1440", "hh:nn", None),
        ("Tile Status", """VAR st = [Live Status]
RETURN SWITCH ( st, "LIVE", UNICHAR ( 128994 ), "DEGRADED", UNICHAR ( 128992 ), "STALE", UNICHAR ( 128992 ), "OFFLINE", UNICHAR ( 128308 ), UNICHAR ( 9898 ) ) & " " & st""", None, None),
        ("Tile Last Ingest", 'FORMAT ( [Last Ingest], "dd mmm hh:nn" )', None, None),
        ("Tile Data Age", 'IF ( ISBLANK ( [Data Age Min] ), "unknown", [Data Age Min] & " min old" )', None, None),
        ("Tile Engine", 'FORMAT ( [Last Engine Run], "dd mmm hh:nn" )', None, None),
        ("Tile Queried", 'FORMAT ( [Queried At], "hh:nn:ss" )', None, None),
        ("Tile Sources", '[Sources Healthy Label]', None, None),
        ("Tile Intervals", '"15 min / 1 min"', None, None),
        ("Tile Next Ingest", 'IF ( [Next Ingest At] < [Queried At], "overdue (was " & FORMAT ( [Next Ingest At], "hh:nn" ) & ")", FORMAT ( [Next Ingest At], "hh:nn" ) )', None, None),
        ("Sources Not OK", "[Sources Total] - [Sources OK]", "0", None),
        ("Data Age Min", "DATEDIFF ( MAX ( pbi_kpi[last_ingest_at] ), MAX ( pbi_kpi[queried_at] ), MINUTE )", "0", None),
        ("Live Status", """VAR age = [Data Age Min]
RETURN IF ( ISBLANK ( age ), "UNKNOWN", IF ( age > 180, "OFFLINE", IF ( age > 45 || [Engine Age Min] > 45, "STALE", IF ( [Sources OK] < [Sources Total], "DEGRADED", "LIVE" ) ) ) )""", None, None),
        ("Status Strip", """VAR st = [Live Status]
VAR dot = SWITCH ( st, "LIVE", UNICHAR ( 128994 ), "DEGRADED", UNICHAR ( 128992 ), "STALE", UNICHAR ( 128992 ), "OFFLINE", UNICHAR ( 128308 ), UNICHAR ( 9898 ) )
RETURN dot & " " & st & "  |  Last ingestion " & FORMAT ( [Last Ingest], "dd mmm hh:nn" ) & " IST (" & [Data Age Min] & " min ago)  |  Engine " & FORMAT ( [Last Engine Run], "hh:nn" )
    & "  |  Queried " & FORMAT ( [Queried At], "hh:nn:ss" ) & "  |  Sources " & [Sources Healthy Label] & " healthy  |  Ingest every 15 min, page refresh 1 min, next ingest ~" & FORMAT ( [Last Ingest] + 15 / 1440, "hh:nn" )""", None, None)]
    M["pbi_blast"] += [("Client Impact Message", 'IF ( COUNTROWS ( pbi_blast ) = 0, "No configured (hypothetical) client projects are currently identified as impacted.", COUNTROWS ( pbi_blast ) & " configured (hypothetical) client project(s) identified as impacted: " & CONCATENATEX ( pbi_blast, pbi_blast[client_name], ", " ) )', None, None)]
    M["pbi_node_state"] += [("Disruption Status", 'IF ( [Nodes Affected] = 0, "No active disruption in the modelled stack", [Nodes Affected] & " node(s) affected, deepest level " & [Max Depth] )', None, None)]
    M["pbi_sla"] += [("Credit Card", f'''VAR n = ROUND ( [Estimated Credit INR], 0 )
RETURN IF ( [SLA OK Rows] = 0, "No rows evaluated", "₹ " & {LKF("n")} & " on " & [SLA OK Rows] & " evaluated row(s)" )''', None, None),
        ("Coverage Card", 'FORMAT ( DIVIDE ( [SLA OK Rows], [SLA Rows], 0 ), "0%" ) & " evaluated (" & [SLA OK Rows] & " of " & [SLA Rows] & " rows)"', None, None)]
    M["pbi_sla"] += [("SLA Credit Note", '"Unknown, not zero (" & [SLA Rows Unknown] & "/" & [SLA Rows] & " rows)"', None, None)]
    M["pbi_source_health"] += [("Error Status", 'VAR n = CALCULATE ( COUNTROWS ( pbi_source_health ), NOT ISBLANK ( pbi_source_health[last_error] ) ) + 0\nRETURN IF ( n = 0, "No current source errors reported.", n & " source(s) report an error" )', None, None)]
    M["pbi_cf_options"] += [
        ("Exposure Setting", "[Hourly Exposure Value]", "\\₹ #,0", None),
        ("Fraction Setting", 'FORMAT ( [Affected Fraction Value], "0%" )', None, None),
        ("Outage Setting", 'FORMAT ( [Outage Hours Value], "0.0" ) & " h"', None, None)]

CALC_COLS = {
    "pbi_node_state": [("Layer", 'SWITCH ( pbi_node_state[node_type], "component", "1 Vendor components", "node", "2 Shared infrastructure", "service", "3 Business services", "client", "4 Configured client projects", pbi_node_state[node_type] )', "string")],
    "pbi_fact_kev": [("EPSS Band", 'IF ( ISBLANK ( pbi_fact_kev[epss_percentile] ), "4 Unknown", IF ( pbi_fact_kev[epss_percentile] >= 0.9, "1 Top 10% (>= 0.90)", IF ( pbi_fact_kev[epss_percentile] >= 0.5, "2 0.50 - 0.90", "3 Below 0.50" ) ) )', "string"), ("CVSS Band", 'IF ( ISBLANK ( pbi_fact_kev[cvss_severity] ), "Unknown", UPPER ( pbi_fact_kev[cvss_severity] ) )', "string")],
    "pbi_sla": [("Eligibility Short", 'IF ( ISBLANK ( pbi_sla[eligibility] ), "Unknown", IF ( LEFT ( pbi_sla[eligibility], 11 ) = "POTENTIALLY", "Potentially eligible", IF ( LEFT ( pbi_sla[eligibility], 3 ) = "NOT", "Not eligible", "Unknown" ) ) )', "string"),
                ("Eligibility Display", 'IF ( ISBLANK ( pbi_sla[eligibility] ), "Unknown / insufficient data", pbi_sla[eligibility] )', "string")],
}

M_EDGE_STATE = badge("LOOKUPVALUE ( pbi_node_state[state], pbi_node_state[node_id], SELECTEDVALUE ( 'Dependency Edges'[Depends On Id] ) )")
EDGE_MEASURES = [("Dependency State", M_EDGE_STATE)]
