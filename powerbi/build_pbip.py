"""Generate the SENTINEL Power BI project (PBIP: TMDL semantic model + PBIR report) from one spec.
DirectQuery to PostgreSQL (database 'sentinel', read-only role sentinel_report); 7 report pages; isometric SVG images via DAX
measures with data category ImageUrl. Re-run after changing the spec:  python powerbi/build_pbip.py
Desktop verification (open, credentials, auto page refresh) is an owner step - see docs/POWERBI.md."""
import json, shutil, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "SENTINEL"
SPEC = json.loads((HERE / "model_spec.json").read_text(encoding="utf-8"))
NS = uuid.UUID("6f1c2a52-6c55-4d6b-9b5a-5e1d8c0a7f11")
gid = lambda *k: str(uuid.uuid5(NS, "|".join(k)))
T = "\t"
SCH = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"

TYPES = {"bigint": "int64", "integer": "int64", "smallint": "int64", "numeric": "double", "text": "string", "boolean": "boolean",
         "date": "dateTime", "timestamp with time zone": "dateTime"}
FMT = {"date": "dd mmm yyyy", "timestamp with time zone": "dd mmm yyyy hh:nn"}

# ------------------------------------------------------------------ measures (table -> [(name, dax, format, category)])
img = lambda key_expr: f'LOOKUPVALUE ( pbi_assets[data_uri], pbi_assets[asset_key], {key_expr} )'
MEASURES = {
    "pbi_kpi": [
        ("Clients Impacted", "MAX ( pbi_kpi[clients_impacted] )", "0", None),
        ("Clients Total", "MAX ( pbi_kpi[clients_total] )", "0", None),
        ("Clients Impacted Label", 'FORMAT ( [Clients Impacted], "0" ) & " / " & FORMAT ( [Clients Total], "0" )', None, None),
        ("Services Impacted", "MAX ( pbi_kpi[services_impacted] )", "0", None),
        ("Active Incidents", "MAX ( pbi_kpi[active_incidents] )", "0", None),
        ("KEV Matches", "MAX ( pbi_kpi[kev_matches] )", "0", None),
        ("KEV Added 30d", "MAX ( pbi_kpi[kev_added_30d] )", "0", None),
        ("Sources OK", "MAX ( pbi_kpi[sources_ok] )", "0", None),
        ("Sources Total", "MAX ( pbi_kpi[sources_total] )", "0", None),
        ("Sources Healthy Label", 'FORMAT ( [Sources OK], "0" ) & " / " & FORMAT ( [Sources Total], "0" )', None, None),
        ("Last Ingest", "MAX ( pbi_kpi[last_ingest_at] )", "dd mmm hh:nn", None),
        ("Last Engine Run", "MAX ( pbi_kpi[last_engine_at] )", "dd mmm yyyy hh:nn", None),
        ("Queried At", "MAX ( pbi_kpi[queried_at] )", "hh:nn:ss", None),
    ] + [(f"Page Image {k}", img(f'"page_{k}"'), None, "ImageUrl") for k in
         ("command_center", "cloud_vendor", "digital_twin", "cyber_risk", "counterfactual", "sla_recovery", "data_reliability")],
    "pbi_vendor_live": [
        ("Vendor Live State", 'IF ( HASONEVALUE ( pbi_vendor_live[vendor_id] ), SELECTEDVALUE ( pbi_vendor_live[live_state] ), "Select one vendor" )', None, None),
        ("Provider Image", img('SELECTEDVALUE ( pbi_vendor_live[provider_asset_key], "risk_unknown" )'), None, "ImageUrl"),
        ("Risk Image", img('LOOKUPVALUE ( pbi_dim_state[risk_asset_key], pbi_dim_state[state], SELECTEDVALUE ( pbi_vendor_live[live_state], "UNKNOWN" ) )'), None, "ImageUrl"),
        ("Vendor Open Incidents", "SUM ( pbi_vendor_live[open_incidents] )", "0", None),
        ("Vendors Not Healthy", 'CALCULATE ( COUNTROWS ( pbi_vendor_live ), NOT pbi_vendor_live[live_state] IN { "HEALTHY", "NO_REPORTED_ISSUE" } ) + 0', "0", None),
    ],
    "pbi_vendor_mttr": [
        ("MTTR Median (h)", "MAX ( pbi_vendor_mttr[mttr_median_hours] )", "0.00", None),
        ("MTTR p90 (h)", "MAX ( pbi_vendor_mttr[mttr_p90_hours] )", "0.00", None),
        ("Incidents 30d", "SUM ( pbi_vendor_mttr[incidents_30d] )", "0", None),
    ],
    "pbi_fact_incident": [
        ("Incidents", "COUNTROWS ( pbi_fact_incident )", "0", None),
        ("Open Incidents", "CALCULATE ( COUNTROWS ( pbi_fact_incident ), pbi_fact_incident[is_open] = TRUE () ) + 0", "0", None),
        ("Quarantined Timings", 'CALCULATE ( COUNTROWS ( pbi_fact_incident ), LEFT ( pbi_fact_incident[duration_basis], 7 ) = "UNKNOWN" ) + 0', "0", None),
    ],
    "pbi_fact_kev": [
        ("KEV Rows", "COUNTROWS ( pbi_fact_kev )", "0", None),
        ("KEV Past CISA Due", 'CALCULATE ( COUNTROWS ( pbi_fact_kev ), pbi_fact_kev[clock_status] = "OVERDUE" ) + 0', "0", None),
        ("KEV Due 14d", 'CALCULATE ( COUNTROWS ( pbi_fact_kev ), pbi_fact_kev[clock_status] IN { "DUE_7D", "DUE_14D" } ) + 0', "0", None),
        ("KEV Known Ransomware", 'CALCULATE ( COUNTROWS ( pbi_fact_kev ), pbi_fact_kev[ransomware_use] = "Known" ) + 0', "0", None),
        ("Avg Impact Score", "AVERAGE ( pbi_fact_kev[impact_score] )", "0.0", None),
    ],
    "pbi_node_state": [
        ("Node Risk Image", img('SELECTEDVALUE ( pbi_node_state[risk_asset_key], "risk_unknown" )'), None, "ImageUrl"),
        ("Services Not OK", 'CALCULATE ( COUNTROWS ( pbi_node_state ), pbi_node_state[node_type] = "service", NOT pbi_node_state[state] IN { "HEALTHY", "NO_REPORTED_ISSUE" } ) + 0', "0", None),
        ("Twin Computed At", "MAX ( pbi_node_state[computed_at] )", "dd mmm yyyy hh:nn", None),
    ],
    "pbi_sla": [
        ("Estimated Credit INR", "SUM ( pbi_sla[credit_inr] )", "\\₹ #,0", None),
        ("SLA Rows Unknown", 'CALCULATE ( COUNTROWS ( pbi_sla ), pbi_sla[status] = "UNKNOWN" ) + 0', "0", None),
    ],
    "pbi_ingest_runs": [
        ("Runs 24h", "CALCULATE ( COUNTROWS ( pbi_ingest_runs ), pbi_ingest_runs[started_at] >= NOW () - 1 ) + 0", "0", None),
        ("Runs Not OK 24h", 'CALCULATE ( COUNTROWS ( pbi_ingest_runs ), pbi_ingest_runs[started_at] >= NOW () - 1, pbi_ingest_runs[status] <> "ok" ) + 0', "0", None),
        ("Avg Run Seconds", "AVERAGE ( pbi_ingest_runs[duration_s] )", "0", None),
    ],
    "pbi_cf_options": [
        ("Hourly Exposure INR", "[Hourly Exposure Value] * [Affected Fraction Value]", "\\₹ #,0", None),
        ("Wait Cost INR", "[Hourly Exposure INR] * [Outage Hours Value]", "\\₹ #,0", None),
        ("Switching Cost INR", '''VAR cur = SELECTEDVALUE ( pbi_cf_options[switching_currency] )
VAR rate = IF ( cur = "INR", 1, SELECTEDVALUE ( pbi_cf_options[switching_fx_rate] ) )
RETURN IF ( ISBLANK ( rate ), BLANK (), SELECTEDVALUE ( pbi_cf_options[switching_amount] ) * rate )''', "\\₹ #,0", None),
        ("Option Cost INR", '''VAR ok = SELECTEDVALUE ( pbi_cf_options[feasible] ) && SELECTEDVALUE ( pbi_cf_options[safety_ok] )
VAR act = SELECTEDVALUE ( pbi_cf_options[activation_hours] )
VAR res = SELECTEDVALUE ( pbi_cf_options[residual_fraction] )
VAR H = [Outage Hours Value]
VAR R = [Hourly Exposure INR]
VAR sw = [Switching Cost INR]
RETURN IF ( NOT ok || ISBLANK ( sw ), BLANK (), sw + R * ( MIN ( act, H ) + res * MAX ( H - act, 0 ) ) )''', "\\₹ #,0", None),
        ("Saving vs Wait INR", "IF ( ISBLANK ( [Option Cost INR] ), BLANK (), [Wait Cost INR] - [Option Cost INR] )", "\\₹ #,0", None),
        ("Break-even Hours", '''VAR ok = SELECTEDVALUE ( pbi_cf_options[feasible] ) && SELECTEDVALUE ( pbi_cf_options[safety_ok] )
VAR act = SELECTEDVALUE ( pbi_cf_options[activation_hours] )
VAR res = SELECTEDVALUE ( pbi_cf_options[residual_fraction] )
VAR R = [Hourly Exposure INR]
RETURN IF ( NOT ok || R <= 0 || res >= 1 || ISBLANK ( [Switching Cost INR] ), BLANK (), act + [Switching Cost INR] / ( R * ( 1 - res ) ) )''', "0.00", None),
        ("Option Rank", '''VAR me = [Option Cost INR]
VAR peers = ADDCOLUMNS ( CALCULATETABLE ( VALUES ( pbi_cf_options[option_id] ), ALLEXCEPT ( pbi_cf_options, pbi_cf_options[service_id] ) ),
    "@cost", VAR o = pbi_cf_options[option_id]
             RETURN CALCULATE ( [Option Cost INR], ALLEXCEPT ( pbi_cf_options, pbi_cf_options[service_id] ), pbi_cf_options[option_id] = o ) )
RETURN IF ( ISBLANK ( me ), BLANK (), COUNTROWS ( FILTER ( peers, NOT ISBLANK ( [@cost] ) && [@cost] < me ) ) + 1 )''', "0", None),
        ("Decision Label", '''VAR best = MINX ( VALUES ( pbi_cf_options[option_id] ), [Option Cost INR] )
RETURN IF ( NOT HASONEVALUE ( pbi_cf_options[service_id] ), "Select one service",
    IF ( ISBLANK ( best ) || best >= [Wait Cost INR], "Waiting is cheapest", "Fallback beats waiting" ) )''', None, None),
    ],
}
# what-if parameters: (table, min, max, step, default)
WHATIF = [("Hourly Exposure", 0, 500000, 5000, 250000), ("Affected Fraction", 0, 1, 0.05, 0.8), ("Outage Hours", 0, 24, 0.25, 3)]

