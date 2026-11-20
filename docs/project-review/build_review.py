from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape
import re
ROOT=Path(__file__).resolve().parent
NS='http://schemas.openxmlformats.org'
def package(path,parts):
    with ZipFile(path,'w',ZIP_DEFLATED) as z:
        for name,content in parts.items(): z.writestr(name,content)
def rels(items):
    return '<Relationships xmlns="'+NS+'/package/2006/relationships">'+''.join(f'<Relationship Id="{i}" Type="{NS}/officeDocument/2006/relationships/{t}" Target="{target}"/>' for i,t,target in items)+'</Relationships>'
def types(items):
    return '<Types xmlns="'+NS+'/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+''.join(f'<Override PartName="/{p}" ContentType="application/vnd.openxmlformats-officedocument.{t}+xml"/>' for p,t in items)+'</Types>'
def runs(text,bold=False):
    text=text.replace('**','').replace('`','')
    return '<w:r>'+('<w:rPr><w:b/></w:rPr>' if bold else '')+'<w:t xml:space="preserve">'+escape(text)+'</w:t></w:r>'
def para(text,style=None):
    return '<w:p>'+('<w:pPr><w:pStyle w:val="'+style+'"/></w:pPr>' if style else '')+runs(text)+'</w:p>'
for md in sorted(ROOT.glob('0*.md')):
    content=[]; table=[]
    def flush():
        if not table:return
        content.append('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>'+''.join(f'<w:{x} w:val="single" w:sz="4" w:color="CBD5E1"/>' for x in ['top','left','bottom','right','insideH','insideV'])+'</w:tblBorders></w:tblPr>')
        for idx,row in enumerate(table):
            content.append('<w:tr>'+''.join('<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/>'+('<w:shd w:fill="E2E8F0"/>' if idx==0 else '')+'</w:tcPr>'+para(cell)+'</w:tc>' for cell in row)+'</w:tr>')
        content.append('</w:tbl>');table.clear()
    for line in md.read_text().splitlines():
        if line.startswith('|'):
            cells=[s.strip() for s in line.strip('|').split('|')]
            if all(re.fullmatch('[: -]+',x) for x in cells):continue
            table.append(cells);continue
        flush()
        if line.startswith('# '):content.append(para(line[2:],'Title'))
        elif line.startswith('## '):content.append(para(line[3:],'Heading1'))
        elif line:content.append(para(line))
    flush()
    doc='<w:document xmlns:w="'+NS+'/wordprocessingml/2006/main"><w:body>'+''.join(content)+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="950" w:right="950" w:bottom="950" w:left="950"/></w:sectPr></w:body></w:document>'
    styles='<w:styles xmlns:w="'+NS+'/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:sz w:val="22"/><w:color w:val="243247"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/></w:style><w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:rPr><w:b/><w:sz w:val="38"/><w:color w:val="123248"/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:pPr><w:keepNext/><w:spacing w:before="220" w:after="100"/></w:pPr><w:rPr><w:b/><w:sz w:val="27"/><w:color w:val="087F8C"/></w:rPr></w:style></w:styles>'
    package(md.with_suffix('.docx'),{'[Content_Types].xml':types([('word/document.xml','wordprocessingml.document.main'),('word/styles.xml','wordprocessingml.styles')]),'_rels/.rels':rels([('rId1','officeDocument','word/document.xml')]),'word/document.xml':doc,'word/styles.xml':styles,'word/_rels/document.xml.rels':rels([('rId1','styles','styles.xml')])})
