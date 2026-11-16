(() => {
  const originalFetch=window.fetch.bind(window);
  window.fetch=(input,init)=>{
    const request=input instanceof Request?input:new Request(input,init);
    const url=new URL(request.url,location.href);
    const queue=url.pathname.endsWith('/gradio_api/queue/data');
    const heartbeat=/\/gradio_api\/heartbeat\//.test(url.pathname);
    if(url.origin!==location.origin||(!queue&&!heartbeat))return originalFetch(input,init);
    const hash=queue?url.searchParams.get('session_hash'):decodeURIComponent(url.pathname.split('/').pop());
    if(!hash)return originalFetch(input,init);
    return new Promise((resolve,reject)=>{
      const target=new URL('/api/classroom/student-stream',location.href);
      target.protocol=location.protocol==='https:'?'wss:':'ws:';
      target.searchParams.set('session_hash',hash);target.searchParams.set('kind',queue?'queue':'heartbeat');
      const ws=new WebSocket(target);ws.binaryType='arraybuffer';
      let controller,opened=false,ended=false;
      const finish=()=>{if(!ended){ended=true;try{controller?.close();}catch{}}};
      const body=new ReadableStream({start(c){controller=c;},cancel(){ended=true;ws.close();}});
      ws.onopen=()=>{opened=true;resolve(new Response(body,{status:200,headers:{'Content-Type':'text/event-stream'}}));};
      ws.onmessage=e=>{if(!ended)controller.enqueue(typeof e.data==='string'?new TextEncoder().encode(e.data):new Uint8Array(e.data));};
      ws.onerror=()=>{if(!opened)reject(new TypeError('No se pudo conectar con la interfaz del alumno.'));else if(!ended){ended=true;controller.error(new TypeError('Se perdió la conexión.'));}};
      ws.onclose=finish;
      request.signal.addEventListener('abort',()=>{ws.close();finish();},{once:true});
      if(request.signal.aborted){ws.close();finish();reject(new DOMException('Abortado','AbortError'));}
    });
  };
})();
