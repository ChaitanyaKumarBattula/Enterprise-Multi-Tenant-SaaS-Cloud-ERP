import argparse,json
from pathlib import Path
from Generate_Knowledge_Base import inventory
p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]); p.add_argument('--output',type=Path); a=p.parse_args()
out=a.output or a.root/'KNOWLEDGE_BASE'
if json.loads((out/'manifest.json').read_text(encoding='utf-8'))!=inventory(a.root): raise SystemExit('RED: stale static knowledge manifest')
print('Static manifest matches; full runtime verification remains pending')