RELS = [("pbi_fact_incident", "vendor_id", "pbi_dim_vendor", "vendor_id"), ("pbi_fact_incident", "start_date_key", "pbi_dim_date", "date_key"),
        ("pbi_vendor_live", "vendor_id", "pbi_dim_vendor", "vendor_id"), ("pbi_vendor_mttr", "vendor_id", "pbi_dim_vendor", "vendor_id"),
        ("pbi_fact_kev", "service_id", "pbi_dim_node", "node_id"), ("pbi_node_state", "node_id", "pbi_dim_node", "node_id"),
        ("pbi_blast", "client_id", "pbi_dim_node", "node_id"), ("pbi_decision_ranking", "service_id", "pbi_dim_node", "node_id"),
        ("pbi_cf_options", "service_id", "pbi_dim_node", "node_id"), ("pbi_ingest_runs", "run_date_key", "pbi_dim_date", "date_key"),
        ("pbi_sla", "vendor_id", "pbi_dim_vendor", "vendor_id")]


def q(name):
    return f"'{name}'" if not name.replace("_", "").isalnum() else name


def tmdl_table(view, cols):
    L = [f"table {view}", f"{T}lineageTag: {gid('t', view)}", ""]
    for name, dax, fmt, cat in MEASURES.get(view, []):
        if "\n" in dax:
            body = "\n".join(T * 3 + ln for ln in dax.splitlines())
            L.append(f"{T}measure {q(name)} = ```\n{body}\n{T*3}```")
        else:
            L.append(f"{T}measure {q(name)} = {dax}")
        if fmt:
            L.append(f"{T*2}formatString: {fmt}")
        if cat:
            L.append(f"{T*2}dataCategory: {cat}")
        L += [f"{T*2}lineageTag: {gid('m', view, name)}", ""]
    for c, t in cols:
        L += [f"{T}column {q(c)}", f"{T*2}dataType: {TYPES[t]}"]
        if t in FMT:
            L.append(f"{T*2}formatString: {FMT[t]}")
        if c == "data_uri":
            L.append(f"{T*2}dataCategory: ImageUrl")
        L += [f"{T*2}lineageTag: {gid('c', view, c)}", f"{T*2}summarizeBy: none", f"{T*2}sourceColumn: {c}", "",
              f"{T*2}annotation SummarizationSetBy = Automatic", ""]
    L += [f"{T}partition {view} = m", f"{T*2}mode: directQuery", f"{T*2}source =",
          f"{T*4}let", f'{T*5}Source = PostgreSQL.Database(Server, Database),', f'{T*5}T = Source{{[Schema="public",Item="{view}"]}}[Data]',
          f"{T*4}in", f"{T*5}T", "", f"{T}annotation PBI_ResultType = Table", ""]
    return "\n".join(L)


