import re, math
def estimate(page, rates):
    text=page.get("spoken_script",page.get("speaker_notes",""))+" "+page["transition"]
    han=len(re.findall(r'[\u3400-\u9fff]',text))
    words=len(re.findall(r'[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*',text))
    a,b=rates.get("han",3.6),rates.get("words",2.25)
    extra=[page.get(k,0) for k in ("formula_seconds","point_seconds","pause_seconds")]
    if min(a,b)<=0 or min(extra)<0: raise ValueError("invalid speech parameters")
    return math.ceil(han/a+words/b+sum(extra))