# PowerPoint: exactly one widescreen slide; every text element remains editable.
A=NS+'/drawingml/2006/main';P=NS+'/presentationml/2006/main'
shapes=[]; ident=1
EMU=914400
def box(x,y,w,h,fill,text='',size=14,color='FFFFFF',bold=False):
    global ident
    ident+=1
    paras=''.join('<a:p><a:pPr/><a:r><a:rPr lang="en-US" sz="'+str(int(size*100))+'" b="'+('1' if bold else '0')+'"/><a:t>'+escape(t)+'</a:t></a:r><a:endParaRPr lang="en-US"/></a:p>' for t in text.split('\n'))
    # Color applied in default run properties as well as explicit run properties.
    paras=paras.replace('lang="en-US" sz=', 'lang="en-US" sz=').replace('/><a:t>', '><a:solidFill><a:srgbClr val="'+color+'"/></a:solidFill><a:latin typeface="Aptos"/></a:rPr><a:t>')
    shapes.append(f'<p:sp><p:nvSpPr><p:cNvPr id="{ident}" name="Element {ident}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{int(x*EMU)}" y="{int(y*EMU)}"/><a:ext cx="{int(w*EMU)}" cy="{int(h*EMU)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val="{fill}"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr wrap="square" lIns="91440" rIns="91440" tIns="45720" bIns="0"/><a:lstStyle/>{paras}</p:txBody></p:sp>')
box(0,0,16,9,'101E32')
box(.5,.3,15,.35,'101E32','CAREERPILOT  /  PROJECT REVIEW  /  01 NOV 2026',12,'62D5CC',True)
box(.5,.8,15,.7,'101E32','Project progress against the 11 criteria',30,'FFFFFF',True)
box(.5,1.6,15,.45,'101E32','Local prototype demonstrated  •  5 covered  /  5 partial  /  1 pending',18,'D6E2F1')
rows=[('01','Blackboard + alternatives','PARTIAL','Shared outputs feed agents; alternative/P2P trial pending'),('02','Two or more MCP tools','COVERED','Jobs + Documents; Forms with Chromium also exercised'),('03','Pydantic outputs','COVERED','Typed artifacts, validation and JSON reports'),('04','Agentic patterns','PARTIAL','Sequential/parallel; hierarchical comparison pending'),('05','Callback monitoring','COVERED','Callbacks + latency map; per-agent drill-down planned'),('06','A2A interoperability','COVERED','ADK delegates to remote CrewAI; execution recorded'),('07','CrewAI + ADK only','COVERED','Agent roles stay within the required frameworks'),('08','Security / guardrails','PARTIAL','Validation + injection controls; persona trials pending'),('09','Observability / provenance','PARTIAL','Audit lineage exists; OTel + full usage/cost pending'),('10','E2E evaluation / cost / time','PARTIAL','Dataset + ~40 runs, prompt variants, cost/boxplots pending'),('11','Cloud deployment','PENDING','Compose supplied; executed cloud demo pending')]
box(.5,2.25,15,.42,'21334C','CRITERION                                       STATUS                   COVERAGE TO DATE / REMAINING GAP',12,'CBD9EA',True)
for i,(num,label,status,evidence) in enumerate(rows):
    y=2.72+i*.39; bg='17283F' if i%2==0 else '1C2E47'
    box(.5,y,15,.37,bg)
    box(.55,y,4.55,.37,bg,num+'  '+label,13,'FFFFFF')
    col={'COVERED':'63D7B3','PARTIAL':'F1C76C','PENDING':'FDA49F'}[status]
    box(5.15,y,1.55,.37,bg,status,12,col,True)
    box(6.75,y,8.65,.37,bg,evidence,13,'D6E2F1')
