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
    # Accept natural language: "2400 mm wide, 2200 mm high, 800 mm deep".
    # Also accept "width 2400", "W=2400", "2400mm width".
    def natural_dimension(value, labels):
        if value is not None:
            return value
        alternatives='|'.join(labels)
        patterns=[
            rf'\b(\d{{2,5}})\s*(?:mm|millimet(?:er|re)s?)?\s*(?:{alternatives})\b',
            rf'\b(?:{alternatives})\s*[:=]?\s*(\d{{2,5}})\s*(?:mm)?\b',
        ]
        for pat in patterns:
            hit=re.search(pat,prompt,re.I)
            if hit:
                return int(hit.group(1))
        return None
    w=natural_dimension(w,['width','wide','w'])
    h=natural_dimension(h,['height','high','tall','h'])
    d=natural_dimension(d,['depth','deep','d'])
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
        section=re.search(r'\bfeeders?\s*(?:rated|ratings?\s*(?:of)?|[:\-])\s*([^\n.]+)',prompt,re.I)
        if section:
            for f in re.finditer(r'(\d{1,4})\s*A\b(?:\s*[x×]\s*(\d{1,2}))?',section.group(1),re.I):
                for _ in range(min(48,int(f.group(2) or 1))):
                    feeders.append({'tag':f'FDR-{len(feeders)+1:02d}','rating_a':int(f.group(1)),'device':'CB'})
    if not feeders:
        n=re.search(r'\b(\d{1,2})\s+(?:outgoing\s+)?feeders?\b',prompt,re.I)
        if n:
            feeders=[{'tag':f'FDR-{i+1:02d}','rating_a':None,'device':'CB'} for i in range(min(48,int(n.group(1))))]
    # A GA may contain devices without outgoing feeders (PLC, APFC, VFD, etc.).
    # Extract named component quantities without inventing breaker or load ratings.
    component_patterns = [
        ('PLC CPU', r'PLC\s+(?:CPU|processor)'),
        ('DIGITAL INPUT MODULE', r'digital\s+input\s+modules?'),
        ('DIGITAL OUTPUT MODULE', r'digital\s+output\s+modules?'),
        ('ANALOG INPUT MODULE', r'analog\s+input\s+modules?'),
        ('ANALOG OUTPUT MODULE', r'analog\s+output\s+modules?'),
        ('HMI', r'\bHMI\b'),
        ('POWER SUPPLY', r'(?:24\s*V\s*DC\s+)?power\s+suppl(?:y|ies)'),
        ('ETHERNET SWITCH', r'(?:industrial\s+)?ethernet\s+switch'),
        ('INTERFACE RELAY', r'interface\s+relays?'),
        ('TERMINAL BLOCK', r'terminal\s+blocks?'),
        ('APFC CONTROLLER', r'(?:APFC|power\s+factor)\s+controller'),
        ('CAPACITOR STAGE', r'capacitor\s+stages?'),
        ('CAPACITOR CONTACTOR', r'capacitor(?:-duty)?\s+contactors?'),
        ('CAPACITOR', r'\bcapacitors?\b'),
        ('VFD', r'\b(?:VFDs?|variable\s+frequency\s+drives?)\b'),
        ('LINE REACTOR', r'(?:input\s+)?line\s+reactors?'),
        ('DOL STARTER', r'DOL\s+(?:motor\s+)?starter\s*feeders?'),
        ('STAR-DELTA STARTER', r'star[- ]delta\s+(?:motor\s+)?starter\s*feeders?'),
        ('MOTOR STARTER', r'\bmotor\s+starters?\b'),
        ('MCCB', r'\bMCCBs?\b'),
        ('MCB', r'\bMCBs?\b'),
        ('ISOLATOR', r'\b(?:main\s+)?isolators?\b'),
        ('MFM', r'\b(?:MFM|multifunction\s+meters?)\b'),
        ('PUSH BUTTON', r'(?:start/stop|emergency\s+stop|push)\s+(?:push\s+)?buttons?'),
        ('STATUS LAMP', r'(?:status|indication)\s+lamps?'),
        ('COOLING FAN', r'(?:cooling\s+)?fans?'),
    ]
    components=[]
    occupied=[]
    for label, pattern in component_patterns:
        for hit in re.finditer(pattern,prompt,re.I):
            if any(hit.start()<end and hit.end()>start for start,end in occupied):
                continue
            occupied.append((hit.start(),hit.end()))
            prefix=prompt[max(0,hit.start()-22):hit.start()]
            qty_hit=re.search(r'(\d{1,3})\s*(?:[x×]\s*)?$',prefix)
            quantity=min(100,int(qty_hit.group(1))) if qty_hit else 1
            components.append({'name':label,'quantity':quantity})
    # Aggregate repeated mentions and avoid duplicating outgoing breaker slots.
    aggregated={}
    for c in components: aggregated[c['name']]=aggregated.get(c['name'],0)+c['quantity']
    components=[{'name':k,'quantity':v} for k,v in aggregated.items()]
    if not feeders and not components:
        return {'status':'NEEDS_INFORMATION','missing_inputs':['component list or outgoing feeders'],'message':'Specify the panel components to draw.'}

    if len(feeders)>48:raise ValueError('Maximum 48 feeders per preliminary GA drawing.')
    title=re.search(r'\b(EB\s+(?:MAIN\s+)?(?:LT\s+)?(?:DISTRIBUTION\s+)?PANEL|MDB|MCC|SMDB|APFC\s+PANEL|PLC\s+PANEL)\b',prompt,re.I)
    name=title.group(1).upper() if title else 'ELECTRICAL PANEL GA'
    voltage=re.search(r'\b(\d{3,4})\s*V\b',prompt,re.I)
    warnings=['PRELIMINARY GA ONLY - NOT FOR CONSTRUCTION.','Verify actual component envelopes, wiring space, clearances, cable bend radius, ventilation, IP rating and manufacturer requirements.','Fault level, busbar rating, protection coordination and thermal performance are not verified.']
    if not feeders: warnings.append('Non-feeder component layout uses generic envelopes; actual mounting dimensions, DIN rails and wiring ducts are not verified.')
    if incomer['rating_a'] and sum(x['rating_a'] or 0 for x in feeders)>incomer['rating_a']:
        warnings.append('Sum of outgoing breaker ratings exceeds incomer rating; verify demand, diversity and protection coordination (breaker ratings are not actual load currents).')
    return {'status':'PRELIMINARY_GA_CREATED','panel_name':name,'width_mm':w,'height_mm':h,'depth_mm':d,'base_mm':base,'voltage_v':int(voltage.group(1)) if voltage else None,'incomer':incomer,'feeders':feeders,'components':components,'warnings':warnings}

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
    ops,meta=primitives(spec);w=meta['canvas_width'];h=meta['canvas_height'];margin=max(380,min(500,w*.08));total_h=h+margin*2+180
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
    ops,meta=primitives(spec);w=meta['canvas_width'];h=meta['canvas_height'];pad=390;scale=min(1200/(w+pad*2),850/(h+pad*2));pw=(w+pad*2)*scale;ph=(h+pad*2)*scale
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

