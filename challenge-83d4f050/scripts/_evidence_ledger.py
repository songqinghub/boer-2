"""File integrity and provenance, never a substitute for reading a panel."""
from pathlib import Path
import io

LEVELS={'supported_direct','supported_indirect','hypothesized','correlated','conflicting','unsupported','unresolved'}

def check(row,root,cache):
    s=row.get('source') or {}
    level=row.get('level','unresolved')
    if level not in LEVELS: return 'unknown_level'
    if row.get('type','relation')=='relation' and not all(row.get(k) for k in ('src','dst','predicate')):
        return 'incomplete_claim'
    base=Path(root).resolve()
    f=(base/s.get('file','')).resolve()
    if not f.is_relative_to(base) or not f.is_file(): return 'invalid_source'
    ext=f.suffix.lower()
    try:
        if f not in cache: cache[f]=f.read_bytes()
        b=cache[f]
        text=None
        if ext=='.pdf':
            import fitz
            p=s.get('page')
            if not p: return 'missing_page'
            if (f,p) not in cache:
                with fitz.open(stream=b,filetype='pdf') as doc:
                    if not 1<=p<=len(doc): return 'invalid_page'
                    cache[f,p]=doc[p-1].get_text()
            text=cache[f,p]
        elif ext in ('.xlsx','.xlsm'):
            import openpyxl
            if not s.get('sheet') or not s.get('row'): return 'missing_row'
            if (f,'book') not in cache:
                cache[f,'book']=openpyxl.load_workbook(io.BytesIO(b),data_only=True)
            sheet=cache[f,'book'][s['sheet']]
            if not 1<=s['row']<=sheet.max_row:return 'invalid_row'
            text=' '.join(str(c.value) for c in sheet[s['row']])
        elif ext in ('.jpg','.jpeg','.png','.tif','.tiff','.svg','.drawio'):
            if not s.get('region'):return 'missing_region'
        elif ext in ('.txt','.md','.json','.csv','.tsv'):
            if (f,'lines') not in cache:cache[f,'lines']=b.decode('utf-8-sig').splitlines()
            lines=cache[f,'lines']
            i=s.get('row') or s.get('line')
            if not i:return 'missing_row'
            if not 1<=i<=len(lines):return 'invalid_row'
            text=lines[i-1]
        else:return 'manual_location'
        if not b:return 'empty_source'
        if row.get('excerpt') and text is not None and ' '.join(row['excerpt'].split()) not in ' '.join(text.split()):
            return 'excerpt_unverified'
    except Exception:
        return 'unreadable_locator'
    if level in ('unsupported','unresolved','conflicting'):return level
    return 'verified' if row.get('status')=='verified' else 'needs_review'

def compatible(ev,edge):
    if ev.get('type','relation')!='relation':return False
    if any(ev.get(k)!=edge.get(k) for k in ('src','dst','predicate')):return False
    if ev.get('scope',{})!=edge.get('scope',{}):return False
    level=ev.get('level')
    if level=='correlated':return edge['predicate'] in ('association','correlation')
    if level=='hypothesized':return edge.get('directness')=='hypothetical' or edge.get('support') in ('hypothesis','hypothesized','hypothetical')
    if level in ('supported_direct','supported_indirect'):
        return edge.get('directness')==level.split('_')[1]
    return False