box(.5,7.18,15,.65,'21334C','EVIDENCE  |  Recorded synthetic model chain: pass, 15.23 s  •  Forms MCP + Chromium: one controlled receipt\nLatest documented regression: 114 passed / 1 skipped  •  Real employer submission remains unverified',12,'DCE6F3')
box(.5,8.0,15,.45,'101E32','NEXT  →  Durable execution  →  Four modes + telemetry  →  Labeled 40-run pilot  →  Cloud demo',16,'62D5CC',True)
box(.5,8.55,15,.25,'101E32','Rubric: user-supplied 11 criteria. Evidence: workflow, backend pool, reviewer/browser docs and saved reports. Coverage is qualitative, not a completion percentage.',9,'A8B8CE')
group='<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
slide=f'<p:sld xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree>{group}{"".join(shapes)}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
master=f'<p:sldMaster xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{NS}/officeDocument/2006/relationships"><p:cSld><p:spTree>{group}</p:spTree></p:cSld><p:clrMap accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" bg1="lt1" bg2="lt2" folHlink="folHlink" hlink="hlink" tx1="dk1" tx2="dk2"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>'
layout=f'<p:sldLayout xmlns:p="{P}" xmlns:a="{A}" type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>{group}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'
colors={'dk1':'101E32','lt1':'FFFFFF','dk2':'21334C','lt2':'D6E2F1','accent1':'62D5CC','accent2':'63D7B3','accent3':'F1C76C','accent4':'FDA49F','accent5':'A8B8CE','accent6':'087F8C','hlink':'62D5CC','folHlink':'F1C76C'}
fill='<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
theme=f'<a:theme xmlns:a="{A}" name="CareerPilot"><a:themeElements><a:clrScheme name="CareerPilot">'+''.join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k,v in colors.items())+'</a:clrScheme><a:fontScheme name="Aptos"><a:majorFont><a:latin typeface="Aptos"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Aptos"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="Simple"><a:fillStyleLst>'+fill*3+'</a:fillStyleLst><a:lnStyleLst>'+('<a:ln w="9525">'+fill+'<a:prstDash val="solid"/></a:ln>')*3+'</a:lnStyleLst><a:effectStyleLst>'+('<a:effectStyle><a:effectLst/></a:effectStyle>')*3+'</a:effectStyleLst><a:bgFillStyleLst>'+fill*3+'</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'
pres=f'<p:presentation xmlns:p="{P}" xmlns:r="{NS}/officeDocument/2006/relationships"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId2"/></p:sldMasterIdLst><p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst><p:sldSz cx="14630400" cy="8229600"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>'
parts={'[Content_Types].xml':types([('ppt/presentation.xml','presentationml.presentation.main'),('ppt/slides/slide1.xml','presentationml.slide'),('ppt/slideMasters/slideMaster1.xml','presentationml.slideMaster'),('ppt/slideLayouts/slideLayout1.xml','presentationml.slideLayout'),('ppt/theme/theme1.xml','theme')]),'_rels/.rels':rels([('rId1','officeDocument','ppt/presentation.xml')]),'ppt/presentation.xml':pres,'ppt/_rels/presentation.xml.rels':rels([('rId1','slide','slides/slide1.xml'),('rId2','slideMaster','slideMasters/slideMaster1.xml')]),'ppt/slides/slide1.xml':slide,'ppt/slides/_rels/slide1.xml.rels':rels([('rId1','slideLayout','../slideLayouts/slideLayout1.xml')]),'ppt/slideMasters/slideMaster1.xml':master,'ppt/slideMasters/_rels/slideMaster1.xml.rels':rels([('rId1','slideLayout','../slideLayouts/slideLayout1.xml'),('rId2','theme','../theme/theme1.xml')]),'ppt/slideLayouts/slideLayout1.xml':layout,'ppt/slideLayouts/_rels/slideLayout1.xml.rels':rels([('rId1','slideMaster','../slideMasters/slideMaster1.xml')]),'ppt/theme/theme1.xml':theme}
package(ROOT/'04_PROJECT_COVERAGE_ONE_SLIDE.pptx',parts)
# Validate archive integrity, XML syntax and slide count.
import xml.etree.ElementTree as ET
for p in list(ROOT.glob('*.docx'))+list(ROOT.glob('*.pptx')):
    with ZipFile(p) as z:
        assert z.testzip() is None
        for name in z.namelist(): ET.fromstring(z.read(name))
        if p.suffix=='.pptx':assert len(ET.fromstring(z.read('ppt/presentation.xml')).find('{'+P+'}sldIdLst'))==1
    print('Validated',p.name)
