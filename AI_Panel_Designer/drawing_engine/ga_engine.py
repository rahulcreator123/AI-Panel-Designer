
from __future__ import annotations
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class PanelGeometry:
    width: float; height: float; depth: float; sections: int; base: float; busbar: float; cable: float

def _num(v,d):
    try:
        x=float(v); return x if math.isfinite(x) and x>0 else d
    except (TypeError,ValueError): return d

def geometry_for(package):
    p=package["project"]; feeders=[]
    for row in package.get("circuit_schedule",[]):
        q=max(1,int(row.get("quantity",1) or 1))
        for i in range(q):
            tag=str(row.get("tag","F"))
            feeders.append({"tag":tag if q==1 else f"{tag}-{i+1}","description":row.get("description", ""),"power":row.get("power_kw_per_unit",row.get("total_power_kw","")),"current":row.get("calculated_current_a_per_unit",row.get("calculated_current_a_total",""))})
    w=_num(p.get("enclosure_width_mm"),1200); h=_num(p.get("enclosure_height_mm"),2000); d=_num(p.get("enclosure_depth_mm"),600)
    n=max(1,min(24,int(p.get("section_count") or 2)))
    g=PanelGeometry(w,h,d,n,min(max(h*.10,60),max(60,h*.18)),min(max(h*.13,100),max(100,h*.22)),min(max(w*.16,100),max(100,w*.24)))
    return g,feeders,p

