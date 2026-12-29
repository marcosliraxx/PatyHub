import csv
import html
import io
import re
from ..store import StoreError

def _spreadsheet_cell(value):
    """Keep formula allowlist; convert conventional numbers into Excel numeric cells.

    Preserve text IDs with leading zeroes and never interpret shell/CSV text as formulas.
    """
    if value.startswith("="):
        if not re.fullmatch(r'=(SUM|AVERAGE|MAX|MIN)\([A-Z]{1,2}\d+:[A-Z]{1,2}\d+\)',value):
            raise StoreError("Use fórmulas como =SUM(B2:B8).")
        return value
    raw=value.strip()
    if re.fullmatch(r"-?(?:0|[1-9][0-9]{0,14})",raw):
        return int(raw)
    if re.fullmatch(r"-?(?:0|[1-9][0-9]{0,12})[.,][0-9]{1,10}",raw):
        return float(raw.replace(",","."))
    return value


def render(title,body,fmt):
    out=io.BytesIO()
    sections=[(x.split('\n',1)[0][:180],x.partition('\n')[2]) for x in body.split('\n---\n')[:60]]
    if fmt in ("png","mp4"):return visuals(title,sections,fmt)
    if fmt=="docx":
        from ..documents import save_docx
        save_docx(out,title,sections)
    elif fmt=="pdf":
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer
        styles=getSampleStyleSheet()
        flow=[Paragraph(html.escape(title),styles['Title'])]
        for head,text in sections:
            flow.extend([Paragraph(html.escape(head),styles['Heading2']),Paragraph(html.escape(text).replace('\n','<br/>'),styles['Normal']),Spacer(1,12)])
        SimpleDocTemplate(out,title=title).build(flow)
    elif fmt=="xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill
        book=Workbook()
        ws=book.active
        ws.freeze_panes="A2"
        for row in csv.reader(io.StringIO(body),delimiter=";"):
            if len(row)>100:raise StoreError("Máximo de 100 colunas.")
            ws.append([_spreadsheet_cell(value) for value in row])
        for cell in ws[1]:
            cell.font=Font(bold=True,color="FFFFFF")
            cell.fill=PatternFill("solid",fgColor="155E75")
            ws.column_dimensions[cell.column_letter].width=24
        book.save(out)
    elif fmt=="pptx":
        from pptx import Presentation
        prs=Presentation()
        for head,text in [(title,"")]+sections:
            slide=prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text=head
            slide.placeholders[1].text=text
        prs.save(out)
    elif fmt=="html":
        rows=''.join(f'<details><summary>{html.escape(h)}</summary><pre>{html.escape(t)}</pre></details>' for h,t in sections)
        out.write(('<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><style>body{max-width:760px;margin:8vh auto;padding:20px;font:18px system-ui;color:#143453}details{padding:20px;border-bottom:1px solid #abc}summary{cursor:pointer}pre{white-space:pre-wrap}</style><h1>'+html.escape(title)+'</h1>'+rows).encode())
    else:raise StoreError("Formato inválido.")
    return out.getvalue()

def visuals(title,sections,fmt):
    import textwrap,shutil,subprocess,tempfile
    from pathlib import Path
    from PIL import Image,ImageDraw,ImageFont
    def font(n):
        try:return ImageFont.truetype("DejaVuSans.ttf",n)
        except OSError:
            try:return ImageFont.truetype("arial.ttf",n)
            except OSError:return ImageFont.load_default(size=n)
    def frame(index):
        pic=Image.new("RGB",(1280,720),"#0d1a2b")
        draw=ImageDraw.Draw(pic)
        draw.ellipse((935,-245,1580,400),fill="#143d4e")
        draw.ellipse((1038,-142,1477,297),fill="#165660")
        draw.rounded_rectangle((84,88,154,97),4,fill="#7fefca")
        draw.text((84,126),title[:56],font=font(26),fill="#7fefca")
        h,t=sections[index]
        draw.multiline_text((80,210),"\n".join(textwrap.wrap(h,30)[:2]),font=font(52),fill="white",spacing=9)
        draw.multiline_text((84,380),"\n".join(textwrap.wrap(t,63)[:5]),font=font(29),fill="#bfcede",spacing=12)
        draw.text((84,630),f"{index+1:02}    /    {len(sections):02}",font=font(20),fill="#7fefca")
        return pic
    if fmt=="png":
        out=io.BytesIO()
        frame(0).save(out,"PNG")
        return out.getvalue()
    exe=shutil.which("ffmpeg")
    if not exe:
        import imageio_ffmpeg
        exe=imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(min(12,len(sections))):
            frame(i).save(Path(tmp)/f"{i:02}.png")
        subprocess.run([exe,"-nostdin","-loglevel","error","-framerate","1/4","-i","%02d.png",
                        "-vf","fps=24,format=yuv420p","-threads","2","-c:v","libx264","-movflags","+faststart","out.mp4"],
                       cwd=tmp,check=True,timeout=75)
        return (Path(tmp)/"out.mp4").read_bytes()