def tmdl_whatif(name, lo, hi, step, default):
    v = f"{name} Value"
    return "\n".join([f"table '{name}'", f"{T}lineageTag: {gid('w', name)}", "",
                      f"{T}measure '{v}' = SELECTEDVALUE ( '{name}'[{name}], {default} )", f"{T*2}lineageTag: {gid('wm', name)}", "",
                      f"{T}column '{name}'", f"{T*2}dataType: double", f"{T*2}lineageTag: {gid('wc', name)}", f"{T*2}summarizeBy: none",
                      f"{T*2}sourceColumn: [Value]", "", f"{T*2}extendedProperty ParameterMetadata =", f"{T*4}{{", f'{T*5}"version": 0', f"{T*4}}}", "",
                      f"{T*2}annotation SummarizationSetBy = User", "",
                      f"{T}partition '{name}' = calculated", f"{T*2}mode: import", f"{T*2}source = GENERATESERIES({lo}, {hi}, {step})", "",
                      f"{T}annotation PBI_Id = {gid('wid', name).replace('-', '')}", ""])


def build_model(root):
    d = root / "SENTINEL.SemanticModel" / "definition"; (d / "tables").mkdir(parents=True)
    (root / "SENTINEL.SemanticModel" / "definition.pbism").write_text(json.dumps({"version": "4.0", "settings": {}}, indent=2), encoding="utf-8")
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1601\n", encoding="utf-8")
    tables = list(SPEC) + [w[0] for w in WHATIF]
    (d / "model.tmdl").write_text("model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-IN\n"
                                  "\tdiscourageImplicitMeasures\n\n" + "".join(f"ref table {q(t)}\n" for t in tables) + "\nref cultureInfo en-US\n", encoding="utf-8")
    (d / "expressions.tmdl").write_text(
        f'expression Server = "localhost" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n\tlineageTag: {gid("e", "Server")}\n\n'
        f'\tannotation PBI_ResultType = Text\n\n'
        f'expression Database = "sentinel" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n\tlineageTag: {gid("e", "Database")}\n\n'
        f'\tannotation PBI_ResultType = Text\n', encoding="utf-8")
    (d / "cultures").mkdir(); (d / "cultures" / "en-US.tmdl").write_text("cultureInfo en-US\n", encoding="utf-8")
    for v, cols in SPEC.items():
        (d / "tables" / f"{v}.tmdl").write_text(tmdl_table(v, cols), encoding="utf-8")
    for w in WHATIF:
        (d / "tables" / f"{w[0]}.tmdl").write_text(tmdl_whatif(*w), encoding="utf-8")
    rel = []
    for ft, fc, tt, tc in RELS:
        rel += [f"relationship {gid('r', ft, fc, tt, tc)}", f"\tfromColumn: {ft}.{fc}", f"\ttoColumn: {tt}.{tc}", ""]
    (d / "relationships.tmdl").write_text("\n".join(rel), encoding="utf-8")


