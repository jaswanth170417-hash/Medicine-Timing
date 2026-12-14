"""Build the 40-page project manual using repository content and archived UI captures."""
import json
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import simpleSplit, ImageReader

root = Path(__file__).resolve().parent
rows = json.loads((root / "project-content.json").read_text(encoding="utf8"))
assert len(rows) == 39
pdf = Canvas(str(root / "MedTime.pdf"), pagesize=(680,620))
pdf.setTitle("MedTime | Project documentation")
blue, ink, teal = "#1769AA", "#1E293B", "#047F7C"


def label(x,y,value,size=13,color=ink,bold=False):
    pdf.setFont("Helvetica-Bold" if bold else "Helvetica",size)
    pdf.setFillColor(color)
    pdf.drawString(x,y,value)


def paragraph(value,y,size=15):
    for line in simpleSplit(value,"Helvetica",size,584):
        label(48,y,line,size)
        y -= size*1.45
    return y-12


pdf.setFillColor(blue)
pdf.rect(0,0,680,620,fill=1,stroke=0)
label(48,535,"PROJECT DOCUMENTATION     /     DECEMBER 2026",12,"#D8F6FA",True)
label(48,396,"MedTime",76,"#FFFFFF",True)
label(50,349,"Never Miss Your Medication.",24,"#FFFFFF")
for i,(page,title) in enumerate([(2,"Project scope and requirements"),(11,"Architecture, data flows and database"),
                                 (19,"Account and medication workflows"),(34,"Deployment, testing and recovery")]):
    label(50,220-32*i,str(page).zfill(2),14,"#B2F4EB",True)
    label(100,220-32*i,title,15,"#FFFFFF")
pdf.showPage()

for n,row in enumerate(rows,2):
    title,a,b,*extras = row
    asset = extras[0] if extras else None
    pdf.bookmarkPage(str(n))
    pdf.addOutlineEntry(title,str(n))
    label(48,568,"MedTime",18,blue,True)
    label(520,568,"PROJECT GUIDE",11,teal,True)
    pdf.setStrokeColor("#C9DCE9")
    pdf.line(48,550,632,550)
    label(48,495,title,27,blue,True)
    size = 12 if title=="References" else 15
    y = paragraph(b,paragraph(a,450,size),size)
    if isinstance(asset,list):
        step = min(60,(y-70)/4)
        for j,text in enumerate(asset):
            cy = y-18-j*step
            pdf.setFillColor("#E9F5FA")
            pdf.roundRect(145,cy-14,390,34,7,fill=1,stroke=0)
            label(165,cy-2,text,14,blue,True)
            if j<3:
                pdf.setStrokeColor(teal)
                pdf.line(340,cy-14,340,cy-step+20)
                pdf.line(335,cy-step+25,340,cy-step+20)
                pdf.line(345,cy-step+25,340,cy-step+20)
    elif asset:
        img = ImageReader(str(root/"screenshots"/(asset+".png")))
        w,h = img.getSize()
        scale = min(584/w,(y-85)/h)
        pdf.drawImage(img,(680-w*scale)/2,78,w*scale,h*scale)
        label(48,56,"Archived interface example from the earlier Medicine Timing design",10,teal)
    elif title!="References":
        label(48,135,"RELATED SECTION",10,teal,True)
        link = n+1 if n!=39 else 19
        label(48,106,rows[link-2][0]+"   /   "+str(link),16,blue,True)
        pdf.linkRect("",str(link),(48,96,600,130),relative=0,thickness=0)
    assert y>60,title
    label(48,24,"MedTime    /    Medication reminders and tracking",10,ink)
    label(583,24,f"{n:02} / 40",11,blue,True)
    pdf.showPage()
pdf.save()
