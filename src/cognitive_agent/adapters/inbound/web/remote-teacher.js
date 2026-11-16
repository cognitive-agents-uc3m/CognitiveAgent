export function configureRemoteTeacher() {
  const video=document.getElementById('gesture-video');
  const image=document.createElement('img');
  image.id=video.id; image.alt='';image.setAttribute('aria-label','Cámara del profesor');
  image.style.cssText=video.style.cssText;
  image.style.visibility='hidden';
  image.addEventListener('load',()=>{image.style.visibility='visible';});
  video.replaceWith(image);
  configureRemoteAudio();
}
export function configureRemoteAudio() {
  window.RemoteClassroomAudio={
    async toggle(sessionId){
      const state=await mediaControl(sessionId);const active=!state.audio;
      await mediaControl(sessionId,{audio:active});
      document.getElementById('auto-btn').setAttribute('aria-pressed',String(active));
      document.getElementById('auto-btn-text').textContent=active?'Grabando...':'Comenzar grabación';
      document.getElementById('auto-status').textContent=active?'Esperando al micrófono…':'';
      if(!active){for(let i=0;i<30;i++){if(!(await mediaControl(sessionId)).devices.audio_active)break;await new Promise(r=>setTimeout(r,500));}}
      return active;
    },
    stopAll(sessionId){return mediaControl(sessionId,{camera:false,audio:false});}
  };
}
export async function mediaControl(sessionId,body){
  const r=await fetch(`/api/classroom/sessions/${sessionId}/control`,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!r.ok)throw new Error('No se pudo conectar con los dispositivos del panel de revisi?n.');return r.json();
}
