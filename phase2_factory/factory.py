import argparse,json
from pathlib import Path
R=Path(__file__).resolve().parent
T=json.loads((R/'tasks.json').read_text())
S=R/'state.json'
s=json.loads(S.read_text()) if S.exists() else {}
p=argparse.ArgumentParser(); p.add_argument('command',choices=['status','next','done']); p.add_argument('task',nargs='?'); p.add_argument('--evidence'); a=p.parse_args()
def ready(t): return all(d in s for d in t['depends_on'])
if a.command=='status':
 for t in T: print(t['id'], 'done' if t['id'] in s else 'ready' if ready(t) else 'blocked',t['title'])
elif a.command=='next':
 t=next((t for t in T if t['id'] not in s and ready(t)),None)
 print((R/t['prompt']).read_text() if t else 'No ready tasks remaining.')
else:
 t=next((t for t in T if t['id']==a.task),None)
 if not t or not ready(t) or not a.evidence or not Path(a.evidence).is_file(): p.error('Valid ready task and existing evidence file required')
 s[a.task]={'evidence':str(Path(a.evidence).resolve())}; tmp=S.with_suffix('.tmp'); tmp.write_text(json.dumps(s,indent=2)); tmp.replace(S); print(a.task,'done (operator attestation)')