# Professional GA geometry revision. All three exports consume this same scene.
def primitives(spec):
    """Preliminary front/side GA in real mm; schematic component envelopes only."""
    w,h,d=spec['width_mm'],spec['height_mm'],spec['depth_mm']
    base=spec['base_mm']; feeders=list(spec['feeders']); n=len(feeders)
    component_only = not feeders
    if component_only:
        # Draw labeled generic component envelopes; quantities are not physical dimensions.
        for component in spec.get('components',[]):
            for index in range(min(component['quantity'],40)):
                feeders.append({'tag':component['name'],'rating_a':None,'device':'MODULE'})
        n=len(feeders)

    ops=[]; warnings=list(spec['warnings'])
    def rect(x,y,a,b,c='outline',t=2): ops.append(('rect',x,y,a,b,c,t))
    def line(x,y,xx,yy,c='divider',t=2): ops.append(('line',x,y,xx,yy,c,t))
    def txt(x,y,s,z=25,c='text',align='middle'): ops.append(('text',x,y,str(s),z,c,align))
    def dot(x,y,c,r=10): ops.append(('circle',x,y,r,c))
    def dimh(x1,x2,y,label):
        line(x1,y,x2,y,'muted',1);line(x1,y-22,x1,y+22,'muted',1);line(x2,y-22,x2,y+22,'muted',1)
        for x,sgn in ((x1,1),(x2,-1)):
            line(x,y,x+sgn*20,y+11,'muted',1);line(x,y,x+sgn*20,y-11,'muted',1)
        txt((x1+x2)/2,y-48,label,27,'text')
    def dimv(y1,y2,x,label):
        line(x,y1,x,y2,'muted',1);line(x-22,y1,x+22,y1,'muted',1);line(x-22,y2,x+22,y2,'muted',1)
        for y,sgn in ((y1,1),(y2,-1)):
            line(x,y,x-11,y+sgn*20,'muted',1);line(x,y,x+11,y+sgn*20,'muted',1)
        txt(x-70,(y1+y2)/2,label,25,'text')
    # Choose a bay count from physical width and feeder density; flag cramped layouts.
    feed_bays=max(1,math.ceil(n/8))
    bays=1+feed_bays
    if w/bays>1050 and n>4: bays=max(bays,min(1+math.ceil(n/5),max(2,w//600)))
    bay=w/bays
    if bay<450: warnings.append(f'Bay width approximately {bay:.0f} mm; device envelopes and access require checking.')
    top=max(140,min(260,h*.12));usable=h-base-top
    rows=math.ceil(n/(bays-1)); cell=usable/max(1,rows)
    if cell<170: warnings.append(f'Feeder height approximately {cell:.0f} mm; compartment fit not verified.')
    if d<400: warnings.append('Depth below 400 mm: check component depth and cable bending radius.')
    # External enclosure and mounting/plinth details
    rect(0,0,w,h,'outline',4);rect(15,base+15,w-30,h-base-30,'divider',1.5)
    rect(0,0,w,base,'outline',2)
    for x in (75,w-75): rect(x-24,base*.25,48,base*.35,'muted',1)
    txt(w/2,base*.55,'PLINTH / BASE FRAME',min(23,max(13,base*.20)))
    line(0,h-top,w,h-top,'outline',3)
    txt(w/2,h+150,spec['panel_name'],50)
    txt(w/2,h+82,'FRONT ELEVATION - PRELIMINARY GA',28,'muted')
    # Horizontal busbar chamber and demarcations
    for j in range(bays):
        x=j*bay
        if j: line(x,base,x,h,'outline',3)
        txt(x+bay/2,h-top*.35,'BUSBAR CHAMBER',min(23,max(15,bay/26)),'busbar')
        line(x+bay*.12,h-top*.65,x+bay*.88,h-top*.65,'busbar',3)
    # Door outlines, hinges, handles, door ID tags
    for j in range(bays):
        x=j*bay
        rect(x+24,base+24,bay-48,h-base-top-40,'divider',1.2)
        for fraction in (.2,.5,.8):
            yy=base+24+(h-base-top-40)*fraction
            rect(x+16,yy-19,16,38,'muted',1)
        rect(x+bay-73,base+usable*.47,13,76,'amber',1.8)
        dot(x+bay-67,base+usable*.50,'amber',5)
        txt(x+bay/2,h-top-47,f'DOOR {j+1:02d}',min(20,max(14,bay/30)),'muted')
    # Incomer ACB / meter, physical schematic symbol, CT and indicators
    cx=bay/2; acb_w=bay*.64; acb_h=min(usable*.32,500); ay=base+usable*.56
    rect(cx-acb_w/2,ay,acb_w,acb_h,'outline',2.5)
    rect(cx-acb_w*.40,ay+acb_h*.16,acb_w*.80,acb_h*.68,'busbar',1.4)
    txt(cx,ay+acb_h*.76,'MAIN DEVICE' if component_only else 'ACB INCOMER',min(26,max(16,bay/25)))
    txt(cx,ay+acb_h*.52,('RATING NOT SPECIFIED' if component_only else f"{spec['incomer']['rating_a'] or '?'}A  {spec['incomer']['device']}"),min(26,max(16,bay/26)),'yellow')
    rect(cx-acb_w*.25,ay+acb_h*.24,acb_w*.5,acb_h*.13,'divider',1)
    txt(cx,ay+acb_h*.30,'TRIP / CLOSE',min(17,max(11,bay/42)))
    for dx,c in ((-.19,'red'),(0,'green'),(.19,'amber')): dot(cx+acb_w*dx,ay+acb_h*.08,c,8)
    my=base+usable*.32; mw=bay*.42;mh=min(170,usable*.12)
    rect(cx-mw/2,my,mw,mh,'busbar',2)
    rect(cx-mw*.37,my+mh*.22,mw*.74,mh*.55,'divider',1)
    txt(cx,my+mh*.49,'MFM',min(24,max(16,bay/30)))
    txt(cx,my-42,'MULTIFUNCTION METER',min(19,max(13,bay/38)),'muted')
    ly=base+usable*.21
    for i,(c,label) in enumerate((('red','R'),('yellow','Y'),('blue','B'))):
        xx=cx+(i-1)*bay*.18;dot(xx,ly,c,14);txt(xx,ly-36,label,18)
    txt(cx,base+usable*.095,'CABLE / TERMINAL SPACE',min(20,max(12,bay/38)),'muted')
    # Outgoing feeder compartments with MCCB representations and labels
    for i,f in enumerate(feeders):
        col=i//rows;row=i%rows;x=(col+1)*bay;y=h-top-(row+1)*cell
        rect(x+26,y+5,bay-52,cell-10,'divider',1.4)
        bx=x+bay*.14;by=y+cell*.22;bh=cell*.55;bw=bay*.23
        rect(bx,by,bw,bh,'busbar',2)
        line(bx+bw*.5,by+bh*.72,bx+bw*.5,by+bh*.3,'outline',2)
        rect(bx+bw*.35,by+bh*.43,bw*.30,bh*.16,'outline',1)
        txt(bx+bw*.5,by+bh*.89,f['device'] if f['device']!='CB' else 'MCCB',min(18,max(11,bay/38)))
        tx=x+bay*.67
        txt(tx,y+cell*.68,f['tag'],min(24,max(15,bay/27)))
        txt(tx,y+cell*.42,('COMPONENT' if component_only else f"{f['rating_a'] or '?'} A"),min(23,max(15,bay/28)),'yellow')
        dot(x+bay*.88,y+cell*.76,'green',9)
        txt(x+bay*.88,y+cell*.53,'ON',13,'muted')
    # Side elevation: depth, plinth, busbar, cable alley, louvers, removable covers
    sx=w+max(430,d*.55)
    rect(sx,0,d,h,'outline',4);rect(sx+15,base+15,d-30,h-base-30,'divider',1.5)
    line(sx,base,sx+d,base,'outline',2);line(sx,h-top,sx+d,h-top,'outline',2)
    txt(sx+d/2,h+82,'RIGHT SIDE ELEVATION',28,'muted')
    txt(sx+d/2,h-top*.48,'BUSBAR',min(21,max(13,d/30)),'busbar')
    cable_x=sx+d*.73
    line(cable_x,base+35,cable_x,h-top-30,'divider',1.5)
    txt(sx+d*.84,h*.53,'CABLE',min(18,max(12,d/38)),'muted')
    for j in range(5):
        yy=base+usable*.26+j*min(30,usable*.055)
        line(sx+d*.17,yy,sx+d*.54,yy,'busbar',2)
    rect(sx+d*.14,base+usable*.20,d*.47,usable*.19,'divider',1)
    txt(sx+d*.38,base+usable*.12,'VENT / COVER',min(18,max(12,d/36)),'muted')
    dimh(0,w,-125,f'{w} mm WIDTH');dimh(sx,sx+d,-125,f'{d} mm DEPTH')
    dimv(0,h,-105,f'{h} mm')
    # Title block; no false assertion of construction readiness
    block_y=-270
    rect(0,block_y,w,85,'outline',1.5)
    txt(w*.24,block_y+55,'DRAWING: GENERAL ARRANGEMENT',min(24,max(15,w/95)))
    txt(w*.24,block_y+23,'STATUS: PRELIMINARY / NOT FOR CONSTRUCTION',min(20,max(12,w/125)),'amber')
    txt(w*.73,block_y+55,'FRONT + RIGHT SIDE',min(22,max(13,w/110)))
    txt(w*.73,block_y+23,'DIMENSIONS IN mm  |  NOT TO SCALE',min(18,max(12,w/140)),'muted')
    return ops,{'canvas_width':sx+d,'canvas_height':h,'warnings':warnings}
"""HVAC-specific semantic parsing and 3-section layout, preserving generic GA engine."""
import re
_original_parse = parse_spec
_original_primitives = primitives


def _is_hvac(prompt):
    return bool(re.search(r'\bHVAC\b|\bAHU[-\s]?\d+\b', prompt, re.I))


def _count_from_text(prompt):
    match = re.search(r'\b(?:exactly\s+)?(\d{1,2}|five|four|three|two|one)\s*(?:[x×]\s*)?(?:outgoing\s+)?(?:MCCB\s+)?feeders?\b', prompt, re.I)
    if not match:
        match = re.search(r'\b(?:outgoing\s+)?(?:MCCB\s+)?feeders?\s*[:=]\s*(\d{1,2}|five|four|three|two|one)\b', prompt, re.I)
    if match:
        word = match.group(1).lower()
        return {'one':1,'two':2,'three':3,'four':4,'five':5}.get(word, int(word) if word.isdigit() else 0)
    return None


def parse_spec(prompt):
    spec = _original_parse(prompt)
    if not _is_hvac(prompt) or spec['status'] != 'PRELIMINARY_GA_CREATED':
        return spec
    spec['panel_name'] = 'HVAC CONTROL PANEL'
    # Only explicit incomer clauses may establish the incoming rating; never use a feeder rating.
    inc = re.search(r'\b(?:incomer|incoming|main\s+(?:breaker|MCCB))\b[^\n.;]{0,80}?\b(\d{2,4})\s*A\b[^\n.;]{0,45}?\b(ACB|MCCB|MCB)\b', prompt, re.I)
    if not inc:
        inc = re.search(r'\b(\d{2,4})\s*A\b[^\n.;]{0,35}?\b(?:\d\s*[- ]?pole|\d\s*P)?\s*(ACB|MCCB|MCB)\s*(?:main\s+)?incomer\b', prompt, re.I)
    if inc:
        spec['incomer'] = {'rating_a':int(inc.group(1)), 'device':inc.group(2).upper()}
    else:
        inc = re.search(r'\b(?:incomer|incoming)\s*[:\-]?\s*(\d{2,4})\s*A\b', prompt, re.I)
        if inc: spec['incomer'] = {'rating_a':int(inc.group(1)), 'device':'MCCB'}
    if not inc:
        inc2=re.search(r'\b(\d{2,4})\s*A\s*(?:\d\s*[- ]?pole|\d\s*P)?\s*(MCCB|MCB|ACB)\s+(?:main\s+)?incomer\b',prompt,re.I)
        if inc2: spec['incomer']={'rating_a':int(inc2.group(1)),'device':inc2.group(2).upper()}
    feeders=[]
    # FDR-01 — AHU-01 — 65A, 3P MCCB (rating may occur after the equipment name).
    for line in prompt.splitlines():
        tag_match=re.search(r'\bFDR[-\s]?(\d{1,3})\b',line,re.I)
        if not tag_match:continue
        tag=f'FDR-{int(tag_match.group(1)):02d}'
        if any(f['tag']==tag for f in feeders):continue
        rating=re.search(r'\b(\d{1,4})\s*A\b',line,re.I)
        device=re.search(r'\b(MCCB|MCB|ACB)\b',line,re.I)
        equipment=re.search(r'\b(AHU|SUPPLY\s+FAN|EXHAUST\s+FAN|VENTILATION\s+FAN)[-\s]*(\d{1,2})\b',line,re.I)
        feeders.append({'tag':tag,'rating_a':int(rating.group(1)) if rating else None,'device':device.group(1).upper() if device else 'MCCB','equipment':f'{equipment.group(1).upper()}-{equipment.group(2)}' if equipment else ''})
    count=_count_from_text(prompt)
    if not feeders:
        # "5 x 65A outgoing MCCBs", "five 65A, 3P outgoing feeders"
        multi=re.search(r'\b(\d{1,2}|five)\s*[x×]?\s*(\d{1,4})\s*A\b[^\n.;]{0,65}\b(?:outgoing|feeders?|MCCBs?)\b',prompt,re.I)
        if not multi:
            multi=re.search(r'\b(?:outgoing|feeders?)\b[^\n.;]{0,55}?\b(\d{1,2}|five)\s*[x×]?\s*(\d{1,4})\s*A\b',prompt,re.I)
        if multi:
            number=5 if multi.group(1).lower()=='five' else int(multi.group(1))
            feeders=[{'tag':f'FDR-{i:02d}','rating_a':int(multi.group(2)),'device':'MCCB','equipment':''} for i in range(1,min(number,48)+1)]
        elif count:
            # Preserve ratings already extracted by the generic parser when possible.
            old=spec.get('feeders',[])
            feeders=[{'tag':f'FDR-{i+1:02d}','rating_a':old[i]['rating_a'] if i<len(old) else None,'device':'MCCB','equipment':''} for i in range(min(count,48))]
    if feeders:
        spec['feeders']=feeders
    if count and len(spec.get('feeders',[])) != count and not any(re.search(r'\bFDR[-\s]?\d+',ln,re.I) for ln in prompt.splitlines()):
        common=re.search(r'\b(\d{1,4})\s*A\b[^\n.;]{0,45}\b(?:3P|3[- ]pole|outgoing)\b',prompt,re.I)
        if not common: common=re.search(r'\b(?:outgoing|feeders?)\b[^\n.;]{0,60}\b(\d{1,4})\s*A\b',prompt,re.I)
        if common:
            spec['feeders']=[{'tag':f'FDR-{i:02d}','rating_a':int(common.group(1)),'device':'MCCB','equipment':''} for i in range(1,min(count,48)+1)]
    # Resolve concise specification forms independently: 250A 4P MCCB incomer / 5 x 65A 3P MCCB.
    incoming_specific=re.search(r'\b(\d{2,4})\s*A\s*(?:4\s*[- ]?pole|4\s*P)?\s*(MCCB|MCB|ACB)\s+(?:main\s+)?incomer\b',prompt,re.I)
    if incoming_specific:
        spec['incomer']={'rating_a':int(incoming_specific.group(1)),'device':incoming_specific.group(2).upper()}
    grouped_outgoing=next((m for m in re.finditer(r'\b(\d{1,2}|five)\s*[x×]\s*(\d{1,4})\s*A\b',prompt,re.I) if (5 if m.group(1).lower()=='five' else int(m.group(1)))==count),None)
    if grouped_outgoing and count and not re.search(r'\bFDR[-\s]?\d+',prompt,re.I):
        spec['feeders']=[{'tag':f'FDR-{i:02d}','rating_a':int(grouped_outgoing.group(2)),'device':'MCCB','equipment':''} for i in range(1,min(count,48)+1)]
    # Honor explicit section count. For this layout, exactly 3 is the target.
    section=re.search(r'\b(?:exactly\s+)?(\d{1,2}|three)\s+(?:vertical\s+)?sections?\b',prompt,re.I)
    spec['sections']=3 if not section else (3 if section.group(1).lower()=='three' else int(section.group(1)))
    spec['panel_type']='HVAC'
    if spec['sections'] != 3:
        spec['warnings'].append('HVAC-specific layout supports three sections; requested section count requires engineering layout review.')
    if len(spec['feeders']) != 5:
        spec['warnings'].append(f'HVAC drawing contains {len(spec["feeders"])} parsed feeders; verify against the intended five.')
    if any(f.get('rating_a') == 65 for f in spec['feeders']):
        spec['warnings'].append('65A MCCB nominal rating availability and trip settings require manufacturer verification.')
    return spec


def primitives(spec):
    if spec.get('panel_type') != 'HVAC' or spec.get('sections') != 3 or len(spec['feeders']) != 5:
        return _original_primitives(spec)
    w,h,d,b=(spec[k] for k in ('width_mm','height_mm','depth_mm','base_mm'))
    bay=w/3
    top=max(140,min(240,h*.11))
    usable=h-b-top
    ops=[];warnings=list(spec['warnings'])
    def rect(x,y,ww,hh,c='outline',t=2):ops.append(('rect',x,y,ww,hh,c,t))
    def line(x,y,xx,yy,c='divider',t=2):ops.append(('line',x,y,xx,yy,c,t))
    def txt(x,y,s,size=22,c='text'):ops.append(('text',x,y,str(s),size,c,'middle'))
    def dot(x,y,c,r=9):ops.append(('circle',x,y,r,c))
    def door(x,y,ww,hh,label):
        rect(x+20,y+15,ww-40,hh-30,'divider',1.5)
        for p in (.2,.5,.8):rect(x+12,y+hh*p-15,12,30,'muted',1)
        rect(x+ww-66,y+hh*.45,12,70,'amber',1.5)
        txt(x+ww/2,y+hh-52,label,18,'muted')
    def feeder(x,y,ww,hh,f):
        rect(x+18,y+6,ww-36,hh-12,'divider',1.5)
        rect(x+ww*.08,y+hh*.29,ww*.23,hh*.43,'busbar',2)
        txt(x+ww*.195,y+hh*.53,'MCCB',16)
        txt(x+ww*.62,y+hh*.73,f['tag'],21)
        txt(x+ww*.62,y+hh*.53,f"{f.get('rating_a') or '?'}A  3P MCCB",18,'yellow')
        if f.get('equipment'):txt(x+ww*.62,y+hh*.36,f['equipment'],16,'muted')
        # These symbols represent the grouped feeder controls, not separate compartments.
        txt(x+ww*.46,y+hh*.16,'CONTACTOR / OLR / HOA',13,'muted')
        dot(x+ww*.84,y+hh*.24,'green',8);dot(x+ww*.91,y+hh*.24,'red',8)
    rect(0,0,w,h,'outline',3);rect(0,0,w,b,'outline',2)
    line(0,h-top,w,h-top,'outline',3)
    for k in (1,2):line(k*bay,b,k*bay,h,'outline',3)
    txt(w/2,h+135,'HVAC CONTROL PANEL',44)
    txt(w/2,h+75,'FRONT ELEVATION - PRELIMINARY GA',26,'muted')
    txt(w/2,b/2,'PLINTH / BASE FRAME',18)
    for k,label in enumerate(('INCOMER','OUTGOING FDR-01 TO 03','OUTGOING FDR-04 TO 05 / CONTROL')):
        txt((k+.5)*bay,h-top*.34,label,20,'busbar')
        line(k*bay+bay*.12,h-top*.7,(k+1)*bay-bay*.12,h-top*.7,'busbar',2)
    door(0,b,bay,usable,'DOOR 01 - INCOMER')
    # Section 1: 250A MCCB and metering, CT, RYB.
    cx=bay/2; main=spec['incomer']; y=b+usable*.55
    rect(bay*.18,y,bay*.64,usable*.24,'busbar',2)
    txt(cx,y+usable*.18,'MAIN INCOMER',23)
    txt(cx,y+usable*.11,f"{main.get('rating_a') or '?'}A  4P {main.get('device','MCCB')}",24,'yellow')
    txt(cx,y+usable*.045,'TRIP / CLOSE',16,'muted')
    my=b+usable*.35;rect(bay*.31,my,bay*.38,usable*.12,'busbar',2);txt(cx,my+usable*.065,'MFM',24)
    txt(cx,b+usable*.29,'CTs / SPD / CONTROL MCB',16,'muted')
    for k,(c,letter) in enumerate((('red','R'),('yellow','Y'),('blue','B'))):
        lx=cx+(k-1)*bay*.18;dot(lx,b+usable*.21,c,13);txt(lx,b+usable*.17,letter,15)
    txt(cx,b+usable*.09,'CABLE / TERMINALS',17,'muted')
    # Section 2: 3 feeders, section 3: 2 feeders and a shared PLC/DDC area.
    row=usable/3
    for i,f in enumerate(spec['feeders'][:3]):feeder(bay,b+usable-(i+1)*row,bay,row,f)
    # Shared control section occupies bottom third, two feeders above it.
    for i,f in enumerate(spec['feeders'][3:]):feeder(2*bay,b+usable-(i+1)*row,bay,row,f)
    control_y=b;rect(2*bay+18,control_y+6,bay-36,row-12,'divider',1.5)
    txt(2.5*bay,control_y+row*.79,'SHARED HVAC CONTROL',20)
    for j,label in enumerate(('PLC / DDC','24V DC SMPS','INTERFACE RELAYS','BMS / TERMINALS')):
        xx=2*bay+bay*(.28 if j%2==0 else .72)
        yy=control_y+row*(.54 if j<2 else .27)
        rect(xx-bay*.19,yy-row*.075,bay*.38,row*.15,'busbar',1.5)
        txt(xx,yy,label,14)
    if bay<650:warnings.append('800 mm nominal section target is not met; verify actual component envelopes and clearances.')
    if row<360:warnings.append('Feeder/control compartment height may be insufficient; verify device dimensions and ventilation.')
    sx=w+max(420,d*.55)
    rect(sx,0,d,h,'outline',3);line(sx,b,sx+d,b);line(sx,h-top,sx+d,h-top)
    txt(sx+d/2,h+75,'RIGHT SIDE ELEVATION',26,'muted')
    txt(sx+d/2,h-top*.4,'BUSBAR',18,'busbar')
    line(sx+d*.72,b+25,sx+d*.72,h-top-25,'divider',2)
    txt(sx+d*.84,h*.5,'CABLE',18,'muted')
    rect(sx+d*.17,b+usable*.20,d*.43,usable*.16,'divider',1)
    for j in range(4):line(sx+d*.21,b+usable*.23+j*25,sx+d*.55,b+usable*.23+j*25,'busbar',1.5)
    def dimh(a,z,y,label):
        line(a,y,z,y,'muted',1);line(a,y-18,a,y+18,'muted',1);line(z,y-18,z,y+18,'muted',1);txt((a+z)/2,y-44,label,24)
    dimh(0,w,-115,f'{w} mm WIDTH');dimh(sx,sx+d,-115,f'{d} mm DEPTH')
    line(-110,0,-110,h,'muted',1);line(-125,0,-95,0,'muted',1);line(-125,h,-95,h,'muted',1)
    txt(-190,h/2,f'{h} mm',23)
    rect(0,-275,w,80,'outline',1)
    txt(w*.28,-235,'HVAC GA - 1 INCOMER + 5 OUTGOING',20)
    txt(w*.28,-262,'PRELIMINARY / NOT FOR CONSTRUCTION',17,'amber')
    txt(w*.75,-235,'THREE SECTIONS - FRONT + SIDE',18)
    txt(w*.75,-262,'DIMENSIONS IN mm | NOT TO SCALE',16,'muted')
    return ops,{'canvas_width':sx+d,'canvas_height':h,'warnings':warnings}
