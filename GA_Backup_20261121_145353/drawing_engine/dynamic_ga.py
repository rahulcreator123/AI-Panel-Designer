"""Dimension-driven preliminary 2D panel general arrangement drawings."""
from __future__ import annotations
import html
import math
import re
from io import BytesIO, StringIO
from reportlab.pdfgen import canvas
import ezdxf

COLORS={'outline':'#f4f7ff','divider':'#a7b5ca','busbar':'#48a6ff','text':'#f4f7ff','muted':'#a8b9d4','red':'#ff4b56','yellow':'#ffcc42','blue':'#488dff','green':'#34d88b','amber':'#ff9d36'}

def parse_spec(prompt: str) -> dict:
    """Parse explicitly supplied mechanical GA inputs; do not fabricate electrical ratings."""
    def dimension(name):
        m=re.search(r'\b'+name+r'\s*[:=]?\s*(\d{2,5})\s*(?:mm)?\b',prompt,re.I)
        return int(m.group(1)) if m else None
    m=re.search(r'(\d{3,5})\s*(?:mm)?\s*[x×*]\s*(\d{3,5})\s*(?:mm)?\s*[x×*]\s*(\d{2,5})\s*(?:mm)?',prompt,re.I)
    w,h,d=(map(int,m.groups()) if m else (dimension('width'),dimension('height'),dimension('depth')))
    missing=[key for key,val in [('width_mm',w),('height_mm',h),('depth_mm',d)] if val is None]
    if missing: return {'status':'NEEDS_INFORMATION','missing_inputs':missing,'message':'Specify panel width, height and depth in millimetres.'}
    if not (300<=w<=20000 and 500<=h<=8000 and 150<=d<=3000):
        raise ValueError('Panel dimensions outside supported preliminary drawing range (W 300-20000, H 500-8000, D 150-3000 mm).')
    base_match=re.search(r'(?:base\s*(?:frame)?\s*(?:height)?|plinth)\s*[:=]?\s*(\d{2,4})\s*mm',prompt,re.I)
    base=int(base_match.group(1)) if base_match else 100
    if base>=h/4: raise ValueError('Base frame must be less than one quarter of panel height.')
    rating=re.search(r'\b(\d{2,4})\s*A\b[^\n,;]{0,35}\b(ACB|MCCB|MCB)\b',prompt,re.I)
    if not rating: rating=re.search(r'\b(ACB|MCCB|MCB)\b[^\n,;]{0,35}\b(\d{2,4})\s*A\b',prompt,re.I)
    if rating:
        if rating.group(1).isdigit(): incomer={'rating_a':int(rating.group(1)),'device':rating.group(2).upper()}
        else: incomer={'rating_a':int(rating.group(2)),'device':rating.group(1).upper()}
    else: incomer={'rating_a':None,'device':'INCOMER (UNSPECIFIED)'}
    feeders=[]
    for line in prompt.splitlines():
        f=re.search(r'\b(FDR[-\s]?\d{1,3})\s*[:\-]?\s*(\d{1,4})\s*A\b(?:[^\n]*?\b(MCCB|MCB|ACB)\b)?',line,re.I)
        if f:
            tag=f.group(1).upper().replace(' ','-')
            if tag not in {x['tag'] for x in feeders}:feeders.append({'tag':tag,'rating_a':int(f.group(2)),'device':(f.group(3) or 'CB').upper()})
    if not feeders:
        # Short form: "feeders: 250A, 160A, 63A x2"
        section=re.search(r'(?:outgoing\s+)?feeders?\s*[:\-]\s*([^\n.]+)',prompt,re.I)
        if section:
            for f in re.finditer(r'(\d{1,4})\s*A\b(?:\s*[x×]\s*(\d{1,2}))?',section.group(1),re.I):
                for _ in range(min(48,int(f.group(2) or 1))):
                    feeders.append({'tag':f'FDR-{len(feeders)+1:02d}','rating_a':int(f.group(1)),'device':'CB'})
    if not feeders:
        n=re.search(r'\b(\d{1,2})\s+(?:outgoing\s+)?feeders?\b',prompt,re.I)
        if n:
            feeders=[{'tag':f'FDR-{i+1:02d}','rating_a':None,'device':'CB'} for i in range(min(48,int(n.group(1))))]
    if not feeders: return {'status':'NEEDS_INFORMATION','missing_inputs':['outgoing feeder list or count'],'message':'Specify outgoing feeders or their count.'}
    if len(feeders)>48:raise ValueError('Maximum 48 feeders per preliminary GA drawing.')
    title=re.search(r'\b(EB\s+(?:MAIN\s+)?(?:LT\s+)?(?:DISTRIBUTION\s+)?PANEL|MDB|MCC|SMDB|APFC\s+PANEL|PLC\s+PANEL)\b',prompt,re.I)
    name=title.group(1).upper() if title else 'ELECTRICAL PANEL GA'
    voltage=re.search(r'\b(\d{3,4})\s*V\b',prompt,re.I)
    warnings=['PRELIMINARY GA ONLY - NOT FOR CONSTRUCTION.','Verify actual component envelopes, wiring space, clearances, cable bend radius, ventilation, IP rating and manufacturer requirements.','Fault level, busbar rating, protection coordination and thermal performance are not verified.']
    if incomer['rating_a'] and sum(x['rating_a'] or 0 for x in feeders)>incomer['rating_a']:
        warnings.append('Sum of outgoing breaker ratings exceeds incomer rating; verify demand, diversity and protection coordination (breaker ratings are not actual load currents).')
    return {'status':'PRELIMINARY_GA_CREATED','panel_name':name,'width_mm':w,'height_mm':h,'depth_mm':d,'base_mm':base,'voltage_v':int(voltage.group(1)) if voltage else None,'incomer':incomer,'feeders':feeders,'warnings':warnings}

