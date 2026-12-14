"""Create the synthetic register before reading the sample page plan. Never use this data on a case."""
from pathlib import Path
import sys
import json
import facts
import evidence
import slides
import deckcheck

def main(folder,template):
    here=Path(__file__).resolve().parent
    work=Path(folder).resolve()
    work.mkdir(parents=True,exist_ok=False)
    case=work/'case.json'
    index=work/'index.json'
    register=work/'facts.json'
    plan=work/'plan.json'
    source=here/'example-paper.txt'
    evidence.write(case,dict(case_id="synthetic",required_slides=3,duration_seconds=180,
                  instructions="Report the shared protocol, both measurements and sampling limitation.",
                  output_contract=["editable_pptx","status"]))
    evidence.index(index,[source])
    facts.seed(index,case,register)
    reg=facts.load(register)
    lines=source.read_text("utf8").splitlines()
    def item(name,line,category,**kw):
        return dict(id=name,source="S1",line=line,quote=lines[line-1],category=category,
                    importance="required",reason="Explicitly requested in the synthetic brief",**kw)
    reg.update(scope="Method, comparison and limitation in three minutes",
        requirements=["setup","control","treated","limit"],required_roles=["result"],
        facts=[item("setup",2,"method",condition="same drying and weighing procedure"),
               item("control",3,"result",group="Control",metric="dry mass",value="12",unit="mg",comparison="mass"),
               item("treated",4,"result",group="Treated",metric="dry mass",value="18",unit="mg",comparison="mass"),
               item("limit",5,"limit",qualifiers=["one specimen"])])
    reg["facts"][-1]["quote"]="Each condition contributed one specimen."
    evidence.write(register,reg)
    spec=facts.load(here/"example.json")
    spec["fact_context"]=dict(case="case.json",index="index.json",register="facts.json",sha256=evidence.sha(register))
    for page,ids in zip(spec["slides"],[["setup"],["control","treated"],["limit"]]):
        page["required_fact_ids"]=ids
    evidence.write(plan,spec)
    out=work/"out"
    deck=out/"demo.pptx"
    slides.build(plan,deck,template)
    evidence.check(index,plan,deck,out/"page-evidence.json")
    deckcheck.audit(deck,out)
    evidence.write(out/"coverage.json",facts.verify(index,case,register,plan,deck))
    slides.render(deck,out/"previews")
    deckcheck.review_render(deck,out/"previews/render-report.json",out/"render-quality.json")
    print(json.dumps({"example_only":True,"status":"inspect every PNG","folder":str(work)}))
if __name__=="__main__":
    main(*sys.argv[1:])
