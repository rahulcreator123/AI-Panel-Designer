from io import StringIO
import ezdxf
from fastapi.testclient import TestClient
from backend.main import app
from drawing_engine.dynamic_ga import parse_spec, geometry, make_svg, make_pdf, make_dxf

client=TestClient(app)

def test_different_sizes_and_counts():
    for w,h,d,n in [(2400,2200,800,8),(1200,1800,600,3),(3600,2400,1000,16)]:
        s=parse_spec(f'Draw EB panel {w} x {h} x {d} mm, {n} outgoing feeders')
        assert s['width_mm']==w and s['height_mm']==h and s['depth_mm']==d
        assert len(s['feeders'])==n
        assert str(w) in make_svg(s)
        assert make_pdf(s).startswith(b'%PDF')
        doc=ezdxf.read(StringIO(make_dxf(s).decode('utf-8')))
        assert doc.header['$INSUNITS']==4
        assert len(doc.modelspace())>n

def test_no_load_data_needed():
    r=client.post('/api/ga/design-from-prompt',json={'prompt':'EB panel 2400 x 2200 x 800 mm, 630A ACB, feeders: 250A, 160A, 63A x2'})
    assert r.status_code==200,r.text
    data=r.json();assert data['status']=='PRELIMINARY_GA_CREATED'
    assert len(data['project']['feeders'])==4
    for fmt,signature in [('pdf',b'%PDF'),('dxf',b'  0')]:
        exported=client.get(data['outputs'][fmt]);assert exported.status_code==200
        if fmt=='pdf':assert exported.content.startswith(signature)
    assert client.get(data['svg_url']).status_code==200

def test_missing_dimensions():
    s=parse_spec('Draw EB panel with 630A ACB and 8 outgoing feeders')
    assert s['status']=='NEEDS_INFORMATION'
    assert 'width_mm' in s['missing_inputs']


def test_hvac_exact_three_sections_and_five_feeders():
    prompt = '''HVAC Control Panel width 2400 mm height 2200 mm depth 800 mm.
    Exactly 3 vertical sections. 1 x 250A 4P MCCB incomer.
    Exactly 5 outgoing feeders. 5 x 65A 3P MCCB.
    FDR-01 AHU-01 65A 3P MCCB
    FDR-02 AHU-02 65A 3P MCCB
    FDR-03 SUPPLY FAN-01 65A 3P MCCB
    FDR-04 EXHAUST FAN-01 65A 3P MCCB
    FDR-05 VENTILATION FAN-01 65A 3P MCCB'''
    spec=parse_spec(prompt)
    assert spec['incomer']['rating_a']==250
    assert spec['sections']==3
    assert len(spec['feeders'])==5
    assert all(f['rating_a']==65 for f in spec['feeders'])
    svg=make_svg(spec)
    assert 'DOOR 01 - INCOMER' in svg
    assert 'SHARED HVAC CONTROL' in svg
    assert '250A  4P MCCB' in svg
    assert svg.count('65A  3P MCCB')==5
    assert 'DOOR 07' not in svg
    assert make_pdf(spec).startswith(b'%PDF')
    assert len(make_dxf(spec))>1000