# ------------------------------------------------------------------ report
def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def proj(entity, prop, kind):
    key = "Measure" if kind == "m" else "Column"
    return {"field": {key: {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}, "queryRef": f"{entity}.{prop}", "nativeQueryRef": prop}


ROLE = {"card": ["Values"], "tableEx": ["Values"], "slicer": ["Values"], "clusteredBarChart": ["Category", "Y"],
        "lineChart": ["Category", "Y"], "clusteredColumnChart": ["Category", "Y"], "multiRowCard": ["Values"]}


def visual(name, vtype, pos, fields, title, alt, tab):
    """fields: role -> [(entity, prop, 'm'|'c')]"""
    qs = {role: {"projections": [proj(*f) for f in fl]} for role, fl in fields.items()}
    v = {"$schema": f"{SCH}/visualContainer/1.0.0/schema.json", "name": name,
         "position": {"x": pos[0], "y": pos[1], "z": tab, "width": pos[2], "height": pos[3], "tabOrder": tab},
         "visual": {"visualType": vtype, "query": {"queryState": qs},
                    "objects": {}, "visualContainerObjects": {
                        "title": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"), "fontColor": {"solid": {"color": lit("'#FFFFFF'")}}}}],
                        "background": [{"properties": {"show": lit("true"), "color": {"solid": {"color": lit("'#1C1C1C'")}}, "transparency": lit("0D")}}],
                        "border": [{"properties": {"show": lit("true"), "color": {"solid": {"color": lit("'#333333'")}}, "radius": lit("12D")}}],
                        "general": [{"properties": {"altText": lit("'" + alt.replace("'", "''") + "'")}}]},
                    "drillFilterOtherVisuals": True}}
    if vtype == "tableEx":
        vals = fields.get("Values", [])
        hero = len(vals) == 1 and "Image" in vals[0][1]
        v["visual"]["objects"]["grid"] = [{"properties": {"imageHeight": lit("110D" if hero else "36D")}}]
    if vtype == "slicer":
        col = fields["Values"][0]
        white = {"solid": {"color": lit("'#FFFFFF'")}}
        v["visual"]["objects"]["items"] = [{"properties": {"fontColor": white, "background": {"solid": {"color": lit("'#1C1C1C'")}}, "textSize": lit("11D")}}]
        v["visual"]["objects"]["numericInputStyle"] = [{"properties": {"fontColor": white, "background": {"solid": {"color": lit("'#333333'")}}}}]
        v["visual"]["objects"]["slider"] = [{"properties": {"show": lit("true"), "color": white}}]
        v["visual"]["objects"]["header"] = [{"properties": {"show": lit("false")}}]
        if col[2] == "c" and col[0].startswith("pbi_"):       # real dimension column: hide the DirectQuery "(Blank)" member
            e, pr = col[0], col[1]
            v["filterConfig"] = {"filters": [{"name": "noblank_" + name, "type": "Categorical",
                "field": {"Column": {"Expression": {"SourceRef": {"Entity": e}}, "Property": pr}},
                "filter": {"Version": 2, "From": [{"Name": "t", "Entity": e, "Type": 0}],
                           "Where": [{"Condition": {"Not": {"Expression": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": pr}}],
                                                                                   "Values": [[{"Literal": {"Value": "null"}}]]}}}}}]}}]}
    if vtype == "card":
        v["visual"]["objects"]["categoryLabels"] = [{"properties": {"show": lit("false")}}]
        v["visual"]["objects"]["labels"] = [{"properties": {"labelDisplayUnits": lit("1D")}}]   # full INR figures, no K/M
    return v


