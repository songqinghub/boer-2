"""Initialize a file, or audit a directory against an external case."""
import sys
from support import *

def main():
    cli=ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(required=True,dest='mode')
    for name in ('init-result','audit'):
        cmd=sub.add_parser(name,help='merge missing fields' if name=='init-result' else 'read actual deliverables')
        required(cmd,'case','output')
    required(cmd,'report')
    for n in ('slides','seconds'):cmd.add_argument('--expected-'+n,type=positive,required=True)
    args=cli.parse_args()
    try:
        if args.mode=='init-result':initialize(args.case,args.output);return 0
        from inspection import audit
        return audit(args)
    except Exception as e:
        print(f'{type(e).__name__}: {e}',file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
