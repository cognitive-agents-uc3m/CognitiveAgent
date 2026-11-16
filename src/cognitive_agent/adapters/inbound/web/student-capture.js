import {createRemoteAudio} from './remote-audio.js?v=restore-audio-1';
let sessionId='',microphone=null,recorder=null;
let audioReady=false,lastError='';
let microphoneId='';
let releaseMicrophone=null;
async function claimMicrophone(){
  if(!navigator.locks)return true;
  return new Promise(resolve=>{
    navigator.locks.request('cognitive-agent-microphone',{ifAvailable:true},async lock=>{
      if(!lock){resolve(false);return;}
      await new Promise(release=>{releaseMicrophone=release;resolve(true);});
    }).catch(()=>resolve(false));
  });
}
async function api(path,body){
  const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!r.ok){const error=await r.json().catch(()=>({}));throw new Error(error.detail||'No se pudo conectar con el servidor del aula.');}return r.json();
}
function current(path){return `/api/classroom/sessions/${sessionId}/${path}`;}
async function report(){
  if(!sessionId)return;
  await api(current('devices'),{cameras:[],camera_active:false,audio_active:audioReady,error:lastError});
}
async function stopAudio(){const previous=recorder;recorder=null;const pending=previous?.stop();microphone?.getTracks().forEach(t=>t.stop());microphone=null;try{await pending;}finally{audioReady=false;releaseMicrophone?.();releaseMicrophone=null;}}
async function startAudio(selected){
  if(!await claimMicrophone()){lastError='El micrófono ya está abierto en otra pestaña de este navegador.';return;}
  lastError='';
  try{
  microphone=await navigator.mediaDevices.getUserMedia({video:false,audio:{...(selected?{deviceId:{exact:selected}}:{}),echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
  microphoneId=selected;
  recorder=createRemoteAudio(microphone,sessionId,message=>{
    if(/error|no se pudo/i.test(message)){lastError=message;report().catch(()=>{});}
  });
  const active=recorder;
  recorder.start().then(()=>{if(recorder===active){audioReady=true;report();}}).catch(error=>{lastError=error.message;stopAudio().then(report);});
  }catch(error){await stopAudio();throw error;}
}
async function tick(){
  try{
    const sessions=await api('/api/classroom/sessions');
    const next=sessions.sessions[0]?.session_id||'';
    if(next!==sessionId){await stopAudio();sessionId=next;lastError='';}
    if(!sessionId)return;
    const control=await api(current('control'));
    if(!control.audio&&microphone)await stopAudio();
    if(microphone&&microphoneId!==(control.microphone_id||''))await stopAudio();
    if(control.audio&&!microphone)await startAudio(control.microphone_id||'');
    await report();
  }catch(error){lastError=error.message;try{await report();}catch{}}
  finally{setTimeout(tick,1000);}
}
for(const event of ['pointerdown','keydown'])document.addEventListener(event,()=>recorder?.resume(),{capture:true});
window.ClassroomDevices={async requestPermissions(){
  if(!sessionId)throw Error('Inicia primero una clase desde la interfaz del profesor.');
  lastError='';await report();
  if(!microphone){const permission=await navigator.mediaDevices.getUserMedia({video:false,audio:true});permission.getTracks().forEach(t=>t.stop());}
}};
window.addEventListener('pagehide',()=>{microphone?.getTracks().forEach(t=>t.stop());releaseMicrophone?.();});
tick();
