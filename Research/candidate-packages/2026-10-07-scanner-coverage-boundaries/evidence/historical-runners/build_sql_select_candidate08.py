"""Pinned deterministic rule generation only. No scanner or fixture execution."""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import os
import re
import runpy
import sys

ROOT = Path(__file__).resolve().parent
GEN = ROOT / 'sql-precision-generator01'
PINS = {
 'gen3.py':'0cb4613193888985c6ee466b3d2bb25b306b25d4ece3d2bcb557214540d5543b',
 'gen_rules.py':'cac13dcc11c9cef7d9243d0ec43a3e88b8a6644847e6267f89ff03286454287d',
 'san_block.py':'9561a61056e37f0a6927e0b0a3dddf0004bdde3f1d64713478f0ad1546681fa9',
 'alias_block.py':'04c099d37bf13d4ad1732317f4d20e0f5811200231bf923affcae85cd16875c1',
 'typed_block.py':'1179b1fba220dba03c5afa0bb72a21ee6b71f6feaf4431586a9d6c3402ed44a8',
 'header_block.py':'6a9d4f64ba47ea0b8321c92cbded825e7d87231a4389fc5a2d8fef58ae993722',
 'input-candidate08.yml':'34ef433d52ac1b48c39b9691c2e48aed39b99181337e31d4801b9ff7884cd183',
 'input.yml':'9117098e7814f08e013c65e3a79b23457737e64a7e96a83dbdc9fe69b12ecd4f',
}
BASE = Path('<earned-green>/awbp/templates/sast/hermes-semgrep.yml')
BASE_HASH = '7be41df7324d346a37653f41bc1d97d7c78378710ba77e9f71fa868fd50baa1e'
OUT = GEN / 'hermes-semgrep-candidate08.yml'

def sha(path):
 return hashlib.sha256(path.read_bytes()).hexdigest()

def semantic_lines(text):
 return [line.rstrip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith('#')]

def rules(text):
 starts = list(re.finditer(r'^  - id: ([\w-]+)\s*$', text, re.M))
 return {match.group(1): text[match.start():starts[index+1].start() if index+1<len(starts) else len(text)]
         for index, match in enumerate(starts)}

def main():
 result = {'passed':False, 'pins':PINS, 'baseline_sha256':BASE_HASH, 'errors':[], 'generated':False}
 captured = io.StringIO()
 try:
  assert sys.version_info[:2] == (3,11)
  assert sha(Path(sys.executable)) == '5f7b89a612c9b8af1d6456cdfcd1dbe5ca630849e79aebced9bee9a6694952ec'
  assert not OUT.exists()
  for name, expected in PINS.items(): assert sha(GEN/name) == expected
  assert sha(BASE) == BASE_HASH
  baseline = BASE.read_text(encoding='utf-8-sig')
  for name in ('G_REGIONS','G_STAR','G_BINDALL','G_NOBIND'): os.environ.pop(name,None)
  sys.path.insert(0,str(GEN))
  sys.argv = [str(GEN/'gen3.py'),str(GEN/'input-candidate08.yml'),str(OUT)]
  with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
   runpy.run_path(str(GEN/'gen3.py'),run_name='__main__')
  result['generated'] = OUT.exists()
  result['generated_sha256'] = sha(OUT)
  generated = OUT.read_text(encoding='utf-8')
  original_rules, generated_rules = rules(baseline), rules(generated)
  assert set(original_rules) == set(generated_rules)
  changed = []
  comparisons = []
  for name, original in original_rules.items():
   old, new = semantic_lines(original), semantic_lines(generated_rules[name])
   differences = [{'line_index':index,'old':a,'new':b} for index,(a,b) in enumerate(zip(old,new)) if a!=b]
   exact = old == new
   comparisons.append({'id':name,'same':exact,'old_lines':len(old),'new_lines':len(new),'differences':differences})
   if not exact:
    changed.append(name)
    assert len(old)==len(new) and len(differences)==1
    assert differences[0]['old'].strip().startswith('regex: (?s)(^[rRbBuUfF]')
    assert differences[0]['new'].strip().startswith('regex: (?s)(^[rRbBuUfF]')
  result['rule_comparisons'] = comparisons
  result['changed_rules'] = changed
  result['line_count'] = len(generated.splitlines())
  assert set(changed) == {'hermes-sql-string-from-caller','hermes-sql-built-from-parameter'}
  result['passed'] = True
 except Exception as error:
  result['errors'].append(type(error).__name__)
 finally:
  result['generator_output'] = captured.getvalue().replace(str(ROOT),'<temp>')
  with (ROOT/'sql-select-generation-results08.json').open('x',encoding='utf-8') as stream:
   json.dump(result,stream,indent=2);stream.write('\n')
  print(json.dumps({key:result.get(key) for key in ('passed','generated','generated_sha256','changed_rules','line_count','errors')}))
 return 0 if result['passed'] else 1

if __name__ == '__main__': raise SystemExit(main())
