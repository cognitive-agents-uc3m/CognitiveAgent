from __future__ import annotations
import asyncio
import base64
import importlib.util
import logging
import os
import time
from pathlib import Path
from urllib.parse import urlsplit
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from .dependencies import get_container, session_id_of
from .schemas import session_payload
router = APIRouter(prefix='/api/classroom', tags=['aula remota'])
logger = logging.getLogger(__name__)
@router.get('/sessions/{session_id}/conversation/export')
def export_conversation(session_id:str,container=Depends(get_container)):
    from fastapi.responses import Response
    sid=session_id_of(session_id)
    session=container.sessions.require(sid)
    lines=['Conversación profesor–IA',f'Clase: {session.title or session_id}','']
    for event in container.events.conversation(sid):
        name=event['event']
        text=event.get('text','')
        probability=event.get('jev_probability')
        role='Profesor' if name=='TranscriptFragmentReceived' else 'IA'
        if name=='DeicticExpressionDismissed':
            if not isinstance(probability,(int,float)): continue
            text=f'(No es necesaria una aclaración. Confianza JEV: {round(probability*100)}%)'
        elif name=='ClarificationReady' and isinstance(probability,(int,float)):
            text+=f'\n\n(Confianza JEV: {round(probability*100)}%)'
        elif name=='ClarificationFailed':
            text='No se pudo generar la aclaración.'
        if text: lines.extend([f"[{event.get('occurred_at','')}] {role}:",text,''])
    return Response(content='\n'.join(lines),media_type='text/plain; charset=utf-8',headers={
        'Content-Disposition':'attachment; filename="conversacion-profesor-ia.txt"',
        'Cache-Control':'no-store'})
class ClassroomMedia:
    def __init__(self, vision):
        self.vision = vision
        self.publishers = set()
        self.packets = {}
        self.sequence = 0
        self.controls = {}
        self.devices = {}
        self.presence = {}
    def claim(self, session):
        if session in self.publishers: return False
        self.publishers.add(session)
        return True
    def release(self, session):
        self.publishers.discard(session)
        self.packets.pop(session, None)
    def publish(self, session, jpeg, landmarks):
        self.sequence += 1
        self.packets[session] = dict(sequence=self.sequence, timestamp=time.monotonic(),
            image='data:image/jpeg;base64,'+base64.b64encode(jpeg).decode(), **landmarks)
    def latest(self, session, since=0):
        packet = self.packets.get(session)
        if not packet or time.monotonic()-packet['timestamp'] > 5: return {'connected':False}
        if packet['sequence'] <= since: return {'connected':True, 'unchanged':True}
        return {'connected':True, **{k:v for k,v in packet.items() if k != 'timestamp'}}
    def close(self):
        self.packets.clear()
        self.publishers.clear()
        self.vision.close()
class MediaControl(BaseModel):
    camera: bool | None = None
    audio: bool | None = None
    device_id: str | None = Field(default=None,max_length=256)
    microphone_id: str | None = Field(default=None,max_length=256)
class Presence(BaseModel):
    role: str = Field(pattern='^(profesor|alumno|control)$')
@router.post('/presence')
async def presence(body:Presence,request:Request):
    media=get_media(request.app)
    media.presence[body.role]=time.monotonic()
    return {'ok':True}
@router.get('/status')
async def classroom_status(request:Request,container=Depends(get_container)):
    media=get_media(request.app)
    now=time.monotonic()
    health=container.health() if hasattr(container,'health') else {'ok':True}
    return {'server':True,'health':health,'interfaces':{
        role:{'connected':now-media.presence.get(role,-1000)<20}
        for role in ('profesor','alumno','control')}}
class DeviceInfo(BaseModel):
    device_id: str = Field(max_length=256)
    label: str = Field(max_length=256)
class MediaDevices(BaseModel):
    cameras: list[DeviceInfo] = Field(default_factory=list,max_length=20)
    camera_active: bool = False
    audio_active: bool = False
    error: str = Field(default='',max_length=500)
@router.get('/sessions/{session_id}/control')
async def media_control(session_id:str,request:Request,container=Depends(get_container)):
    container.sessions.require(session_id_of(session_id))
    media=get_media(request.app)
    return {**media.controls.get(session_id,{'camera':False,'audio':False,'device_id':''}),
            'devices':media.devices.get(session_id,{})}
