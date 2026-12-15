from base import *
def run(a):
    o=Path(a.outdir).resolve();w=Path(a.work_dir).resolve() if a.work_dir else o.parent/(o.name+'-work')
    for p in (o,w):p.mkdir(parents=True,exist_ok=True)
    if not a.name or Path(a.name).name!=a.name:raise ValueError('name must be a basename')
    svg=o/(a.name+'.svg');steps=[]
    def files():
        return {p.relative_to(o).as_posix():(p.stat().st_mtime_ns,p.stat().st_size) for p in o.rglob('*') if p.is_file()}
    initial=files()
    report=dict(mode=a.mode,spec=a.spec or a.ops or a.chart_spec or a.panel,input=a.data or a.input_svg or a.source_data,outdir=str(o),steps=steps,validate_ok=None)
    def finish(rc):
        report.update(files=sorted(k for k,v in files().items() if initial.get(k)!=v),exit_code=rc)
        save(w/'pipeline_report.json',report);return report,rc
    def step(action,**opts):
        cmd=[sys.executable,'-X','utf8','-B',str(ROOT/'scripts/studio.py'),action]
        for k,v in opts.items():
            for val in (v if isinstance(v,list) else [v]):
                if val is None or val is False:continue
                cmd.append('--'+k.replace('_','-'))
                if val is not True:cmd.append(str(val))
        r=subprocess.run(cmd,capture_output=True,encoding='utf8',errors='replace')
        try:diag=json.loads(r.stdout)
        except ValueError:diag=None
        steps.append(dict(name={'draw':'render','audit':'export'}.get(action,action),command=cmd,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr[-1500:],diagnostic=diag))
        return r.returncode,diag or {}
    preset=a.preset
    if a.mode=='ga':
        rc,d=step('validate',spec=a.spec,out=w/'validation.json',source_data=a.source_data,category_col=a.category_col,value_col=a.value_col,strict=a.strict)
        report['validate_ok']=rc==0 and bool(d)
        if d.get('errors') or (rc==2 and d.get('warnings')):
            report['stop']='validation_error' if d.get('errors') else 'strict_warning'
            return finish(2)
        if d.get('encoding',{}).get('counts',{}).get('declarations'):
            code,enc=step('encode',spec=a.spec,out=w/'encoding.json')
            if code:report['validate_ok']=False
            if code==2 and enc.get('hard_errors'):return finish(2)
        rc,_=step('draw',spec=a.spec,out_svg=svg,out_provenance=o/'provenance_map.json',out_layout=w/'layout_report.json',width_mm=a.width_mm,preset=preset,font_family=a.font_family)
        if not rc:preset=preset or load(a.spec).get('journal_preset')
    elif a.mode=='edit':
        rc,d=step('edit',input_svg=a.input_svg,ops=a.ops,out_svg=svg,out_changelog=o/'change_log.json')
        report['edit_failed']=bool(rc)
        if rc and not d.get('summary'):return finish(1)
    elif a.mode=='chart':
        rc,_=step('chart',data=a.data,chart_spec=a.chart_spec,out_prefix=o/a.name,out_mapping=o/'data_mapping.json',dpi=a.dpi,width_mm=a.width_mm,font_family=a.font_family)
    elif a.mode=='compose':
        preset=preset or 'nature_double'
        rc,_=step('compose',panel=a.panel,cols=a.cols,preset=preset,width_mm=a.width_mm,title=a.title,out_svg=svg,out_manifest=o/'multipanel_manifest.json')
    else:raise ValueError('Unknown mode')
    if rc and a.mode!='edit':return finish(1)
    status,d=step('audit',svg=svg,out_audit=o/'export_audit.json',skip_export=a.mode=='chart',dpi=a.dpi,width_mm=a.width_mm,preset=preset,out_tiff=a.out_tiff,out_eps=a.out_eps)
    report['audit_status']=d.get('overall_status','ERROR')
    return finish(int(bool(rc)))
