"""Immutable per-figure records and a repeatable, order-independent index."""
from pathlib import Path
import argparse
import hashlib
import time
from ga_common import report, read_json

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def begin(job,base,case):
    name=job["name"]
    return dict(task_id=case,job_id=job.get("job_id",name),figure_id=name,
                input_type="chart" if "data" in job else "edit" if "input_svg" in job else "abstract",
                sources=[],reports={},artifacts={},claims=[],started=time.monotonic())

def inputs(ev,job,base):
    for field in ("data","chart","spec","input_svg","ops"):
        if field not in job:
            continue
        path=(base/job[field]).resolve()
        item=dict(source_id=field,source_file=str(path),sha256=digest(path))
        ev["sources"].append(item)
        if field in ("data","input_svg","spec") and job.get("source_sha256",item["sha256"])!=item["sha256"]:
            raise ValueError("Source identity mismatch for "+field)
    if "data" in job:
        spec=read_json(base/job["chart"])
        ev["filters"]=spec.get("where",{})
        ev["condition_cols"]=spec.get("condition_cols",[])

def finish(ev,row,work,errors):
    identity={k:ev[k] for k in ("task_id","job_id","figure_id")}
    name=ev["figure_id"]
    for path in sorted(work.iterdir()):
        if path.suffix==".json":
            data=read_json(path)
            data.update(identity)
            key=path.stem[len(name)+1:]
            ev["reports"][key]=path.name
            if key=="mapping":
                if data["source_sha256"]!=next(i["sha256"] for i in ev["sources"] if i["source_id"]=="data"):
                    errors.append("Source changed after intake")
                ev["entity_mappings"]=data["series"]
                ev["excluded_records"]=[dict(record_id=i,reason="Outside declared where",where=ev["filters"]) for i in data["record_selection"]["excluded"]]
            if key=="coverage":
                ev["verified_entities"]=data.get("entities",{})
                ev["excluded_records"]=data.get("excluded_records",[])
            if key=="sources":
                ev["entity_mappings"]=data.get("elements",[])
                ev["material_sources"]=data.get("sources",[])
            if key=="claims":
                ev["claims"]=data["claims"]
            if key=="changes":
                for op in data["operations"]:
                    op.update(identity)
                ev["edit_records"]=data["operations"]
            report(data,path)
        elif path.is_file() and path.stat().st_size:
            ev["artifacts"][path.suffix[1:]]=dict(path=path.name,sha256=digest(path),bytes=path.stat().st_size)
    validation=name+"-validation.json"
    summary=read_json(work/validation) if (work/validation).exists() else {}
    missing=sorted({"svg","pdf","png"}-ev["artifacts"].keys())
    if missing:
        errors.append("Missing exports "+", ".join(missing))
    ev.update(status="failed" if "svg" not in ev["artifacts"] else "partial" if errors else "completed",
              elapsed_s=round(time.monotonic()-ev.pop("started"),4),model_calls=0,issues=list(errors),
              warnings=row.get("warnings",[]))
    summary.update(identity,delivery_status=ev["status"],issues=list(errors),warnings=ev["warnings"])
    report(summary,work/validation)
    ev["reports"]["validation"]=validation
    row.update(identity,evidence=name+"-evidence.json",validation=validation)
    report(ev,work/row["evidence"])

def assemble(case,paths):
    jobs={}
    figures=set()
    for path in paths:
        rec=read_json(path)
        jid=rec["job_id"]
        if rec["task_id"]!=case or jid in jobs or rec["figure_id"] in figures:
            raise ValueError("Foreign or repeated evidence")
        for f in rec["reports"].values():
            linked=read_json(Path(path).parent/f)
            if any(linked[k]!=rec[k] for k in ("task_id","job_id","figure_id")):
                raise ValueError("Misassigned report "+f)
        for obj in rec["artifacts"].values():
            if digest(Path(path).parent/obj["path"])!=obj["sha256"]:
                raise ValueError("Changed artifact "+obj["path"])
        figures.add(rec["figure_id"])
        jobs[jid]=rec
    return dict(task_id=case,schema_version="1.0",jobs=dict(sorted(jobs.items())))

def merge(result,ledger,base):
    jobs=ledger["jobs"]
    prov=result["provenance_and_changes"]
    result["evidence_ledger"]=ledger
    prov["by_job"]={k:r["reports"] for k,r in jobs.items()}
    result["exports"]["by_job"]={k:r["artifacts"] for k,r in jobs.items()}
    prov["sources_by_job"]={k:r["sources"]+r.get("material_sources",[]) for k,r in jobs.items()}
    result["claims_by_job"]={k:r["claims"] for k,r in jobs.items() if r["claims"]}
    for key,field in (("mapping","data_mapping_path"),("sources","provenance_map_path"),("changes","change_log_path"),("audit","audit_path")):
        names={k:r["reports"][key] for k,r in jobs.items() if key in r["reports"]}
        target=result["exports"] if key=="audit" else prov
        if not names:
            continue
        if len(names)==1:
            path=base/next(iter(names.values()))
        else:
            path=base/("ledger-"+key+".json")
            report(dict(task_id=ledger["task_id"],by_job=names),path)
        target[field]=str(path)
        data=[read_json(base/n) for n in names.values()]
        if key=="mapping":
            checks=[x.get("svg_coverage_verified") for x in data]
            prov["data_legend_verified"]=False if False in checks else None if None in checks else True
        if key=="changes":
            prov["change_summary"]=data[0]["summary"] if len(data)==1 else {k:x["summary"] for k,x in zip(names,data)}
        if key=="sources":
            prov["sources"]=[s for x in data for s in x.get("sources",[])]
            prov["element_count"]=sum(len(x.get("elements",[])) for x in data)
            result["uncertainties"].extend(s for x in data for s in x.get("uncertainties",[]))
    return result

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--case-id",required=True)
    ap.add_argument("--out",required=True)
    ap.add_argument("records",nargs="+")
    args=ap.parse_args()
    report(assemble(args.case_id,args.records),args.out)
