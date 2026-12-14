"""Exact per-series sample slots. No interpolation or implicit imputation."""
from fractions import Fraction
from pathlib import Path
import math
import chart_tool as c
from chart_tool import require

SECONDS = dict(s=1, sec=1, min=60, h=3600, hr=3600, hour=3600, hours=3600,
               d=86400, day=86400, days=86400, ms=Fraction(1,1000))


def time_key(raw, unit, target):
    require(raw.strip()==raw and math.isfinite(float(raw)), "invalid sample time")
    t = Fraction(raw)
    if unit == target:
        return t
    require(unit in SECONDS and target in SECONDS, "incompatible sampling units")
    return t * SECONDS[unit] / SECONDS[target]


def resolve(spec, rows, skipped):
    plan = spec.get("sampling_plan")
    unit = spec.get("x_unit", "unitless")
    scheduled = {}
    if plan is not None:
        require(spec["kind"]=="line" and "x_unit" in spec and isinstance(plan,dict),
                "a plan needs a numeric line and explicit time unit")
        require(set(plan)<=set("source sheet group x x_unit where connect".split())
                and type(plan["connect"]) is bool,"declare connect true/false per work order")
        path = Path(plan["source"])
        table = c.read_source_table(path, plan)
        header = table["header"]
        require(len(set(header))==len(header) and plan["group"]!=plan["x"],"ambiguous plan columns")
        sparse = table.get("xlsx_sparse")
        data = table["rows"]
        for i in (sorted(k for k in data if k>1) if sparse else range(1,len(data)+1)):
            row = [data[i].get(j,"") for j in range(1,len(header)+1)] if sparse else data[i-1]
            if not any(row):
                continue
            require(len(row)==len(header),"ragged plan")
            item = dict(zip(header,row))
            if any(item[k]!=v for k,v in plan.get("where",{}).items()):
                continue
            label, raw = item[plan["group"]], item[plan["x"]]
            key = label,time_key(raw,plan["x_unit"],unit)
            require(label and key not in scheduled,"duplicate schedule or empty group")
            scheduled[key] = dict(file=str(path),sheet=plan.get("sheet"),row=i,
                                  column=plan["x"],raw=raw,unit=plan["x_unit"])
        require(scheduled,"empty sampling plan")
    groups = list(dict.fromkeys(r["cells"]["group"]["raw"] for r in rows))
    actual = {}
    for r in rows+skipped:
        cells = r["cells"]
        k = cells["group"]["raw"],time_key(cells["x"]["raw"],unit,unit)
        require(k not in actual,"duplicate observation")
        require(plan is None or k in scheduled,"observation outside its sampling plan")
        actual[k] = r
    require(plan is None or set(groups)=={g for g,t in scheduled},
            "series with no valid observation or wrong plan filter: review separately")
    require(len(groups)<=4,"more than four groups")
    facts,edges,order = [],[],[]
    for j,label in enumerate(groups):
        slots = sorted({t for g,t in scheduled}) if plan else [t for g,t in actual if g==label]
        previous = None
        gap = []
        for t in slots:
            key = label,t
            r = actual.get(key)
            loc = scheduled.get(key)
            y = r["cells"]["y"] if r else {}
            status = (r.get("state") or ("ZERO" if y["value"]==0 else "OBSERVED")) if r else (
                     "MISSING" if loc else "NOT_SCHEDULED")
            rid = r["row_id"] if r else None
            visible = status in ("ZERO","OBSERVED")
            fact = dict(series_id=f"S{j}",group=label,time_value=float(t),time_exact=str(t),time_unit=unit,
                        scheduled=bool(loc) if plan else None,plan_ref=loc,observation_status=status,
                        value=y.get("value"),raw_value=y.get("raw"),source_file=spec["source"],
                        source_sheet=spec.get("sheet"),source_row=r["source_row"] if r else None,
                        source_column=spec["y"],row_id=rid,plotted=visible)
            facts.append(fact)
            if not visible:
                if loc:
                    gap.append(dict(time=str(t),status=status,plan_ref=loc))
                continue
            order.append(r)
            if previous:
                allowed = not gap and (not plan or plan["connect"])
                edges.append(dict(series_id=f"S{j}",start=previous,end=rid,allowed=allowed,
                                  reason="gap" if gap else "legacy_order_unverified" if not plan else
                                  "adjacent_plan" if allowed else "work_order_no_connection",blocked_by=gap))
            previous,gap = rid,[]
    return order,dict(observations=facts,edges=edges,rule=plan["connect"] if plan else None,
                      plan=plan,plan_sha256=c.sha256_file(Path(plan["source"])) if plan else None,
                      uncertainty=None if plan else "No schedule supplied. Source order only; missing rows unknown.")