K, M_ = "pbi_kpi", "m"
PAGES = [
    ("command_center", "Executive Command Center", [
        ("tableEx", (24, 20, 300, 150), {"Values": [(K, "Page Image command_center", M_)]}, "SENTINEL", "Isometric illustration for the command center page"),
        ("card", (340, 20, 220, 110), {"Values": [(K, "Clients Impacted Label", M_)]}, "Client projects impacted", "Client projects impacted out of total, live"),
        ("card", (576, 20, 220, 110), {"Values": [(K, "Services Impacted", M_)]}, "Services impacted", "Business services degraded or critical, live"),
        ("card", (812, 20, 220, 110), {"Values": [(K, "Active Incidents", M_)]}, "Active vendor incidents", "Open vendor incidents in the latest ingestion"),
        ("card", (1048, 20, 208, 110), {"Values": [(K, "Sources Healthy Label", M_)]}, "Sources healthy", "Healthy sources out of total"),
        ("tableEx", (340, 146, 456, 300), {"Values": [("pbi_node_state", "node_name", "c"), ("pbi_node_state", "state", "c"), ("pbi_node_state", "classification", "c"), ("pbi_node_state", "Node Risk Image", M_)]},
         "Business services and clients", "Table of nodes with state, classification and a risk-state illustration"),
        ("tableEx", (812, 146, 444, 300), {"Values": [("pbi_recommendations", "priority", "c"), ("pbi_recommendations", "text", "c")]}, "Action list", "Preventive recommendations by priority"),
        ("card", (24, 186, 300, 90), {"Values": [(K, "KEV Added 30d", M_)]}, "Stack KEV CVEs added (30 d)", "KEV CVEs matching the stack added in the last 30 days"),
        ("card", (24, 292, 300, 90), {"Values": [(K, "Last Ingest", M_)]}, "Last ingestion", "Time of the last successful ingestion run"),
        ("card", (24, 398, 300, 90), {"Values": [(K, "Queried At", M_)]}, "Page queried at", "Time this page last queried the database (auto page refresh proof)"),
        ("tableEx", (24, 504, 1232, 196), {"Values": [("pbi_blast", "client_name", "c"), ("pbi_blast", "state", "c"), ("pbi_blast", "affected_services", "c"), ("pbi_blast", "root_causes", "c"), ("pbi_blast", "hours_to_sla_breach", "c")]},
         "Client blast radius", "Clients exposed, services, root causes and hours to SLA breach")]),
    ("cloud_vendor", "Live Cloud and Vendor Intelligence", [
        ("slicer", (24, 20, 300, 260), {"Values": [("pbi_dim_vendor", "vendor_name", "c")]}, "Vendor", "Vendor selector; switches the provider and risk illustrations"),
        ("tableEx", (340, 20, 300, 260), {"Values": [("pbi_vendor_live", "Provider Image", M_)]}, "Provider", "Provider illustration for the selected vendor (not a logo)"),
        ("tableEx", (656, 20, 300, 260), {"Values": [("pbi_vendor_live", "Risk Image", M_)]}, "Live risk state", "Risk-state illustration for the selected vendor"),
        ("card", (972, 20, 284, 120), {"Values": [("pbi_vendor_live", "Vendor Live State", M_)]}, "Live state", "Live state text for the selected vendor"),
        ("card", (972, 156, 284, 124), {"Values": [("pbi_vendor_mttr", "MTTR Median (h)", M_)]}, "MTTR median (h)", "Median time to resolve for the selected vendor"),
        ("lineChart", (24, 296, 760, 404), {"Category": [("pbi_dim_date", "date_key", "c")], "Y": [("pbi_fact_incident", "Incidents", M_)]}, "Incidents per day",
         "Daily incident count for the selected vendor over its history window"),
        ("tableEx", (800, 296, 456, 404), {"Values": [("pbi_vendor_mttr", "vendor_id", "c"), ("pbi_vendor_mttr", "incidents_30d", "c"), ("pbi_vendor_mttr", "mttr_median_hours", "c"), ("pbi_vendor_mttr", "history_quality", "c"), ("pbi_vendor_mttr", "uptime_status", "c")]},
         "Vendor trust", "Per-vendor incidents, MTTR and history quality; uptime unknown")]),
    ("digital_twin", "Business Digital Twin and Cascade", [
        ("tableEx", (24, 20, 300, 150), {"Values": [(K, "Page Image digital_twin", M_)]}, "Digital twin", "Isometric illustration for the digital twin page"),
        ("slicer", (24, 186, 300, 200), {"Values": [("pbi_dim_node", "node_type", "c")]}, "Layer", "Filter by layer: component, shared node, service or client"),
        ("tableEx", (340, 20, 916, 420), {"Values": [("pbi_node_state", "node_name", "c"), ("pbi_node_state", "node_type", "c"), ("pbi_node_state", "state", "c"), ("pbi_node_state", "classification", "c"), ("pbi_node_state", "root_causes", "c"), ("pbi_node_state", "depth", "c"), ("pbi_node_state", "Node Risk Image", M_)]},
         "Cascade state of every node", "Every node with live state, confirmed or inferred classification, root causes and depth"),
        ("clusteredBarChart", (24, 456, 1232, 244), {"Category": [("pbi_node_state", "state", "c")], "Y": [("pbi_node_state", "Services Not OK", M_)]}, "Services not OK by state", "Count of services not healthy by state")]),
    ("cyber_risk", "Cyber Risk", [
        ("tableEx", (24, 20, 300, 150), {"Values": [(K, "Page Image cyber_risk", M_)]}, "Cyber risk", "Isometric illustration for the cyber risk page"),
        ("card", (340, 20, 220, 110), {"Values": [("pbi_fact_kev", "KEV Rows", M_)]}, "KEV matches", "KEV CVEs matching the stack"),
        ("card", (576, 20, 220, 110), {"Values": [("pbi_fact_kev", "KEV Past CISA Due", M_)]}, "Past CISA due date", "KEV matches past the CISA due date (federal deadline)"),
        ("card", (812, 20, 220, 110), {"Values": [("pbi_fact_kev", "KEV Due 14d", M_)]}, "Due within 14 days", "KEV matches due within 14 days"),
        ("card", (1048, 20, 208, 110), {"Values": [("pbi_fact_kev", "KEV Known Ransomware", M_)]}, "Known ransomware use", "KEV matches with known ransomware use"),
        ("slicer", (24, 186, 300, 200), {"Values": [("pbi_fact_kev", "service_id", "c")]}, "Service", "Filter by service"),
        ("tableEx", (340, 146, 916, 554), {"Values": [("pbi_fact_kev", "cve_id", "c"), ("pbi_fact_kev", "service_id", "c"), ("pbi_fact_kev", "vendor_project", "c"), ("pbi_fact_kev", "product", "c"), ("pbi_fact_kev", "cvss_score", "c"), ("pbi_fact_kev", "epss_percentile", "c"), ("pbi_fact_kev", "due_date", "c"), ("pbi_fact_kev", "days_left", "c"), ("pbi_fact_kev", "clock_status", "c"), ("pbi_fact_kev", "impact_score", "c")]},
         "KEV vs stack with Patch Deadline Clock", "Matched KEV CVEs with CVSS, EPSS, due date, days left and impact score")]),
    ("counterfactual", "Counterfactual Decision Engine", [
        ("tableEx", (24, 20, 300, 150), {"Values": [(K, "Page Image counterfactual", M_)]}, "Decision engine", "Isometric illustration for the decision engine page"),
        ("slicer", (24, 186, 300, 100), {"Values": [("Hourly Exposure", "Hourly Exposure", "c")]}, "Hourly exposure (INR, assumption)", "What-if parameter: hourly exposure in INR"),
        ("slicer", (24, 302, 300, 100), {"Values": [("Affected Fraction", "Affected Fraction", "c")]}, "Affected fraction (assumption)", "What-if parameter: affected fraction"),
        ("slicer", (24, 418, 300, 100), {"Values": [("Outage Hours", "Outage Hours", "c")]}, "Expected outage hours (assumption)", "What-if parameter: expected remaining outage hours"),
        ("slicer", (24, 534, 300, 166), {"Values": [("pbi_cf_options", "service_id", "c")]}, "Service", "Select one service to compare its options"),
        ("card", (340, 20, 440, 110), {"Values": [("pbi_cf_options", "Wait Cost INR", M_)]}, "Cost of waiting (scenario estimate)", "Estimated cost of waiting in INR"),
        ("card", (796, 20, 460, 110), {"Values": [("pbi_cf_options", "Decision Label", M_)]}, "Recommendation (never executed)", "Whether a fallback beats waiting"),
        ("tableEx", (340, 146, 916, 554), {"Values": [("pbi_cf_options", "service_id", "c"), ("pbi_cf_options", "option_id", "c"), ("pbi_cf_options", "name", "c"), ("pbi_cf_options", "Option Rank", M_), ("pbi_cf_options", "Option Cost INR", M_), ("pbi_cf_options", "Saving vs Wait INR", M_), ("pbi_cf_options", "Break-even Hours", M_), ("pbi_cf_options", "feasible", "c"), ("pbi_cf_options", "safety_ok", "c"), ("pbi_cf_options", "confidence", "c")]},
         "Options ranked by estimated cost", "Fallback and partial-continuity options with rank, cost, saving vs wait and break-even hours")]),
    ("sla_recovery", "SLA Recovery Intelligence", [
        ("tableEx", (24, 20, 300, 150), {"Values": [(K, "Page Image sla_recovery", M_)]}, "SLA recovery", "Isometric illustration for the SLA recovery page"),
        ("card", (340, 20, 440, 110), {"Values": [("pbi_sla", "Estimated Credit INR", M_)]}, "Estimated credit (scenario estimate)", "Sum of estimated SLA credits in INR"),
        ("card", (796, 20, 460, 110), {"Values": [("pbi_sla", "SLA Rows Unknown", M_)]}, "SLAs unknown", "SLA rows that are UNKNOWN (no published terms or no downtime data)"),
        ("tableEx", (24, 186, 1232, 514), {"Values": [("pbi_sla", "service", "c"), ("pbi_sla", "month", "c"), ("pbi_sla", "status", "c"), ("pbi_sla", "uptime_pct", "c"), ("pbi_sla", "credit_pct", "c"), ("pbi_sla", "credit_inr", "c"), ("pbi_sla", "eligibility", "c"), ("pbi_sla", "claim_deadline", "c"), ("pbi_sla", "downtime_basis", "c"), ("pbi_sla", "reason", "c")]},
         "Credit eligibility, estimated credit and claim window", "SLA rows with uptime, tier, credit, eligibility, claim deadline and basis")]),
    ("data_reliability", "Data Reliability Center", [
        ("tableEx", (24, 20, 300, 150), {"Values": [(K, "Page Image data_reliability", M_)]}, "Data reliability", "Isometric illustration for the data reliability page"),
        ("card", (340, 20, 220, 110), {"Values": [("pbi_ingest_runs", "Runs 24h", M_)]}, "Runs (24 h)", "Ingestion runs in the last 24 hours"),
        ("card", (576, 20, 220, 110), {"Values": [("pbi_ingest_runs", "Runs Not OK 24h", M_)]}, "Runs not OK (24 h)", "Ingestion runs not ok in the last 24 hours"),
        ("card", (812, 20, 220, 110), {"Values": [("pbi_fact_incident", "Quarantined Timings", M_)]}, "Quarantined timings", "Incidents whose source timestamps cannot give a duration"),
        ("card", (1048, 20, 208, 110), {"Values": [(K, "Queried At", M_)]}, "Queried at", "Last query time of this page"),
        ("tableEx", (24, 186, 760, 514), {"Values": [("pbi_source_health", "source_id", "c"), ("pbi_source_health", "health", "c"), ("pbi_source_health", "last_success_at", "c"), ("pbi_source_health", "minutes_since_success", "c"), ("pbi_source_health", "last_rows", "c"), ("pbi_source_health", "last_error", "c")]},
         "Source freshness and errors", "Per-source health, last success, minutes since success, rows and last error"),
        ("lineChart", (800, 186, 456, 514), {"Category": [("pbi_ingest_runs", "started_at", "c")], "Y": [("pbi_ingest_runs", "Avg Run Seconds", M_)]}, "Run duration (s)", "Ingestion run duration over time")]),
]