@router.post('/sessions/{session_id}/control')
async def update_media_control(session_id:str,body:MediaControl,request:Request,container=Depends(get_container)):
    session=container.sessions.require(session_id_of(session_id))
    if not session.is_active:
        from fastapi import HTTPException
        raise HTTPException(status_code=409,detail='La clase ha finalizado.')
    media=get_media(request.app)
    state=media.controls.setdefault(session_id,{'camera':False,'audio':False,'device_id':''})
    state.update(body.model_dump(exclude_none=True))
    return {**state,'devices':media.devices.get(session_id,{})}
@router.post('/sessions/{session_id}/devices')
async def report_media_devices(session_id:str,body:MediaDevices,request:Request,container=Depends(get_container)):
    container.sessions.require(session_id_of(session_id))
    get_media(request.app).devices[session_id]=body.model_dump()
    return {'ok':True}
@router.websocket('/student-stream')
async def student_stream(websocket:WebSocket,session_hash:str,kind:str='queue'):
    origin=websocket.headers.get('origin')
    if origin and urlsplit(origin).netloc!=websocket.headers.get('host'):
        await websocket.close(code=1008);return
    if kind not in {'queue','heartbeat'} or len(session_hash)>128:
        await websocket.close(code=1008);return
    import httpx
    from urllib.parse import quote
    base=os.environ.get('COGNITIVE_AGENT_STUDENT_BASE_URL','http://alumno:7861')
    route='/gradio_api/queue/data' if kind=='queue' else '/gradio_api/heartbeat/'+quote(session_hash,safe='')
    await websocket.accept()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90,read=None)) as client:
            async with client.stream('GET',base+route,params={'session_hash':session_hash}) as response:
                response.raise_for_status()
                async for chunk in response.aiter_bytes():
                    await websocket.send_bytes(chunk)
    except (WebSocketDisconnect,RuntimeError,httpx.HTTPError):
        pass
    finally:
        try:await websocket.close()
        except RuntimeError:pass
def get_media(app):
    if getattr(app.state,'classroom_media',None) is None:
        root = Path(os.environ.get('COGNITIVE_AGENT_GESTURES_SRC',
            str(Path(__file__).resolve().parents[5]/'modulo_gestos'/'src')))
        spec = importlib.util.spec_from_file_location('classroom_vision',root/'server'/'vision.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        app.state.classroom_media = ClassroomMedia(module.RemoteVision(
            os.environ.get('COGNITIVE_AGENT_GESTURE_MODELS','/opt/gesture-models')))
    return app.state.classroom_media
@router.get('/sessions')
def sessions(container=Depends(get_container)):
    active = sorted(container.sessions.list_active(),key=lambda s:s.started_at,reverse=True)
    return {'sessions':[session_payload(container.get_session.execute(s.session_id)) for s in active]}
@router.get('/sessions/{session_id}/camera')
async def camera(session_id:str, request:Request, since:int=0, container=Depends(get_container)):
    container.sessions.require(session_id_of(session_id))
    return get_media(request.app).latest(session_id,since)
@router.websocket('/sessions/{session_id}/camera')
async def camera_upload(websocket:WebSocket, session_id:str):
    origin = websocket.headers.get('origin')
    if origin and urlsplit(origin).netloc != websocket.headers.get('host'):
        await websocket.close(code=1008); return
    container = websocket.app.state.container
    session = container.sessions.get(session_id_of(session_id))
    if session is None or not session.is_active:
        await websocket.close(code=1008); return
    media = get_media(websocket.app)
    if not media.claim(session_id):
        await websocket.accept()
        await websocket.send_json({'error':'Ya hay un equipo compartiendo cámara en esta clase.'})
        await websocket.close(code=1008); return
    await websocket.accept()
    try:
        while True:
            jpeg = await asyncio.wait_for(websocket.receive_bytes(),timeout=20)
            if len(jpeg)>512_000:
                await websocket.send_json({'error':'Fotograma demasiado grande.'}); continue
            session = container.sessions.get(session_id_of(session_id))
            if session is None or not session.is_active: break
            try:
                landmarks = await asyncio.to_thread(media.vision.detect,jpeg)
            except Exception:
                logger.exception('Error de inferencia en la cámara remota')
                await websocket.send_json({'error':'No se pudo procesar la cámara en el servidor.'}); continue
            media.publish(session_id,jpeg,landmarks)
            await websocket.send_json({'ok':True})
    except (WebSocketDisconnect,asyncio.TimeoutError):
        pass
    finally:
        media.release(session_id)
        try: await websocket.close()
        except RuntimeError: pass
