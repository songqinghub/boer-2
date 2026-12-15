"""Expand explicit Agent choices. Does not choose data, type or scientific meaning."""
import argparse,sys
from copy import deepcopy
from pathlib import Path
import chart_tool as t

def freeze(plan):
    sources=deepcopy(plan['sources'])
    ss=t.unique(sources,'source_id')
    for src in sources:
        src['sha256']=t.digest(src['path'])
    tables=[]
    for tab in deepcopy(plan['tables']):
        path=ss[tab['source_id']]['path']
        grid,head,_=t.grid(tab,path)
        names=t.unique(tab['columns'],'name')
        for col in names.values():
            k=col['source_column'].upper()
            t.check(t.string(col['source_header']) and grid[head].get(k)==col['source_header'],'verify header '+k)
            t.check(col['dtype'] in ('text','number'),'explicit dtype')
        for row in tab['rows']:
            r=row['source_row']
            t.check(type(r)==int and r>0 and r!=head and r in grid,'bad physical row '+str(r))
            row['cells']={}
            for f,col in names.items():
                raw=grid[r].get(col['source_column'].upper(),'')
                val=None
                if raw.strip():
                    val=raw if col['dtype']=='text' else (int(raw) if t.re.fullmatch(r'-?\d+',raw) else t.finite(raw))
                item=dict(raw=raw,value=val,status='present' if val is not None else 'missing',unit=col['unit'])
                t.check(not t.compare(raw,item),f'{f} row {r}: invalid or lossy conversion')
                row['cells'][f]=item
        tables.append(tab)
    d=dict(case_id=plan['case_id'],sources=sources,tables=tables)
    t.tables(d,True)
    result=t.audit(d)
    t.check(result['status']=='pass',str(result['issues'][:3]))
    return d

def encode(d,plan):
    ss,tt,cells=t.tables(d)
    j=dict(deepcopy(d),schema_version='1.1',series=[],legend_entries=[],marks=[],mappings=[],
           uncertainties=plan['uncertainties'],scales=plan['scales'])
    for original in plan['series']:
        se=deepcopy(original)
        typ=se.pop('mark_type');scales=se.pop('axes')
        k=se['series_id'];table=tt[se['table_id']]
        fields=dict(x=se['x_field'],y=se['y_field'])
        if typ=='heatmap_cell':fields['color']=se.pop('color_field')
        if 'error' in se:
            e=se['error']
            t.check(e['kind'].lower()!='unknown','do not encode an undefined error')
            if e['representation']=='symmetric':fields['error']=e['field']
            else:fields.update(error_low=e['low_field'],error_high=e['high_field'])
        j['series'].append(se)
        j['legend_entries'].append(dict(legend_id='key_'+k,svg_id='legend_'+k,**{f:se[f] for f in ('series_id','label','style','source_locators')}))
        rows=t.unique(table['rows'],'row_id');cols=t.unique(table['columns'],'name')
        for rid in se['row_ids']:
            mid='m'+str(len(k))+'_'+k+'_'+rid
            source_row=rows[rid]['source_row']
            origin=table['locator']+' row '+str(source_row)
            shared=dict(mark_id=mid,series_id=k,row_id=rid)
            def link(text):return [dict(source_id=table['source_id'],locator=text)]
            j['marks'].append(dict(shared,mark_type=typ,svg_id='plot_'+mid,source_locators=link(origin)))
            for ch,field in fields.items():
                v=cells[se['table_id'],rid,field]
                t.check(v['status']=='present',mid+' selected missing '+field)
                axis='y' if ch.startswith('error') else ch
                j['mappings'].append(dict(shared,channel=ch,field=field,scale_id=scales[axis],
                    mapping_id=mid+'_'+ch,table_id=se['table_id'],source_locators=link(origin+' column '+cols[field]['source_column']),
                    **{f:v[f] for f in ('raw','value','unit')}))
    result=t.validate(j,strict=True,refresh=True)
    t.check(result['status']=='pass',str(result['issues']))
    return j,t.style(plan['style'])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--version',action='version',version=t.VERSION)
    s=p.add_subparsers(dest='mode',required=True)
    q=s.add_parser('freeze',help='Read explicitly named source rows and headers before any design choice')
    q.add_argument('--selection',required=True);q.add_argument('--data',required=True)
    q=s.add_parser('encode',help='Expand an Agent-authored plan after freezing and reading choice.md')
    for name in ('data','plan','mapping','style'):q.add_argument('--'+name,required=True)
    a=p.parse_args()
    if a.mode=='freeze':
        d=freeze(t.read(a.selection));t.put(a.data,d)
        print('frozen tables',len(d['tables']))
    else:
        d=t.read(a.data);j,style=encode(d,t.read(a.plan))
        t.check(t.validate(j,True,True)['status']=='pass','mapping failed')
        audit=t.audit(j);t.check(audit['status']=='pass',str(audit['issues']))
        t.check(not {Path(a.mapping).resolve(),Path(a.style).resolve()}&{Path(a.data).resolve(),Path(a.plan).resolve()},'output collision')
        t.batch([(Path(a.mapping),j),(Path(a.style),style)])
        print('marks',len(j['marks']),'channels',len(j['mappings']),'gaps',t.continuity(j)[0])
if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('prepare:',exc,file=sys.stderr)
        sys.exit(2)

