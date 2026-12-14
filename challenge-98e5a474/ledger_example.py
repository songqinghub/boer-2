"""Materialize an independently specified example. No inputs from official cases."""
import argparse
from pathlib import Path
from _common import write_json

def make(folder):
    folder.mkdir(parents=True)
    source="A sensor feeds the controller during sampling. The controller inhibits the drive."
    (folder/"source.txt").write_text(source,encoding="utf-8")
    write_json(folder/"case.json",{"case_id":"offline-loop","output_contract":["editable_source","export_artifact","content_map","exceptions","version"]})
    def fact(key,subject,predicate,obj,quote,**extra):
        return dict(fact_id=key,subject=subject,predicate=predicate,object=obj,
                    fact_type="entity" if predicate=="entity" else "relation",
                    direction="none" if predicate=="entity" else "forward",
                    polarity="negative" if predicate=="inhibition" else "neutral",
                    conditions=extra.pop("conditions",[]),certainty="explicit",requirement="required",
                    source_refs=[dict(file="source.txt",quote=quote)],**extra)
    facts=[fact("s","s","entity","Sensor","sensor"),fact("c","c","entity","Controller","controller"),
           fact("d","d","entity","Drive","drive"),
           fact("obs","s","input","c",source.split(".")[0],conditions=["sampling"]),
           fact("limit","c","inhibition","d","The controller inhibits the drive",basis="Explicit inhibition of the drive by the controller")]
    write_json(folder/"facts.json",facts)
    spec={"mode":"diagram","case":"case.json","inputs":".","deliver_to":"output","ledger":"facts.json",
          "status":"complete","export":{"formats":["svg","png","pdf"],"dpi":144},
          "entities":[{"id":"s","label":"Sensor"},{"id":"c","label":"Controller"},{"id":"d","label":"Drive"}],
          "relations":[{"id":"signal","fact_id":"obs","from":"s","to":"c","type":"input","label":"sampling","conditions":["sampling"]},
                       {"id":"block","fact_id":"limit","from":"c","to":"d","type":"inhibition"}]}
    write_json(folder/"spec.json",spec)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("new_folder",type=Path)
    make(parser.parse_args().new_folder)