def geometry(spec):
    w,h,d=spec['width_mm'],spec['height_mm'],spec['depth_mm'];base=spec['base_mm']; n=len(spec['feeders'])
    # Columns are sized by actual enclosure width; if minimum bay width cannot fit, flag it.
    bays=max(2,math.ceil(n/8)+1); bay_w=w/bays
    usable=h-base; top=max(130,min(260,usable*.13)); floor=base; main_h=usable-top
    rows=math.ceil(n/(bays-1)); row_h=main_h/max(1,rows)
    warnings=list(spec['warnings'])
    if bay_w<400:warnings.append(f'Estimated bay width {bay_w:.0f} mm is narrow; check actual component dimensions.')
    if row_h<155:warnings.append(f'Estimated feeder compartment height {row_h:.0f} mm is narrow; redesign or increase enclosure size.')
    if d<400:warnings.append('Panel depth below 400 mm; check device depth and cable bend space.')
    return {'bays':bays,'bay_w':bay_w,'top':top,'rows':rows,'row_h':row_h,'main_h':main_h,'warnings':warnings}

def primitives(spec):
    """Single geometry source for SVG, PDF and DXF. World coordinates in millimetres, Y up."""
    g=geometry(spec);w=spec['width_mm'];h=spec['height_mm'];d=spec['depth_mm'];b=spec['base_mm'];bw=g['bay_w'];top=g['top'];items=[]
    def rect(x,y,ww,hh,color='outline',width=2):items.append(('rect',x,y,ww,hh,color,width))
    def line(x,y,xx,yy,color='divider',width=2):items.append(('line',x,y,xx,yy,color,width))
    def text(x,y,s,size=26,color='text',anchor='middle'):items.append(('text',x,y,str(s),size,color,anchor))
    def lamp(x,y,color,r=15):items.append(('circle',x,y,r,color))
    rect(0,0,w,h);line(0,b,w,b);line(0,h-top,w,h-top)
    text(w/2,h+115,spec['panel_name'],45)
    text(w/2,h+57,'FRONT ELEVATION',30,'muted')
    text(w/2,b/2,'BASE FRAME',max(14,min(23,b*.22)))
    for j in range(1,g['bays']):line(j*bw,b,j*bw,h)
    for j in range(g['bays']):
        text((j+.5)*bw,h-top/2,'HORIZONTAL BUSBAR',max(12,min(21,bw/20)),'busbar')
    incx=bw/2; y0=b+g['main_h']*.61
    rect(bw*.12,y0,bw*.76,g['main_h']*.25,'divider')
    text(incx,y0+g['main_h']*.20,'INCOMER',max(18,min(30,bw/16)))
    rating=spec['incomer']['rating_a'];dev=spec['incomer']['device']
    text(incx,y0+g['main_h']*.11,f'{rating or "?"}A {dev}',max(16,min(25,bw/19)))
    meter_y=b+g['main_h']*.39
    rect(bw*.23,meter_y,bw*.54,g['main_h']*.13,'busbar')
    text(incx,meter_y+g['main_h']*.08,'MFM / METER',max(15,min(23,bw/20)))
    for i,c in enumerate(['red','yellow','blue']):lamp(bw*(.34+i*.16),meter_y-g['main_h']*.07,c,max(8,min(16,bw*.025)))
    text(incx,b+g['main_h']*.12,'CABLE / TERMINALS',max(14,min(23,bw/20)))
    for i,f in enumerate(spec['feeders']):
        col=i//g['rows'];row=i%g['rows'];x=(col+1)*bw;y=h-top-(row+1)*g['row_h']
        rect(x,y,bw,g['row_h'],'divider',1.4)
        cy=y+g['row_h']*.55
        rect(x+bw*.10,cy-g['row_h']*.18,bw*.21,g['row_h']*.36,'busbar',1.5)
        text(x+bw*.205,cy,f['device'],max(11,min(19,bw/30)))
        text(x+bw*.66,cy+g['row_h']*.12,f['tag'],max(13,min(23,bw/24)))
        text(x+bw*.66,cy-g['row_h']*.13,f"{f['rating_a'] or '?'}A",max(13,min(22,bw/25)),'yellow')
        lamp(x+bw*.88,y+g['row_h']*.78,'green',max(6,min(10,bw*.012)))
    sx=w+max(350,d*.4);rect(sx,0,d,h);line(sx,b,sx+d,b);line(sx,h-top,sx+d,h-top)
    text(sx+d/2,h+57,'RIGHT SIDE ELEVATION',30,'muted')
    text(sx+d/2,h*.53,'SIDE VIEW',max(18,min(32,d/14)))
    text(w/2,-125,f'WIDTH  {w} mm',26,'muted');text(-140,h/2,f'H {h} mm',23,'muted')
    text(sx+d/2,-125,f'DEPTH {d} mm',26,'muted')
    text(w/2,-220,'PRELIMINARY GA - ENGINEERING REVIEW REQUIRED',24,'amber')
    return items,{'canvas_width':sx+d,'canvas_height':h,'warnings':g['warnings']}

