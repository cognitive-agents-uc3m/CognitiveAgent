from __future__ import annotations
import re
import time
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from .dependencies import get_container, session_id_of
router=APIRouter(prefix='/api/pizarra',tags=['pizarra'])
class Point(BaseModel):
    x:float=Field(ge=0,le=1)
    y:float=Field(ge=0,le=1)
class Pointer(Point):
    source:str=Field(pattern='^(manual|gesture)$')
class Board(BaseModel):
    corners:list[Point]=Field(default_factory=list,max_length=4)
    pointer:Pointer|None=None
@router.put('/sessions/{session_id}/board')
def configure_board(session_id:str,body:Board,container=Depends(get_container)):
    container.sessions.require(session_id_of(session_id))
    if len(body.corners) not in (0,4):raise HTTPException(status_code=422,detail='Marca las cuatro esquinas de la pizarra.')
    data=body.model_dump()
    data['pointer_at']=time.monotonic()
    container.snapshots.configure_board(session_id,data)
    return {'ok':True}
@router.get('/sessions/{session_id}/pending')
def pending(session_id:str,container=Depends(get_container)):
    container.sessions.require(session_id_of(session_id))
    return {'requests':container.snapshots.pending(session_id)}
@router.post('/sessions/{session_id}/captures/{request_id}')
async def capture(session_id:str,request_id:str,file:UploadFile=File(...),container=Depends(get_container)):
    container.sessions.require(session_id_of(session_id))
    data=await file.read(5_000_001)
    if len(data)>5_000_000:raise HTTPException(status_code=413,detail='La fotografía supera 5 MB.')
    try:accepted=container.snapshots.resolve(session_id,request_id,data)
    except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc)) from exc
    if not accepted:raise HTTPException(status_code=409,detail='La solicitud de foto ya no está pendiente.')
    return {'ok':True}
@router.get('/review')
def review(session_id:str|None=None,container=Depends(get_container)):
    if session_id:container.sessions.require(session_id_of(session_id))
    return {'records':container.snapshots.records(session_id)}
@router.get('/review/{record_id}/{name}')
def review_image(record_id:str,name:str,container=Depends(get_container)):
    if not re.fullmatch(r'[a-f0-9]{32}',record_id) or not re.fullmatch(r'(original|gemini-[01])\.jpg',name):
        raise HTTPException(status_code=404,detail='Imagen no encontrada.')
    path=container.snapshots.directory/record_id/name
    if not path.is_file():raise HTTPException(status_code=404,detail='Imagen no encontrada.')
    return FileResponse(path,media_type='image/jpeg',headers={'Cache-Control':'private, no-store'})
