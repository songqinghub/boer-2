"""Scientific Abstract Studio. Run one stage or the selected production branch."""
from base import *
import argparse
from importlib import import_module

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(required=True)
    def add(action,module,flags,**defaults):
        child=sub.add_parser(action)
        child.set_defaults(module=module,action=action)
        for option in flags.split():
            key=option.strip('!*?');args={'required':'!' in option}
            if '*' in option:args.update(action='append',default=[])
            if '?' in option:args.update(action='store_true')
            if key in ('cols','dpi'):args.update(type=int)
            if key=='width-mm':args.update(type=float)
            child.add_argument('--'+key,**args)
        child.set_defaults(**defaults)
    add('probe','inputs','input-dir work-dir output-dir resources-file out',input_dir='/input',work_dir='/app/work',output_dir='/app/output')
    add('extract','inputs','file! out render-pages-dir no-ocr?')
    cols='source-data category-col value-col strict?'
    add('validate','check','spec! out '+cols)
    add('draw','art','spec! out-svg! out-provenance out-layout font-family preset width-mm')
    add('audit','output','svg! out-audit! out-pdf out-png out-tiff out-eps skip-export? dpi preset width-mm',dpi=300,preset='elsevier_ga')
    add('result','output','case-json case-id status summary editable-source* export-file* provenance-json changelog-json data-mapping-json audit-json extra-fields-json uncertainty* out',case_json='/input/case.json',out='/app/output/result.json',summary='',status='completed')
    add('edit','editing','input-svg! ops! out-svg! out-changelog!')
    add('chart','charts','data! chart-spec! out-prefix! out-mapping dpi width-mm font-family',dpi=300)
    add('compose','assembly','panel!* cols preset width-mm title out-svg! out-manifest!',cols=2,preset='nature_double')
    add('encode','encoding','spec! out')
    add('run','pipeline','spec outdir! work-dir mode name width-mm dpi preset font-family out-tiff out-eps input-svg ops data chart-spec panel* cols title '+cols,dpi=300,mode='ga',name='figure',cols=2)
    # EXTENSIONS
    return p

if __name__=='__main__':
    a=parser().parse_args()
    try:
        data,rc=getattr(import_module(a.module),a.action)(a)
        print(string(data))
    except Exception as exc:
        print(type(exc).__name__+': '+str(exc),file=sys.stderr)
        rc=1
    sys.exit(rc)

