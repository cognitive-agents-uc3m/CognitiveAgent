const role=location.pathname.startsWith('/alumno')?'alumno':['/control','/revision'].includes(location.pathname)?'control':'profesor';
async function heartbeat(){
  try{await fetch('/api/classroom/presence',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({role}),signal:AbortSignal.timeout(5000)});}catch{}
  setTimeout(heartbeat,5000);
}
heartbeat();
