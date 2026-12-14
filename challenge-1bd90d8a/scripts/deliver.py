"""AB 3.0 unified job and independent delivery check."""
from pathlib import Path
import argparse,json
import chart_tool as c
from chart_tool import require
import series_chart as charts
import panels
import audit


def run(path,out,verify=False):
    task=c.load_json(path)
    folder=path.resolve().parent
    kind=task["task_type"]
    require(task.get("export_config",{"formats":["png","pdf"]})=={"formats":["png","pdf"]},
            "automatic route requires png and pdf; use native tools for other formats")
    if not verify:
        require(not out.exists() or not any(out.iterdir()),"use an empty version directory")
        out.mkdir(parents=True,exist_ok=True)
    if kind=="panels":
        summary=panels.compose(task,folder,out,verify)
        refs=c.load_json(out/"source_map.json")
        changes=dict(status="pass",changes=[],after_hash=summary["sha256"],
                     source_refs=[r["source_mapping"]["source"] for r in refs],reason="compose")
        changes.update(before_hash=None,canvas=summary)
    elif kind=="edit":
        require(len(task["source_files"])==1,"one original required")
        changes=audit.edited(folder/task["source_files"][0],folder/task["revision_request"],out,verify)
    elif kind in ("chart","revise"):
        spec=panels.chart(task,folder)
        if not verify:
            if kind=="revise":
                audit.revision(folder/task["revision_request"],spec,out,task["authorization_scope"],True)
            charts.run(spec,out)
        else:
            charts.check(spec,out)
        if kind=="revise":
            changes=audit.revision(folder/task["revision_request"],spec,out,task["authorization_scope"])
            require(changes["status"]=="pass","review revision")
        else:
            changes=dict(status="pass",source_refs=[c.load_json(out/"source_map.json")["source"]],
                         before_hash=None,after_hash=c.sha256_file(out/"figure.svg"),changes=[],reason="create")
    else:
        raise c.ToolError("unknown task_type")
    changes.update(case_id=task["case_id"],task_type=kind,task_sha256=c.sha256_file(path),
                   review="Verify source interpretation, units, glyphs and exports before signing off.")
    files={p.relative_to(out).as_posix():c.sha256_file(p) for p in out.rglob("*")
           if p.is_file() and p!=out/"audit.json"}
    changes["files"]=files
    if verify:
        require(c.load_json(out/"audit.json")==changes,"stale files or audit")
    else:
        c.atomic_json(out/"audit.json",changes)
    return dict(case_id=task["case_id"],status="mechanical_checks_passed",files=len(files),
                audit=str(out/"audit.json"),review=changes["review"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    fresh=not args.out.exists()
    try:
        print(json.dumps(run(args.task,args.out,args.check)))
    except Exception as exc:
        if fresh and not args.check and args.out.is_dir():
            c.atomic_json(args.out/"failure.json",dict(status="partial",error=str(exc)))
        parser.exit(2,json.dumps(dict(status="partial",error=str(exc)))+"\n")
