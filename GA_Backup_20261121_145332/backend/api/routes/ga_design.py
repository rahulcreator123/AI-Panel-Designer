"""Independent, dimension-driven GA design workflow (no fabricated load values)."""
from __future__ import annotations
import json
import uuid
from pathlib import Path
from io import BytesIO
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from drawing_engine.dynamic_ga import parse_spec, geometry, make_svg, make_pdf, make_dxf

router=APIRouter()
STORE=Path(__file__).resolve().parents[3]/'projects'/'ga_designs'
class Prompt(BaseModel):
    prompt:str=Field(min_length=10,max_length=10000)

def _load(pid):
    try: uuid.UUID(pid)
    except (ValueError,AttributeError):raise HTTPException(404,'GA design not found')
    path=STORE/(pid+'.json')
    if not path.is_file():raise HTTPException(404,'GA design not found')
    return json.loads(path.read_text(encoding='utf-8'))

@router.post('/design-from-prompt')
def create_ga(req:Prompt):
    try: spec=parse_spec(req.prompt)
    except ValueError as exc:raise HTTPException(422,str(exc))
    if spec['status']=='NEEDS_INFORMATION':return spec
    pid=str(uuid.uuid4());spec['project_id']=pid
    spec['warnings']=geometry(spec)['warnings']
    STORE.mkdir(parents=True,exist_ok=True)
    (STORE/(pid+'.json')).write_text(json.dumps(spec,indent=2),encoding='utf-8')
    return {'status':'PRELIMINARY_GA_CREATED','project':spec,'svg_url':f'/api/ga/designs/{pid}/drawing.svg','outputs':{'pdf':f'/api/ga/designs/{pid}/export/pdf','dxf':f'/api/ga/designs/{pid}/export/dxf'},'warnings':spec['warnings']}

@router.get('/designs/{pid}')
def get_ga(pid:str):return _load(pid)

@router.get('/designs/{pid}/drawing.svg')
def svg(pid:str):return Response(make_svg(_load(pid)),media_type='image/svg+xml')

@router.get('/designs/{pid}/export/{fmt}')
def export(pid:str,fmt:str):
    spec=_load(pid)
    if fmt=='pdf':data=make_pdf(spec);media='application/pdf'
    elif fmt=='dxf':data=make_dxf(spec);media='application/dxf'
    else:raise HTTPException(422,'Only PDF and DXF GA exports are supported')
    return StreamingResponse(BytesIO(data),media_type=media,headers={'Content-Disposition':f'attachment; filename="{pid}_GA.{fmt}"'})
