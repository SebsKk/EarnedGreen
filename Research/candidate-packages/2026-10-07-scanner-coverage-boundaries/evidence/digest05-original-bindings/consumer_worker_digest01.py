"""Preserves the exact public actual-consumer worker and adds frozen pure dispatch controls."""
import contextlib,hashlib,io,json,runpy,sys,traceback
from pathlib import Path
R=Path(__file__).absolute().parent
ORIGINAL=R/'parser-consumer2-preparation01/consumer_worker.py'
ORACLE=R/'digest-consumer-dispatch-negative-oracle01.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
packet=dict(actual=None,dispatch=[],errors=[])
try:
 if sha(ORIGINAL)!='3cf6dfdd24098cd793ddccee38166b77963d4f672cf69b9621d367fb9557b158':raise RuntimeError('WorkerPinMismatch')
 if sha(ORACLE)!='1d2275df9a29bf107310522d65d94d2a853a3828efcbd720bce5fc0941ec0069':raise RuntimeError('OraclePinMismatch')
 descriptor=json.load(sys.stdin)
 oracle=json.loads(ORACLE.read_text(encoding='utf-8'))
 packet['dispatch']=[dict(id=c['id'],attempted=False,actual=None,passed=False,error=None) for c in oracle['cases']]
 source=runpy.run_path(str(ORIGINAL),run_name='eg_preserved_consumer_worker')
 captured=io.StringIO()
 original_stdin=sys.stdin
 try:
  sys.stdin=io.StringIO(json.dumps(descriptor))
  with contextlib.redirect_stdout(captured):source['main']()
 finally:sys.stdin=original_stdin
 packet['actual']=json.loads(captured.getvalue())
 gate=sys.modules['eg_actual_gate_consumer']
 for case,row in zip(oracle['cases'],packet['dispatch']):
  try:
   item=dict(oracle['base_row']);item.update(case.get('row_override',{}))
   coverage=case.get('coverage',oracle['base_coverage'])
   row['attempted']=True
   result=gate._digest_metadata_warning(item,coverage)
   row['actual']=result
   row['passed']=type(result) is bool and result is case['expected_warning']
  except Exception as exc:row['error']=type(exc).__name__
except Exception as exc:packet['errors'].append(type(exc).__name__)
print(json.dumps(packet))
raise SystemExit(0 if packet['actual'] is not None and not packet['errors'] and all(r['passed'] for r in packet['dispatch']) else 2)
