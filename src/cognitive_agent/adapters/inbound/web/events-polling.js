(() => {
  if(!location.hostname.endsWith('.trycloudflare.com'))return;
  const cursors=new Map();
  window.ClassroomPollingEvents=class {
    constructor(url){
      this.url=url.replace(/\/events\/stream$/,'/events/recent');
      this.handlers=new Map();this.closed=false;this.controller=null;
      this.timer=setTimeout(()=>this.poll(),0);
    }
    addEventListener(name,handler){
      if(!this.handlers.has(name))this.handlers.set(name,[]);
      this.handlers.get(name).push(handler);
    }
    async poll(){
      if(this.closed)return;
      try{
        this.controller=new AbortController();
        const response=await fetch(`${this.url}?since=${cursors.get(this.url)||0}`,{cache:'no-store',signal:this.controller.signal});
        if(!response.ok)throw new Error('No se pudieron consultar los eventos.');
        const result=await response.json();
        if(this.closed)return;
        this.onopen?.();
        for(const event of result.events){
          for(const handler of this.handlers.get(event.event)||[]){
            try{handler({data:JSON.stringify(event)});}catch(error){console.error(error);}
          }
        }
        cursors.set(this.url,result.next);
      }catch(error){if(!this.closed)this.onerror?.(error);}
      if(!this.closed)this.timer=setTimeout(()=>this.poll(),1000);
    }
    close(){this.closed=true;clearTimeout(this.timer);this.controller?.abort();}
  };
})();