def make_svg(spec):
    ops,meta=primitives(spec);w=meta['canvas_width'];h=meta['canvas_height'];margin=max(180,min(300,w*.08));total_h=h+margin*2+180
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w+2*margin:.2f} {total_h:.2f}" role="img" aria-label="Dynamic panel general arrangement">', '<rect width="100%" height="100%" fill="#0b1527"/>']
    # Y world-up -> SVG-down
    def xx(v):return v+margin
    def yy(v):return h+margin-v
    for op in ops:
        kind=op[0]
        if kind=='rect':_,x,y,ww,hh,c,sw=op;out.append(f'<rect x="{xx(x):.2f}" y="{yy(y+hh):.2f}" width="{ww:.2f}" height="{hh:.2f}" fill="none" stroke="{COLORS[c]}" stroke-width="{sw}"/>')
        elif kind=='line':_,x,y,x2,y2,c,sw=op;out.append(f'<line x1="{xx(x):.2f}" y1="{yy(y):.2f}" x2="{xx(x2):.2f}" y2="{yy(y2):.2f}" stroke="{COLORS[c]}" stroke-width="{sw}"/>')
        elif kind=='circle':_,x,y,r,c=op;out.append(f'<circle cx="{xx(x):.2f}" cy="{yy(y):.2f}" r="{r:.2f}" fill="{COLORS[c]}" stroke="#f4f7ff" stroke-width="2"/>')
        else:_,x,y,s,size,c,anchor=op;out.append(f'<text x="{xx(x):.2f}" y="{yy(y):.2f}" font-family="Arial,sans-serif" font-size="{size}" fill="{COLORS[c]}" text-anchor="{anchor}" dominant-baseline="middle">{html.escape(s)}</text>')
    out.append('</svg>');return ''.join(out)

