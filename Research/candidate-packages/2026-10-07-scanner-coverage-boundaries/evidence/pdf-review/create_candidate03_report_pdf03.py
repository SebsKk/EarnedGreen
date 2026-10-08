"""Python3.11 artifact-only fallback: literal ReportLab font metrics, stdlib PDF writer."""
import ast,hashlib,json,pathlib
root=pathlib.Path(r'<temp>/eg-m5-task-executor-20261007/expanded-scanner-candidate08-package03')
metrics=pathlib.Path(r'~/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages/reportlab/pdfbase')
def literal(file,name):
    tree=ast.parse((metrics/file).read_text(encoding='utf-8'))
    for node in tree.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in node.targets):return ast.literal_eval(node.value)
    raise ValueError('font_data_missing')
encoding=literal('_fontdata_enc_winansi.py','WinAnsiEncoding')
regular=literal('_fontdata_widths_helvetica.py','widths')
bold=literal('_fontdata_widths_helveticabold.py','widths')
def width(text,size,heavy=False):
    widths=bold if heavy else regular
    return sum(widths.get(encoding[b],556) for b in text.encode('cp1252'))*size/1000

def wrap(text,size,maxwidth):
    rows=[];line=''
    for word in text.split():
        trial=(line+' '+word).strip()
        if width(trial,size)>maxwidth and line:rows.append(line);line=word
        else:line=trial
        if width(line,size)>maxwidth:raise ValueError('unbreakable_word')
    if line:rows.append(line)
    return rows

def escape(text):return text.replace('\\','\\\\').replace('(','\\(').replace(')','\\)')
source=root/'report.md';output=pathlib.Path(r'<temp>/eg-m5-task-executor-20261007/candidate03-report-layout02.pdf')
if output.exists():raise ValueError('destination_exists')
blocks=source.read_text(encoding='utf-8').strip().split('\n\n')
pages=[];commands=[];y=786.0
for block_index,block in enumerate(blocks):
    if block_index==5 and commands:
        pages.append(commands);commands=[];y=786.0
    heading=block.startswith('# ');text=(block[2:] if heading else block).replace('`','').replace('\n',' ')
    size=18 if heading else 10.3;leading=24 if heading else 14.3
    rows=wrap(text,size,499)
    needed=len(rows)*leading+(16 if heading else 11)
    if y-needed<64:
        if not commands:raise ValueError('oversized_paragraph')
        pages.append(commands);commands=[];y=786.0
    for row in rows:
        font='F2' if heading else 'F1';color='0.09 0.23 0.19' if heading else '0.09 0.14 0.12'
        commands.append(f'{color} rg BT /{font} {size} Tf 1 0 0 1 48 {y:.3f} Tm ({escape(row)}) Tj ET')
        y-=leading
    y-=16 if heading else 11
if commands:pages.append(commands)
objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>']
pageids=[]
for i,commands in enumerate(pages,1):
    pageid=len(objects)+1;contentid=pageid+1;pageids.append(pageid)
    footer='Earned Green | Candidate 0.7.7 | Awaiting owner approval'
    commands+=['0.78 0.84 0.81 RG 0.5 w 48 40 m 547 40 l S',f'0.33 0.41 0.37 rg BT /F1 8 Tf 1 0 0 1 48 27 Tm ({escape(footer)}) Tj ET',f'BT /F1 8 Tf 1 0 0 1 539 27 Tm ({i}) Tj ET']
    content=('\n'.join(commands)+'\n').encode('cp1252')
    objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.276 841.89] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {contentid} 0 R >>'.encode())
    objects.append(f'<< /Length {len(content)} >>\nstream\n'.encode()+content+b'endstream')
objects[1]=('<< /Type /Pages /Count '+str(len(pageids))+' /Kids ['+' '.join(str(p)+' 0 R' for p in pageids)+'] >>').encode()
data=bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n');offsets=[0]
for i,obj in enumerate(objects,1):
    offsets.append(len(data));data+=str(i).encode()+b' 0 obj\n'+obj+b'\nendobj\n'
xref=len(data);data+=f'xref\n0 {len(objects)+1}\n'.encode()+b'0000000000 65535 f \n'
for offset in offsets[1:]:data+=f'{offset:010d} 00000 n \n'.encode()
data+=f'trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
with output.open('xb') as out:out.write(data)
print(json.dumps({'pages':len(pages),'pdf_sha256':hashlib.sha256(data).hexdigest(),'report_md_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'reportlab_import_failure_preserved':True,'scanner_tests_product_execution':0}))