"""Four frozen bug removals through the unchanged admitted28 case runner."""
import hashlib
import json
from pathlib import Path
import types
import sys

ROOT = Path(__file__).resolve().parent
PINS = {
 'run_parser_controls02.py':'e506a1ea8c3756b0e8bc963bbdcb4ca0935a22b662588d64774c0ced6f9d64fa',
 'parser-mutations01/manifest.json':'08fa4b2d8fb13f8a714cf69f47e9055c5759796d97efdd25014c22115a96c450',
 'independent-parser-minimum-mutations-20261008-01.json':'647a70472005bc8128e3206fdc5e7a931a8e140ac70cf5208bb03d7a8bbe9f3c',
}
CHECKS = {
 'M01-inherited-parent-removed':['required_contexts'],
 'M02-unpack-comprehension-warning-removed':['required_unknown'],
 'M03-complete-string-augmentation-removed':['complete_construct','required_contexts'],
 'M04-numeric-RHS-only-inference':['required_unknown'],
}

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
 packet = {'passed':False,'pins':PINS,'arms':[],'errors':[]}
 try:
  assert sys.version_info[:2] == (3,11)
  assert sha(Path(sys.executable)) == '5f7b89a612c9b8af1d6456cdfcd1dbe5ca630849e79aebced9bee9a6694952ec'
  for name, expected in PINS.items(): assert sha(ROOT/name)==expected
  manifest = json.loads((ROOT/'parser-mutations01/manifest.json').read_text(encoding='utf-8'))
  oracle = json.loads((ROOT/'independent-parser-minimum-mutations-20261008-01.json').read_text(encoding='utf-8'))
  expected = {arm['id']:arm for arm in oracle['arms']}
  assert [arm['id'] for arm in manifest['arms']] == list(expected)
  source = (ROOT/'run_parser_controls02.py').read_text(encoding='utf-8')
  for arm in manifest['arms']:
   row = {'id':arm['id'],'attempted':False,'passed':False,'errors':[]}
   packet['arms'].append(row)
   try:
    directory = ROOT/'parser-mutations01'/arm['id']
    assert sha(directory/'secret_scan_parser_candidate05.py') == arm['source_sha256']
    namespace = {'__name__':'frozen_parser_runner', '__file__':str(ROOT/'run_parser_controls02.py')}
    exec(compile(source,'frozen_parser_runner','exec'), namespace)
    namespace['ROOT'] = directory
    namespace['PINS'] = dict(namespace['PINS'], **{'secret_scan_parser_candidate05.py':arm['source_sha256']})
    row['attempted'] = True
    exit_code = namespace['main']()
    result_path = directory/'parser-controls-results02.json'
    result = json.loads(result_path.read_text(encoding='utf-8'))
    row['result_sha256'] = sha(result_path)
    row['exit_code'] = exit_code
    row['failed_checks'] = {case['id']:sorted(key for key,value in case['checks'].items() if not value)
                            for case in result['cases'] if not case['passed']}
    row['exception_cases'] = [case['id'] for case in result['cases'] if case['error'] is not None]
    row['expected_failed_checks'] = {case_id:CHECKS[arm['id']] for case_id in expected[arm['id']]['expected_failed_cases']}
    row['passed'] = (exit_code==1 and result['passed'] is False and not result['errors']
                     and len(result['cases'])==28 and not row['exception_cases']
                     and row['failed_checks']==row['expected_failed_checks'])
   except Exception as error:
    row['errors'].append(type(error).__name__)
  packet['passed'] = len(packet['arms'])==4 and all(row['passed'] for row in packet['arms'])
 except Exception as error:
  packet['errors'].append(type(error).__name__)
 finally:
  with (ROOT/'parser-mutations-results01.json').open('x',encoding='utf-8') as stream:
   json.dump(packet,stream,indent=2);stream.write('\n')
  print(json.dumps({'passed':packet['passed'],'arms':len(packet['arms']),
                    'unexpected': [row['id'] for row in packet['arms'] if not row['passed']], 'errors':packet['errors']}))
 return 0 if packet['passed'] else 1

if __name__ == '__main__': raise SystemExit(main())