def build_report(root):
    r = root / "SENTINEL.Report"; d = r / "definition"; (d / "pages").mkdir(parents=True)
    (r / "definition.pbir").write_text(json.dumps({"version": "4.0", "datasetReference": {"byPath": {"path": "../SENTINEL.SemanticModel"}}}, indent=2), encoding="utf-8")
    (d / "version.json").write_text(json.dumps({"$schema": f"{SCH}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}, indent=2), encoding="utf-8")
    res = r / "StaticResources" / "RegisteredResources"; res.mkdir(parents=True)
    (res / "SentinelTheme.json").write_text(json.dumps({
        "name": "SENTINEL monochrome", "dataColors": ["#FFFFFF", "#B3B3B3", "#8A8A8A", "#666666", "#4D4D4D", "#D9D9D9", "#F59E0B", "#22C55E"],
        "background": "#000000", "foreground": "#FFFFFF", "tableAccent": "#FFFFFF", "good": "#10B981", "neutral": "#F59E0B", "bad": "#EF4444",
        "textClasses": {"title": {"color": "#FFFFFF", "fontFace": "Segoe UI Semibold"}, "label": {"color": "#B3B3B3"}}}, indent=2), encoding="utf-8")
    (d / "report.json").write_text(json.dumps({"$schema": f"{SCH}/report/1.0.0/schema.json",
        "themeCollection": {"customTheme": {"name": "SentinelTheme.json", "reportVersionAtImport": "5.55", "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "SentinelTheme.json", "path": "SentinelTheme.json", "type": "CustomTheme"}]}],
        "layoutOptimization": "None",
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True}}, indent=2), encoding="utf-8")
    order = []
    for pkey, title, visuals in PAGES:
        pd_ = d / "pages" / pkey; (pd_ / "visuals").mkdir(parents=True); order.append(pkey)
        (pd_ / "page.json").write_text(json.dumps({"$schema": f"{SCH}/page/1.0.0/schema.json", "name": pkey, "displayName": title,
            "displayOption": "FitToPage", "height": 720, "width": 1280,
            "objects": {"background": [{"properties": {"color": {"solid": {"color": lit("'#000000'")}}, "transparency": lit("0D")}}],
                        "outspace": [{"properties": {"color": {"solid": {"color": lit("'#000000'")}}}}],
                        # automatic page refresh every minute (DirectQuery); format captured from Desktop save
                        "pageRefresh": [{"properties": {"show": lit("true"), "duration": lit("'PT1M'")}}]}}, indent=2), encoding="utf-8")
        # tab order: Desktop focuses the HIGHEST tabOrder first -> reading order gets descending values
        ordered = sorted(visuals, key=lambda v: (v[1][1] // 40, v[1][0]))
        for i, (vt, pos, fields, ttl, alt) in enumerate(ordered):
            name = f"{pkey}_{i:02d}"
            (pd_ / "visuals" / name).mkdir()
            (pd_ / "visuals" / name / "visual.json").write_text(json.dumps(visual(name, vt, pos, fields, ttl, alt, (len(ordered) - i) * 100), indent=2), encoding="utf-8")
    (d / "pages" / "pages.json").write_text(json.dumps({"$schema": f"{SCH}/pagesMetadata/1.0.0/schema.json", "pageOrder": order,
                                                       "activePageName": order[0]}, indent=2), encoding="utf-8")


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / "SENTINEL.pbip").write_text(json.dumps({"version": "1.0", "artifacts": [{"report": {"path": "SENTINEL.Report"}}],
                                                   "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")
    (OUT / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n", encoding="utf-8")
    build_model(OUT); build_report(OUT)
    return OUT


if __name__ == "__main__":
    print("built", build())