def _layout(g,feeders):
    """Reference-style zones: incomer/vertical busbar, feeder bays, end cable chamber."""
    sw=g.width/g.sections; top=g.height-g.busbar; bottom=g.base
    usable=max(1,top-bottom)
    groups=[[] for _ in range(g.sections)]
    if g.sections == 1:
        target=[0]
    else:
        target=list(range(1,g.sections))
    if not target: target=[0]
    for i,f in enumerate(feeders):
        groups[target[min(len(target)-1, i*len(target)//max(1,len(feeders))) ]].append(f)
    cells=[]
    # The first section has an incoming device bay plus a vertical busbar chamber.
    # The final section reserves a cable chamber. Intermediate sections are feeder bays.
    for si,grp in enumerate(groups):
        if g.sections == 1:
            feeder_x=0; feeder_w=sw*.72
        elif si == 0:
            feeder_x=0; feeder_w=sw*.70
        elif si == g.sections-1:
            feeder_x=si*sw; feeder_w=sw*.72
        else:
            feeder_x=si*sw; feeder_w=sw
        ch=usable/max(1,len(grp))
        for j,f in enumerate(grp):
            cells.append((feeder_x,bottom+j*ch,feeder_w,ch,f))
    return sw,top,usable,cells,groups

def component_schedule(package, feeders, p):
    """Create named, function-labelled indicative devices; never invent ratings."""
    rows=[]
    # Explicit user-entered components are shown verbatim and first.
    for item in p.get("components", []) or []:
        if not isinstance(item, dict):
            continue
        rows.append({
            "tag": str(item.get("tag") or item.get("component_id") or "USER-DEVICE"),
            "name": str(item.get("name") or item.get("description") or item.get("category") or "Electrical component"),
            "function": str(item.get("function") or "Function as specified by customer"),
            "location": str(item.get("location") or item.get("compartment") or "LOCATION TO BE CONFIRMED"),
            "rating": str(item.get("rating") or item.get("rated_current_a") or "NOT PROVIDED"),
            "status": "CUSTOMER SPECIFIED",
        })
    category=str(p.get("category","CUSTOM")).upper()
    supplied_incomer=any(any(k in (str(r.get("name", ""))+" "+str(r.get("function", ""))+" "+str(r.get("location", ""))).lower() for k in ("incomer","incoming","main breaker","main mccb","main acb")) for r in rows)
    if not supplied_incomer:
        rows.append({"tag":"Q0","name":"INCOMER MCCB / ACB" if category in {"PCC","LT_PCC","MDB","SMDB","MCC","APFC"} else "INCOMER ISOLATOR / PROTECTIVE DEVICE",
                     "function":"Main incoming isolation and overcurrent protection", "location":"INCOMER SECTION", "rating":"NOT SELECTED", "status":"TYPE / RATING PENDING"})
    if category in {"MDB","SMDB","DB","LT_PCC","PCC","EB_METERING","MCC"}:
        rows.extend([
            {"tag":"MFM1","name":"MULTIFUNCTION METER","function":"Displays V, A, kW, PF and energy when supported by selected meter","location":"METERING DOOR","rating":"MODEL / INPUTS PENDING","status":"INDICATIVE"},
            {"tag":"CT1-CT3","name":"CURRENT TRANSFORMERS","function":"Provide scaled current signals to metering/protection","location":"INCOMER / BUSBAR COMPARTMENT","rating":"RATIO / CLASS PENDING","status":"INDICATIVE"},
            {"tag":"SS1","name":"METER SELECTOR SWITCH","function":"Selects phase-to-phase / phase-to-neutral voltage measurement","location":"METERING DOOR","rating":"CONTACT SCHEME PENDING","status":"INDICATIVE"},
            {"tag":"HL-R/Y/B","name":"PHASE INDICATION LAMPS","function":"Indicate presence of R, Y and B phases","location":"METERING DOOR","rating":"VOLTAGE / LAMP TYPE PENDING","status":"INDICATIVE"},
        ])
    if category in {"MCC","VFD"}:
        rows.extend([
            {"tag":"KM*","name":"CONTACTOR","function":"Electrically operates motor/load circuit","location":"MOTOR FEEDER COMPARTMENTS","rating":"COIL / UTILIZATION / CURRENT PENDING","status":"INDICATIVE"},
            {"tag":"OLR*","name":"THERMAL / ELECTRONIC OVERLOAD RELAY","function":"Motor overload protection; trip setting must match motor data","location":"MOTOR FEEDER COMPARTMENTS","rating":"SETTING PENDING","status":"INDICATIVE"},
        ])
    for f in feeders:
        desc=str(f.get("description", "")).lower()
        motor=any(word in desc for word in ("motor","pump","fan","compressor","blower"))
        rows.append({"tag":f"QF-{f['tag']}","name":"MPCB / MCCB" if motor else "MCB / MCCB / SWITCH-FUSE (TO BE SELECTED)",
                     "function":"Outgoing short-circuit / overcurrent protection; final device depends on load and coordination study",
                     "location":f"FEEDER BAY {f['tag']}","rating":"NOT SELECTED","status":"TYPE / RATING PENDING"})
        if motor:
            rows.append({"tag":f"KM-{f['tag']}","name":"CONTACTOR","function":"Motor switching", "location":f"FEEDER BAY {f['tag']}","rating":"NOT SELECTED","status":"INDICATIVE"})
            rows.append({"tag":f"OLR-{f['tag']}","name":"OVERLOAD RELAY","function":"Motor overload protection", "location":f"FEEDER BAY {f['tag']}","rating":"SETTING PENDING","status":"INDICATIVE"})
    rows.extend([
        {"tag":"TB1","name":"TERMINAL BLOCKS","function":"Terminate outgoing control / auxiliary conductors","location":"CONTROL / WIRING COMPARTMENT","rating":"TERMINAL TYPE / SIZE PENDING","status":"INDICATIVE"},
        {"tag":"PE","name":"PROTECTIVE EARTH BAR","function":"Protective bonding and PE conductor termination","location":"CABLE CHAMBER / BASE","rating":"SIZING PENDING","status":"INDICATIVE"},
        {"tag":"N","name":"NEUTRAL BAR","function":"Neutral conductor termination where required by system","location":"CABLE CHAMBER","rating":"SIZING PENDING","status":"INDICATIVE"},
    ])
    # Stable unique tags prevent confusing duplicated callouts.
    seen={}; out=[]
    for row in rows:
        tag=row["tag"]
        seen[tag]=seen.get(tag,0)+1
        if seen[tag]>1: row["tag"]=f"{tag}-{seen[tag]}"
        out.append(row)
    return out


def make_ga_pdf(package):
    from io import BytesIO
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A3,landscape
    from reportlab.lib import colors
    g,feeders,p=geometry_for(package); out=BytesIO(); page=landscape(A3); c=canvas.Canvas(out,pagesize=page,pageCompression=1)
    pw,ph=page; margin=34; scale=min(pw*.52/g.width,ph*.68/g.height); fw,fh=g.width*scale,g.height*scale; x0=margin+20; y0=ph*.18
    navy=colors.HexColor("#102A43"); blue=colors.HexColor("#1565C0"); pale=colors.HexColor("#E8F1FB"); orange=colors.HexColor("#D97706")
    c.setFillColor(navy); c.rect(0,ph-72,pw,72,fill=1,stroke=0); c.setFillColor(colors.white); c.setFont("Helvetica-Bold",17); c.drawString(margin,ph-31,"PANEL GENERAL ARRANGEMENT")
    c.setFont("Helvetica",8); c.drawString(margin,ph-48,f'{p.get("customer_name","CUSTOMER NOT SPECIFIED")} | {p.get("project_name","PROJECT")} | {p.get("panel_name","PANEL")} | {p.get("category","CUSTOM")} | {p.get("system_voltage_v","?")} V')
    c.drawRightString(pw-margin,ph-31,"PRELIMINARY • ENGINEERING REVIEW REQUIRED"); c.drawRightString(pw-margin,ph-48,f"ENVELOPE {g.width:g} W × {g.height:g} H × {g.depth:g} D mm")
    c.setFillColor(navy); c.setFont("Helvetica-Bold",10); c.drawString(x0,y0+fh+20,"FRONT ELEVATION")
    sw,top,usable,cells,groups=_layout(g,feeders)
    c.setStrokeColor(navy); c.setLineWidth(1.8); c.rect(x0,y0,fw,fh,fill=0,stroke=1)
    c.setFillColor(colors.HexColor("#DCE6F1")); c.rect(x0,y0,fw,g.base*scale,fill=1,stroke=1)
    c.setFillColor(colors.HexColor("#243B53")); c.setFont("Helvetica-Bold",7); c.drawCentredString(x0+fw/2,y0+g.base*scale*.42,"BASE FRAME")
    c.setFillColor(pale); c.rect(x0,y0+top*scale,fw,g.busbar*scale,fill=1,stroke=1)
    c.setFillColor(blue); c.setFont("Helvetica-Bold",7); c.drawCentredString(x0+fw/2,y0+(top+g.busbar*.52)*scale,"HORIZONTAL BUSBAR CHAMBER")
    for si in range(g.sections):
        sx=x0+si*sw*scale; c.setStrokeColor(colors.HexColor("#486581")); c.setLineWidth(.8)
        if si > 0: c.line(sx,y0+g.base*scale,sx,y0+top*scale)
        c.setFillColor(navy); c.setFont("Helvetica-Bold",7); c.drawCentredString(sx+sw*scale/2,y0+top*scale-10,f"SECTION {si+1}")
        c.setFillColor(colors.HexColor("#D9EAF7")); c.rect(sx,y0+top*scale-17,sw*scale,17,fill=1,stroke=0)
        if g.sections == 1:
            chamber_x=sx+sw*.72*scale; chamber_w=sw*.28*scale; chamber_name="CABLE CHAMBER"
        elif si == 0:
            chamber_x=sx+sw*.70*scale; chamber_w=sw*.30*scale; chamber_name="VERTICAL BUSBAR CHAMBER"
        elif si == g.sections-1:
            chamber_x=sx+sw*.72*scale; chamber_w=sw*.28*scale; chamber_name="CABLE CHAMBER"
        else:
            chamber_w=0
        if chamber_w:
            c.setFillColor(colors.HexColor("#F0F4F8")); c.rect(chamber_x,y0+g.base*scale,chamber_w,(top-g.base)*scale,fill=1,stroke=1)
            c.saveState(); c.translate(chamber_x+chamber_w/2,y0+(top+g.base)*scale/2); c.rotate(90); c.setFillColor(colors.HexColor("#486581")); c.setFont("Helvetica-Bold",6); c.drawCentredString(0,0,chamber_name); c.restoreState()
        if si == 0 and g.sections > 1:
            # Incoming metering and switching equipment, as individual labelled devices.
            ix=sx+sw*.07*scale; iw=sw*.58*scale; iy=y0+g.base*scale+(top-g.base)*scale*.16
            c.setStrokeColor(colors.HexColor("#829AB1")); c.setFillColor(colors.HexColor("#F7FAFC")); c.rect(ix,iy,iw,(top-g.base)*scale*.70,fill=1,stroke=1)
            c.setFillColor(navy); c.setFont("Helvetica-Bold",6); c.drawCentredString(ix+iw/2,iy+(top-g.base)*scale*.66,"INCOMING / METERING BAY")
            # Three phase lamps and two meter windows.
            for j,col in enumerate(("#E74C3C","#F4D03F","#2ECC71")):
                c.setFillColor(colors.HexColor(col)); c.circle(ix+iw*(.25+j*.25),iy+(top-g.base)*scale*.54,3,fill=1,stroke=1)
            for j,label in enumerate(("MFM","V","A","SS")):
                bx=ix+iw*(.08+j*.22); by=iy+(top-g.base)*scale*.34
                c.setFillColor(colors.white); c.setStrokeColor(blue); c.rect(bx,by,iw*.18,12,fill=1,stroke=1)
                c.setFillColor(navy); c.setFont("Helvetica-Bold",5); c.drawCentredString(bx+iw*.09,by+4,label)
            c.setFillColor(navy); c.setFont("Helvetica",5); c.drawCentredString(ix+iw*.50,iy+(top-g.base)*scale*.25,"CT1-CT3 CURRENT TRANSFORMERS")
            # Main incomer symbol; selection remains pending.
            bx=ix+iw*.30; by=iy+(top-g.base)*scale*.12
            c.setStrokeColor(orange); c.rect(bx,by,iw*.40,16,fill=0,stroke=1)
            c.setFillColor(navy); c.setFont("Helvetica-Bold",5); c.drawCentredString(bx+iw*.20,by+5,"Q0 INCOMER")
    for x,y,w,h,f in cells:
        X=x0+x*scale; Y=y0+y*scale; W=w*scale; H=h*scale; c.setFillColor(colors.HexColor("#F7FAFC")); c.setStrokeColor(colors.HexColor("#829AB1")); c.roundRect(X+2,Y+2,max(1,W-4),max(1,H-4),3,fill=1,stroke=1)
        c.setFillColor(colors.HexColor("#0B6E4F")); c.setFont("Helvetica-Bold",max(5,min(8,H*.18))); c.drawString(X+6,Y+H*.65,str(f["tag"])[:24])
        c.setFillColor(colors.HexColor("#334E68")); c.setFont("Helvetica",max(4.5,min(6.5,H*.13))); c.drawString(X+6,Y+H*.40,f'{f["power"]} kW | {f["current"]} A'[:48])
        c.setFillColor(colors.HexColor("#627D98")); c.setFont("Helvetica",max(4,min(5.5,H*.10))); c.drawString(X+6,Y+H*.19,"DEVICE RATINGS PENDING")
        # Simplified front-door device symbols with explicit functional tags.
        desc=str(f.get("description","")).lower(); is_motor=any(k in desc for k in ("motor","pump","fan","compressor","blower"))
        symbol_x=X+W*.68; symbol_y=Y+H*.38
        c.setStrokeColor(blue); c.setFillColor(colors.white); c.rect(symbol_x,symbol_y,max(12,W*.20),max(14,H*.20),fill=1,stroke=1)
        c.setFillColor(navy); c.setFont("Helvetica-Bold",max(4.5,min(6,H*.09))); c.drawCentredString(symbol_x+max(12,W*.20)/2,symbol_y+max(14,H*.20)*.55,"QF")
        device_text="MPCB / MCCB" if is_motor else "MCB / MCCB"
        c.setFillColor(navy); c.setFont("Helvetica-Bold",4.5)
        c.drawString(X+6,Y+H*.105,device_text)
        c.setFont("Helvetica",4.2); c.drawString(X+6,Y+H*.045,"RATING NOT SELECTED")
        if is_motor and H>38:
            c.setStrokeColor(orange); c.rect(symbol_x,symbol_y-max(12,H*.16),max(12,W*.20),max(10,H*.13),fill=0,stroke=1)
            c.setFillColor(navy); c.setFont("Helvetica-Bold",max(4,min(5.5,H*.075))); c.drawCentredString(symbol_x+max(12,W*.20)/2,symbol_y-max(12,H*.16)+3,"KM / OLR")

    if not feeders:
        c.setFillColor(colors.HexColor("#627D98")); c.setFont("Helvetica",8); c.drawCentredString(x0+fw/2,y0+fh*.48,"NO OUTGOING FEEDERS DEFINED")
    c.setStrokeColor(orange); c.setFillColor(colors.HexColor("#92400E")); dy=y0-18; c.line(x0,dy,x0+fw,dy); c.line(x0,dy-4,x0,dy+4); c.line(x0+fw,dy-4,x0+fw,dy+4)
    c.setFont("Helvetica-Bold",7); c.drawCentredString(x0+fw/2,dy-10,f"{g.width:g} mm")
    dx=x0-16; c.line(dx,y0,dx,y0+fh); c.line(dx-4,y0,dx+4,y0); c.line(dx-4,y0+fh,dx+4,y0+fh)
    c.saveState(); c.translate(dx-7,y0+fh/2); c.rotate(90); c.drawCentredString(0,0,f"{g.height:g} mm"); c.restoreState()
    sx=x0+fw+82; ss=min(fh/g.height,(pw-sx-margin)/g.depth); sdw=g.depth*ss; sdh=g.height*ss
    c.setFillColor(navy); c.setFont("Helvetica-Bold",10); c.drawString(sx,y0+sdh+20,"RIGHT SIDE ELEVATION")
    c.setStrokeColor(navy); c.setLineWidth(1.8); c.rect(sx,y0,sdw,sdh,fill=0,stroke=1)
    c.setFillColor(colors.HexColor("#DCE6F1")); c.rect(sx,y0,sdw,g.base*ss,fill=1,stroke=1); c.setFillColor(pale); c.rect(sx,y0+(g.height-g.busbar)*ss,sdw,g.busbar*ss,fill=1,stroke=1)
    c.setFillColor(colors.HexColor("#F0F4F8")); c.rect(sx+sdw*.72,y0+g.base*ss,sdw*.28,(g.height-g.base-g.busbar)*ss,fill=1,stroke=1)
    c.setFillColor(colors.HexColor("#334E68")); c.setFont("Helvetica-Bold",7); c.drawCentredString(sx+sdw/2,y0+sdh*.52,"ENCLOSURE")
    sy=y0-18; c.setStrokeColor(orange); c.line(sx,sy,sx+sdw,sy); c.line(sx,sy-4,sx,sy+4); c.line(sx+sdw,sy-4,sx+sdw,sy+4); c.setFont("Helvetica-Bold",7); c.drawCentredString(sx+sdw/2,sy-10,f"{g.depth:g} mm")
    c.setFillColor(colors.HexColor("#627D98")); c.setFont("Helvetica",6.5); c.drawString(margin,24,"INDICATIVE GENERAL ARRANGEMENT • Verify clearances, thermal design, IP rating, component fit and construction.")
    c.drawRightString(pw-margin,24,"DIMENSIONS IN mm | NOT FOR CONSTRUCTION"); c.showPage()
    # Sheet 2 is a drawing legend, not a report: every device gets a unique tag,
    # full name, purpose, physical location and selection status.
    devices=component_schedule(package,feeders,p)
    c.setFillColor(navy); c.rect(0,ph-58,pw,58,fill=1,stroke=0)
    c.setFillColor(colors.white); c.setFont("Helvetica-Bold",15); c.drawString(margin,ph-28,"COMPONENT IDENTIFICATION & FUNCTION KEY")
    c.setFont("Helvetica",7); c.drawString(margin,ph-43,f"CUSTOMER: {p.get('customer_name','NOT SPECIFIED')} | PROJECT: {p.get('project_name','PROJECT')} | PANEL: {p.get('panel_name','PANEL')}")
    cols=[margin,margin+pw*.25,margin+pw*.48,margin+pw*.73]
    headers=["TAG / DEVICE NAME","FUNCTION / PURPOSE","PHYSICAL LOCATION","RATING / STATUS"]
    y=ph-82
    c.setFillColor(colors.HexColor("#DCE6F1")); c.rect(margin,y-5,pw-2*margin,18,fill=1,stroke=0)
    c.setFillColor(navy); c.setFont("Helvetica-Bold",7)
    for xx,hh in zip(cols,headers): c.drawString(xx,y,hh)
    y-=22
    row_h=22
    for i,dv in enumerate(devices):
        if y < 40:
            c.showPage(); y=ph-45
            c.setFillColor(navy); c.setFont("Helvetica-Bold",13); c.drawString(margin,y,"COMPONENT IDENTIFICATION (CONTINUED)"); y-=25
        if i%2==0:
            c.setFillColor(colors.HexColor("#F1F5F9")); c.rect(margin,y-6,pw-2*margin,row_h,fill=1,stroke=0)
        c.setFillColor(colors.HexColor("#0B6E4F")); c.setFont("Helvetica-Bold",6.5); c.drawString(cols[0],y,dv["tag"][:24])
        c.setFillColor(navy); c.setFont("Helvetica-Bold",6.2); c.drawString(cols[0],y-8,dv["name"][:38])
        c.setFont("Helvetica",5.8); c.drawString(cols[1],y-2,dv["function"][:62])
        c.drawString(cols[2],y-2,dv["location"][:40])
        c.setFillColor(colors.HexColor("#9C2C20")); c.setFont("Helvetica-Bold",5.8); c.drawString(cols[3],y-2,dv["rating"][:35])
        c.setFillColor(navy); c.setFont("Helvetica",5.4); c.drawString(cols[3],y-10,dv["status"][:35])
        y-=row_h
    c.setFillColor(colors.HexColor("#922B21")); c.setFont("Helvetica-Bold",7); c.drawString(margin,25,"PRELIMINARY — DEVICE TYPE / RATINGS MARKED PENDING MUST NOT BE TREATED AS SELECTED OR APPROVED.")
    c.showPage(); c.save(); return out.getvalue()

def make_ga_dxf(package):
    import ezdxf
    from io import StringIO
    g,feeders,p=geometry_for(package); doc=ezdxf.new("R2010"); doc.units=ezdxf.units.MM; doc.header["$INSUNITS"]=4; m=doc.modelspace()
    for n,col in {"OUTLINE":7,"COMPARTMENTS":8,"BUSBAR":5,"CABLE_CHAMBER":4,"FEEDERS":3,"TEXT":7,"DIMENSIONS":30,"WARNING":1,"BASE":9}.items():
        if n not in doc.layers: doc.layers.new(n,dxfattribs={"color":col})
    def line(a,b,l): m.add_line(a,b,dxfattribs={"layer":l})
    def rect(x,y,w,h,l): m.add_lwpolyline([(x,y),(x+w,y),(x+w,y+h),(x,y+h)],close=True,dxfattribs={"layer":l})
    def txt(t,x,y,h=18,l="TEXT",rot=0): m.add_text(str(t)[:120],dxfattribs={"insert":(x,y),"height":h,"layer":l,"rotation":rot})
    def dh(a,b,y,label):
        line((a,y),(b,y),"DIMENSIONS"); line((a,y-12),(a,y+12),"DIMENSIONS"); line((b,y-12),(b,y+12),"DIMENSIONS"); txt(label,(a+b)/2-30,y+18,16,"DIMENSIONS")
    def dv(x,a,b,label):
        line((x,a),(x,b),"DIMENSIONS"); line((x-12,a),(x+12,a),"DIMENSIONS"); line((x-12,b),(x+12,b),"DIMENSIONS"); txt(label,x-28,(a+b)/2,16,"DIMENSIONS",90)
    sw,top,usable,cells,groups=_layout(g,feeders); txt("PANEL GENERAL ARRANGEMENT - FRONT ELEVATION",0,g.height+110,32)
    txt(f'{p.get("panel_name","PANEL")} | {p.get("category","CUSTOM")} | {p.get("system_voltage_v","?")} V',0,g.height+65,20)
    rect(0,0,g.width,g.height,"OUTLINE"); rect(0,0,g.width,g.base,"BASE"); rect(0,top,g.width,g.busbar,"BUSBAR"); txt("HORIZONTAL BUSBAR CHAMBER",g.width*.35,top+g.busbar*.48,18,"BUSBAR")
    for si in range(g.sections):
        x=si*sw
        if si>0: line((x,g.base),(x,top),"COMPARTMENTS")
        txt(f"SECTION {si+1}",x+sw*.35,top-35,20)
        if g.sections==1:
            rect(x+sw*.72,g.base,sw*.28,top-g.base,"CABLE_CHAMBER"); txt("CABLE CHAMBER",x+sw*.78,g.base+(top-g.base)*.5,14,"CABLE_CHAMBER",90)
        elif si==0:
            rect(x+sw*.70,g.base,sw*.30,top-g.base,"BUSBAR"); txt("VERTICAL BUSBAR CHAMBER",x+sw*.76,g.base+(top-g.base)*.5,14,"BUSBAR",90)
            rect(x+sw*.07,g.base+(top-g.base)*.16,sw*.58,(top-g.base)*.70,"COMPARTMENTS")
            txt("INCOMING / METERING BAY",x+sw*.10,top-(top-g.base)*.22,12)
            txt("R Y B PHASE LAMPS",x+sw*.18,top-(top-g.base)*.36,10)
            txt("MFM / AMMETER / VOLTMETER",x+sw*.12,top-(top-g.base)*.46,10)
            txt("Q0 INCOMER - DEVICE NOT SELECTED",x+sw*.12,g.base+(top-g.base)*.22,10,"WARNING")
        elif si==g.sections-1:
            rect(x+sw*.72,g.base,sw*.28,top-g.base,"CABLE_CHAMBER"); txt("CABLE CHAMBER",x+sw*.78,g.base+(top-g.base)*.5,14,"CABLE_CHAMBER",90)

    for x,y,w,h,f in cells:
        rect(x+5,y+5,w-10,h-10,"FEEDERS"); fs=max(10,min(20,h*.16)); txt(f["tag"],x+18,y+h*.72,fs,"FEEDERS"); txt(f'{f["power"]} kW | {f["current"]} A',x+18,y+h*.52,max(9,fs*.72),"FEEDERS"); txt("QF - MCB / MCCB TYPE & RATING PENDING",x+18,y+h*.32,max(8,fs*.55),"WARNING");
        if any(k in str(f.get("description","")).lower() for k in ("motor","pump","fan","compressor","blower")):
            txt("KM CONTACTOR + OLR OVERLOAD RELAY",x+18,y+h*.15,max(8,fs*.5),"COMPONENTS")
    if not feeders: txt("NO OUTGOING FEEDERS DEFINED",g.width*.25,g.height*.45,24)
    dh(0,g.width,-90,f"{g.width:g} mm"); dv(-90,0,g.height,f"{g.height:g} mm")
    txt("INCOMING SUPPLY - RATING NOT SPECIFIED",0,g.height+165,16,"WARNING")
    txt("INCOMER DEVICE - NOT SELECTED",0,g.height+140,16,"WARNING")
    txt("MAIN BUSBAR - RATING NOT ESTABLISHED",0,g.height+115,16,"BUSBAR")
    ox=g.width+max(300,g.width*.18); txt("RIGHT SIDE ELEVATION",ox,g.height+110,32); rect(ox,0,g.depth,g.height,"OUTLINE"); rect(ox,0,g.depth,g.base,"BASE"); rect(ox,g.height-g.busbar,g.depth,g.busbar,"BUSBAR"); rect(ox+g.depth*.72,g.base,g.depth*.28,g.height-g.base-g.busbar,"CABLE_CHAMBER"); txt("ENCLOSURE",ox+g.depth*.2,g.height*.48,18); txt("CABLE",ox+g.depth*.77,g.height*.48,14,"CABLE_CHAMBER",90); dh(ox,ox+g.depth,-90,f"{g.depth:g} mm")
    txt("PRELIMINARY - ENGINEERING REVIEW REQUIRED",0,-180,22,"WARNING"); txt("Indicative arrangement only. Verify equipment fit, clearances, thermal performance, fault withstand and standards.",0,-220,14,"WARNING")
    # Customer/project title block and editable component identification table.
    cx=ox+g.depth+220; cy=g.height+100
    txt(f"CUSTOMER: {p.get('customer_name','NOT SPECIFIED')}",cx,cy,18); cy-=35
    txt(f"PROJECT: {p.get('project_name','PROJECT')} | PANEL: {p.get('panel_name','PANEL')}",cx,cy,14); cy-=45
    txt("COMPONENT IDENTIFICATION / FUNCTION",cx,cy,18); cy-=35
    for dev in component_schedule(package,feeders,p):
        txt(f"{dev['tag']} - {dev['name']}",cx,cy,12,"COMPONENTS"); cy-=18
        txt(f"FUNCTION: {dev['function']}",cx+20,cy,9,"TEXT"); cy-=14
        txt(f"LOCATION: {dev['location']} | {dev['rating']} | {dev['status']}",cx+20,cy,9,"TEXT"); cy-=25
    out=StringIO(); doc.write(out); return out.getvalue().encode("utf-8")
