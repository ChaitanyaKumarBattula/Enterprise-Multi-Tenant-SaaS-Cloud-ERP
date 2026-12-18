import argparse, ast, csv, hashlib, json
from pathlib import Path
EXCLUDED={'.git','.venv','.secrets','KNOWLEDGE_BASE','evidence','logs','backups','media','__pycache__','.pytest_cache','docs'}
def inventory(root):
    rows=[]; funcs=[]
    for p in sorted(root.rglob('*')):
        rel=p.relative_to(root)
        if not p.is_file() or any(x in EXCLUDED for x in rel.parts) or p.name=='.env' or p.suffix in ('.pyc','.pem','.key'): continue
        rows.append({'path':rel.as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'size':p.stat().st_size})
        if p.suffix=='.py':
            tree=ast.parse(p.read_text(encoding='utf-8'))
            for n in ast.walk(tree):
                if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    funcs.append({'path':rel.as_posix(),'name':n.name,'line':n.lineno,'signature':ast.unparse(n.args)})
    return {'mode':'static','coverage_warning':'Runtime metadata not captured; full verification pending','files':rows,'functions':funcs}
def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]); p.add_argument('--output',type=Path); p.add_argument('--mode',choices=['static','full'],default='static'); a=p.parse_args()
    if a.mode=='full': raise SystemExit('BLOCKED: full runtime extraction not implemented in candidate')
    out=a.output or a.root/'KNOWLEDGE_BASE'; data=inventory(a.root); out.mkdir(parents=True,exist_ok=True)
    tmp=out/'manifest.tmp'; tmp.write_text(json.dumps(data,indent=2),encoding='utf-8'); tmp.replace(out/'manifest.json')
    print('Static knowledge manifest generated; full verification pending')
if __name__=='__main__': main()