def make_pdf(spec):
    ops,meta=primitives(spec);w=meta['canvas_width'];h=meta['canvas_height'];pad=260;scale=min(1200/(w+pad*2),850/(h+pad*2));pw=(w+pad*2)*scale;ph=(h+pad*2)*scale
    stream=BytesIO();pdf=canvas.Canvas(stream,pagesize=(pw,ph));pdf.setTitle(spec['panel_name']+' - Preliminary GA')
    pdf.setFillColor('#0b1527');pdf.rect(0,0,pw,ph,fill=1,stroke=0)
    for op in ops:
        kind=op[0]
        if kind=='rect':_,x,y,ww,hh,c,sw=op;pdf.setStrokeColor(COLORS[c]);pdf.setLineWidth(max(.35,sw*scale));pdf.rect((x+pad)*scale,(y+pad)*scale,ww*scale,hh*scale,stroke=1,fill=0)
        elif kind=='line':_,x,y,x2,y2,c,sw=op;pdf.setStrokeColor(COLORS[c]);pdf.setLineWidth(max(.35,sw*scale));pdf.line((x+pad)*scale,(y+pad)*scale,(x2+pad)*scale,(y2+pad)*scale)
        elif kind=='circle':_,x,y,r,c=op;pdf.setFillColor(COLORS[c]);pdf.circle((x+pad)*scale,(y+pad)*scale,max(2,r*scale),stroke=0,fill=1)
        else:
            _,x,y,s,size,c,anchor=op;pdf.setFillColor(COLORS[c]);pdf.setFont('Helvetica',max(4,size*scale));pdf.drawCentredString((x+pad)*scale,(y+pad)*scale,s) if anchor=='middle' else pdf.drawString((x+pad)*scale,(y+pad)*scale,s)
    pdf.showPage();pdf.save();return stream.getvalue()

def make_dxf(spec):
    ops,_=primitives(spec);doc=ezdxf.new('R2010');doc.header['$INSUNITS']=4
    for k,col in [('outline',7),('divider',8),('busbar',5),('text',7),('muted',8),('red',1),('yellow',2),('blue',5),('green',3),('amber',30)]:doc.layers.new(k.upper(),dxfattribs={'color':col})
    msp=doc.modelspace()
    for op in ops:
        kind=op[0]
        if kind=='rect':_,x,y,w,h,c,sw=op;msp.add_lwpolyline([(x,y),(x+w,y),(x+w,y+h),(x,y+h)],close=True,dxfattribs={'layer':c.upper()})
        elif kind=='line':_,x,y,xx,yy,c,sw=op;msp.add_line((x,y),(xx,yy),dxfattribs={'layer':c.upper()})
        elif kind=='circle':_,x,y,r,c=op;msp.add_circle((x,y),r,dxfattribs={'layer':c.upper()})
        else:_,x,y,s,size,c,anchor=op;msp.add_text(s,dxfattribs={'height':size,'insert':(x,y),'layer':c.upper()})
    stream=StringIO();doc.write(stream);return stream.getvalue().encode('utf-8')
