import sys,pathlib,json,re,hashlib
sys.path.insert(0,r'~/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages')
from pypdf import PdfReader
root=pathlib.Path(r'<temp>/eg-m5-task-executor-20261007/expanded-scanner-candidate08-package03')
reader=PdfReader(root/'report.pdf');parts=[]
for index,page in enumerate(reader.pages,1):
 text=page.extract_text()
 text=text.replace('Earned Green | Candidate 0.7.7 | Awaiting owner approval','')
 text=re.sub(r'\s+'+str(index)+r'\s*$', '',text)
 parts.append(text)
actual=re.sub(r'\s+',' ',' '.join(parts)).strip()
expected=re.sub(r'\s+',' ',(root/'report.md').read_text().replace('# ','').replace('`','')).strip()
report={'pages':len(reader.pages),'normalized_report_text_exact':actual==expected,'pdf_sha256':hashlib.sha256((root/'report.pdf').read_bytes()).hexdigest(),'report_md_sha256':hashlib.sha256((root/'report.md').read_bytes()).hexdigest()}
print(json.dumps(report))
if actual!=expected:raise ValueError('PDF_report_content_mismatch')