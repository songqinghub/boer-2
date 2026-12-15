"""Exact lookup of signed measurements. No aggregation, inference or imputation."""
import csv, hashlib, io, math
from pathlib import Path
from functools import lru_cache

@lru_cache(maxsize=4)
def _rows(blob, sep):
    reader=csv.reader(io.StringIO(blob.decode("utf-8-sig"), newline=""),delimiter=sep,strict=True)
    head=[h.strip() for h in next(reader,[])]
    if not all(head) or not head or len(set(head))!=len(head):
        raise ValueError("Provide a unique, nonempty column header for each field")
    rows=[]
    while True:
        first=reader.line_num+1
        cells=next(reader,None)
        if cells is None: break
        if not cells: continue
        if len(cells)!=len(head): raise ValueError(f"Unequal column count at line {first}")
        rows.append((first,reader.line_num,dict(zip(head,cells))))
    return head,rows,hashlib.sha256(blob).hexdigest()

def measure(file, where, column="log2FC", *, root="/input", missing=("", "NA", "N/A")):
    base=Path(root).resolve()
    path=(base/file).resolve()
    if not path.is_relative_to(base) or path.suffix.lower() not in (".csv",".tsv"):
        raise ValueError("Expected CSV or TSV under input")
    head,rows,sha=_rows(path.read_bytes(),"\t" if path.suffix.lower()==".tsv" else ",")
    keys={k:str(v).strip() for k,v in where.items()}
    if not keys or any(not v for v in keys.values()) or column in keys or not set([column,*keys])<=set(head):
        raise ValueError(f"Select entity and condition columns separately from metric. Headers: {head}")
    hits=[r for r in rows if all(r[2][k].strip()==v for k,v in keys.items())]
    if len(hits)!=1: raise ValueError(f"{len(hits)} matches for {keys}. Check condition, species, time and replicates.")
    start,end,row=hits[0]
    raw=row[column].strip()
    value=None if raw in missing else float(raw.replace("−","-"))
    if value is not None and not math.isfinite(value): raise ValueError("Nonfinite measurement")
    name=path.relative_to(base).as_posix()
    ref=f"{name}#L{start}"+(f"-L{end}" if end!=start else "")
    return dict(log2fc=value,is_na=value is None,source_ref=ref,
                measurement=dict(file=name,where=keys,column=column,missing=list(missing),
                                 raw=raw,sha256=sha,cell=[start,head.index(column)+1]))

def review(item,group,root):
    m=item["measurement"]
    try:
        actual=measure(m["file"],m["where"],m["column"],root=root,missing=m["missing"])
        if any(item.get(k)!=v for k,v in actual.items()):return "input, locator, or value changed"
        if group is None:return "missing measured node"
        shape=next(e for e in group if e.get("stroke") and e.get("fill"))
        if shape.get("fill")!=item["encoded_fill"]:return "node fill changed"
        if group.get("data-value")!=str(item["log2fc"] if not item["is_na"] else "NA"):
            return "SVG measurement mismatch"
    except Exception as exc:return "recheck input cell and SVG: "+str(exc)[:130]
    return ""
