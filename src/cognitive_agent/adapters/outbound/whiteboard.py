from __future__ import annotations
import json
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from cognitive_agent.application.dto import GeneratedClarification
from cognitive_agent.domain.errors import ClarificationGenerationFailed
from cognitive_agent.domain.value_objects.deictic import DeicticDetection
from modulo_pizarra.pizarra import BoardPointer, WhiteboardClarifier, open_frame
@dataclass
class CaptureRequest:
    request_id: str
    session_id: str
    created_at: float
    ready: threading.Event
    frame: bytes | None = None
    board: dict | None = None
class SnapshotStore:
    def __init__(self, directory: Path, timeout: float = 8):
        self.directory=Path(directory)
        self.directory.mkdir(parents=True,exist_ok=True)
        self.timeout=timeout
        self._pending={}
        self._boards={}
        self._lock=threading.RLock()
    def configure_board(self, session_id, board):
        with self._lock:self._boards[session_id]=board
    def capture(self, session_id):
        item=CaptureRequest(uuid.uuid4().hex,session_id,time.monotonic(),threading.Event())
        with self._lock:self._pending[item.request_id]=item
        try:
            if not item.ready.wait(self.timeout):
                raise ClarificationGenerationFailed('No llegó la foto. Activa la cámara en la página del profesor y mantén esa pestaña visible.')
            return item
        finally:
            with self._lock:self._pending.pop(item.request_id,None)
    def pending(self, session_id):
        with self._lock:
            return [{'request_id':r.request_id} for r in self._pending.values() if r.session_id==session_id and not r.ready.is_set()]
    def resolve(self, session_id, request_id, frame):
        image=open_frame(frame)
        if image.width*image.height>8_500_000:raise ValueError('La fotografía supera la resolución permitida.')
        with self._lock:
            item=self._pending.get(request_id)
            if not item or item.session_id!=session_id or item.ready.is_set():return False
            item.frame=frame
            item.board=dict(self._boards.get(session_id,{}))
            if item.board.get('pointer_at',0)<time.monotonic()-2:item.board.pop('pointer',None)
            item.ready.set()
            return True
    def save(self, item, record, images=None):
        folder=self.directory/item.request_id
        folder.mkdir(exist_ok=True)
        if item.frame:(folder/'original.jpg').write_bytes(item.frame)
        previous=json.loads((folder/'record.json').read_text(encoding='utf-8')) if (folder/'record.json').exists() else {}
        if images is not None:
            for i,image in enumerate(images):(folder/f'gemini-{i}.jpg').write_bytes(image)
        names=previous.get('images',[]) if images is None else [f'gemini-{i}.jpg' for i in range(len(images))]
        record={**record,'id':item.request_id,'session_id':item.session_id,'images':names}
        temporary=folder/'record.tmp'
        temporary.write_text(json.dumps(record,ensure_ascii=False),encoding='utf-8')
        temporary.replace(folder/'record.json')
    def records(self, session_id=None):
        result=[]
        for path in sorted(self.directory.glob('*/record.json'),key=lambda p:p.stat().st_mtime,reverse=True):
            record=json.loads(path.read_text(encoding='utf-8'))
            if not session_id or record['session_id']==session_id:result.append(record)
            if len(result)>=100:break
        return result
class ClarificationModeStore:
    """Modo elegido por el profesor en /profesor para cada clase.

    "diapositiva" (por defecto) es el comportamiento automatico de siempre; "pizarra"
    obliga a aclarar desde la foto de la camara aunque haya PDF. Solo cambia de donde sale
    la aclaracion: la diapositiva actual, la proyeccion y los apuntes siguen igual."""
    MODOS=('diapositiva','pizarra')
    def __init__(self):
        self._modos={}
        self._lock=threading.Lock()
    def get(self, session_id):
        with self._lock:return self._modos.get(str(session_id),'diapositiva')
    def set(self, session_id, mode):
        if mode not in self.MODOS:raise ValueError(f'Modo desconocido: {mode}')
        with self._lock:
            anterior=self._modos.get(str(session_id),'diapositiva')
            self._modos[str(session_id)]=mode
        return anterior
class ModeRoutingClarificationGenerator:
    name='mode-routing'
    def __init__(self, slides, photo, mode_of=None, question=None):
        self.slides=slides
        self.photo=photo
        self.mode_of=mode_of
        self.question=question
    def generate(self, context):
        # Pregunta escrita por el alumno: generador propio (imagen + pregunta).
        if self.question is not None and getattr(context,'student_question',''):
            return self.question.generate(context)
        # Modo Pizarra elegido por el profesor: siempre desde la foto de la camara.
        if self.mode_of is not None and self.mode_of(context.session_id.value)=='pizarra':
            return self.photo.generate(context)
        # Con descripcion lista se aclara desde el PDF; sin ella, desde la foto de la camara.
        return (self.slides if context.slide_description else self.photo).generate(context)
class KnownDetection:
    def __init__(self, expression):self.expression=expression
    def detect(self,*args,**kwargs):
        return DeicticDetection(expressions=(self.expression,) if self.expression else (),detector='deteccion-confirmada')
class PhotoClarificationGenerator:
    name='gemini-photo'
    def __init__(self, snapshots, vision, max_words=30):
        self.snapshots=snapshots
        self.vision=vision
        self.max_words=max_words
    def generate(self, context):
        pedida=time.monotonic()
        item=self.snapshots.capture(context.session_id.value)
        record={'utterance':context.utterance,'created_at':time.time(),'status':'processing','clarification':'','error':'',
                'clarification_id':context.clarification_id,'capture_ms':int((time.monotonic()-pedida)*1000)}
        self.snapshots.save(item,record)
        try:
            image=open_frame(item.frame)
            board=item.board or {}
            corners=board.get('corners')
            if corners:
                corners=[(p['x']*image.width,p['y']*image.height) for p in corners]
            else:corners=[(0,0),(image.width,0),(image.width,image.height),(0,image.height)]
            pointer=BoardPointer(**board['pointer']) if board.get('pointer') else None
            clarifier=WhiteboardClarifier(detector=KnownDetection(context.expression),vision=self.vision,max_words=self.max_words)
            result=clarifier.clarify(frame=item.frame,corners=corners,utterance=context.utterance,pointer=pointer,context=context.recent_context,subject=context.subject)
            record.update(status='ready' if result.text else 'error',clarification=result.text,error=result.error or result.skipped,prompt=result.prompt,model=result.model,latency_ms=result.latency_ms,input_tokens=result.input_tokens,output_tokens=result.output_tokens)
            self.snapshots.save(item,record,result.images)
            if not result.text:raise ClarificationGenerationFailed(result.error or result.skipped)
            return GeneratedClarification(text=result.text,model=result.model,prompt_version='aclaracion_pizarra.v1',input_tokens=result.input_tokens,output_tokens=result.output_tokens,latency_ms=result.latency_ms)
        except Exception as exc:
            record.update(status='error',error=str(exc))
            self.snapshots.save(item,record)
            raise
