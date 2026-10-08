"""Artifact-only PDF authoring from current public candidate report; no scanner/test/product execution."""
import sys,pathlib,html,json,hashlib
sys.path.insert(0,r'~/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages')
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
root=pathlib.Path(r'<temp>/eg-m5-task-executor-20261007/expanded-scanner-candidate08-package03')
source=root/'report.md';out=root/'report.pdf'
if out.exists():raise ValueError('destination_exists')
text=source.read_text(encoding='utf-8')
blocks=text.strip().split('\n\n')
styles={'title':ParagraphStyle('title',fontName='Helvetica-Bold',fontSize=18,leading=22,textColor=colors.HexColor('#173a31'),spaceAfter=16),
        'body':ParagraphStyle('body',fontName='Helvetica',fontSize=10.3,leading=14.3,textColor=colors.HexColor('#172420'),spaceAfter=10,allowWidows=0,allowOrphans=0)}
flow=[]
for block in blocks:
 heading=block.startswith('# ')
 value=block[2:] if heading else block
 # Preserve the exact wording; Markdown inline backticks are formatting only.
 value=html.escape(value.replace('`','')).replace('\n',' ')
 flow.append(Paragraph(value,styles['title' if heading else 'body']))
def page(canvas,doc):
 canvas.saveState();canvas.setStrokeColor(colors.HexColor('#c7d6cf'));canvas.setLineWidth(.5)
 width,height=A4;canvas.line(48,40,width-48,40)
 canvas.setFont('Helvetica',8);canvas.setFillColor(colors.HexColor('#55685f'))
 canvas.drawString(48,27,'Earned Green | Candidate 0.7.7 | Awaiting owner approval')
 canvas.drawRightString(width-48,27,str(doc.page));canvas.restoreState()
doc=SimpleDocTemplate(str(out),pagesize=A4,rightMargin=48,leftMargin=48,topMargin=48,bottomMargin=54,title='Expanded scanner 0.7.7 candidate',author='Earned Green independent review')
doc.build(flow,onFirstPage=page,onLaterPages=page)
print(json.dumps({'report_md_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'pdf_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'pdf_bytes':out.stat().st_size,'product_execution':0,'scanner_execution':0}))