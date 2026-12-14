const el = id => document.getElementById(id);
const examples = {
  'Mixed traffic': 'A bus cruises 45 m ahead of Ego in the left lane at 72 km/h. A truck trails Ego by 30 m in the right lane at 60 km/h. Ego stays in the middle lane at 65 km/h.',
  'Highway cut-in': 'Ego travels at 100 km/h in the middle lane of a three-lane highway. A car 100 m ahead in the right lane merges into the middle lane after 5 seconds and slows to 92 km/h.',
  'Lead braking': 'Two cars travel ahead of Ego in different lanes at 85 km/h. After 4 seconds the left car brakes hard while the other car maintains its speed.'
};
const files = {'scenario.xosc':'OpenSCENARIO', 'road.xodr':'OpenDRIVE'};
let active, previewToken = 0;
function node(tag, text, className) {
  const item=document.createElement(tag);
  if (text) item.textContent=text;
  if (className) item.className=className;
  return item;
}
function selectExample() {
  for (const b of el('examples').children)
    b.setAttribute('aria-pressed',String(examples[b.textContent]===el('prompt').value));
}
for (const [label,text] of Object.entries(examples)) {
  const button=node('button',label);
  button.type='button';
  button.onclick=()=>{el('prompt').value=text; selectExample();};
  el('examples').append(button);
}
el('prompt').oninput=selectExample;
el('version').onchange=()=>el('standard').textContent='OpenSCENARIO '+el('version').value;
async function request(path, options) {
  const response=await fetch(path,{signal:AbortSignal.timeout(30000),...options});
  if (!response.ok) throw Error(response.status===429 ? 'The worker is busy. Please try again shortly.' : 'The request could not be completed.');
  return response;
}
function badge(message, style='') {
  el('state').textContent=message;
  el('state').className='pill '+style;
}
function progress(stage,failed=false) {
  const pos={queued:0,retrieve:0,generate:0,repair:0,validate:1,simulate:2,assess:3,complete:4}[stage] ?? 0;
  el('progress').value=pos;
  el('percent').value=(pos*25)+'%';
  [...el('steps').children].forEach((item,i)=>{
    item.className=i<pos?'done':i===pos?(failed?'failed':'active'):'';
  });
}
function tab(xml) {
  el('visual').hidden=xml;
  el('source').hidden=!xml;
  el('simulation').setAttribute('aria-pressed',String(!xml));
  el('xml').setAttribute('aria-pressed',String(xml));
}
el('simulation').onclick=()=>tab(false);
el('xml').onclick=()=>tab(true);
function filePath(name) {return '/api/runs/'+active.id+'/files/'+name;}
async function preview(name) {
  const token=++previewToken;
  el('scenario').setAttribute('aria-pressed',String(name==='scenario.xosc'));
  el('road').setAttribute('aria-pressed',String(name==='road.xodr'));
  el('code').textContent='Loading…';
  try {
    const content=await (await request(filePath(name))).text();
    if (token===previewToken) {
      el('code').textContent=content;
      el('code').parentElement.scrollTo(0,0);
    }
  } catch(error) {
    if (token===previewToken) el('code').textContent=error.message;
  }
}
function downloads() {
  el('downloads').replaceChildren();
  for (const [name,standard] of Object.entries(files)) {
    const file=node('div',null,'file'), info=node('div');
    file.append(node('b',name.split('.')[1].toUpperCase()),info);
    info.append(node('strong',name));
    if (active?.files.includes(name)) {
      info.append(node('p',standard+' '+(active.versions[standard]||'draft')+' · '+(active.sizes[name]/1024).toFixed(1)+' KB'));
      const link=node('a','↓');
      link.href=filePath(name);
      link.setAttribute('aria-label','Download '+name);
      link.title='Download '+name;
      link.download=name;
      file.append(link);
    } else info.append(node('p',standard));
    el('downloads').append(file);
  }
  el('scenario').disabled=!active?.files.includes('scenario.xosc');
  el('road').disabled=!active?.files.includes('road.xodr');
}
function snapshot(run) {
  if (!run.actors.length || !run.lanes) {
    el('empty').lastElementChild.textContent=run.replayable?'Open the native recording to inspect this scene.':'No simulation recording is available.';
    return;
  }
  el('snapshot').hidden=false;
  el('empty').hidden=true;
  const gaps=[...new Set(run.actors.map(a=>a.initial_gap_m))].sort((a,b)=>a-b);
  el('lanes').style.minWidth=(gaps.length*115)+'px';
  const lanes=Array.from({length:run.lanes},()=>node('div',null,'lane'));
  el('lanes').replaceChildren(...lanes);
  for (const actor of run.actors) {
    const isEgo=actor.actor==='Ego';
    const gap=actor.initial_gap_m;
    const label=isEgo?'Ego':actor.type.replace('heavy_','')+' '+(gap>=0?'+':'')+gap+' m';
    const marker=node('div',label,'vehicle'+(isEgo?' ego':''));
    const speed=actor.initial_kmh===actor.final_kmh?actor.initial_kmh:actor.initial_kmh+' → '+actor.final_kmh;
    marker.append(node('span',speed+' km/h'));
    marker.title=actor.actor+' · '+actor.initial_kmh+' → '+actor.final_kmh+' km/h';
    marker.style.left=100*(gaps.indexOf(gap)+0.5)/gaps.length+'%';
    lanes[actor.initial_lane-1]?.append(marker);
  }
}
function present(run) {
  active=run;
  const ready=run.replayable;
  const matched=ready && run.outcome==='matched';
  progress(ready?'complete':run.phase,!ready);
  badge(matched?'Ready':ready?'Review suggested':'Incomplete',matched?'':'warn');
  el('feedback').textContent=run.summary || 'Open the recording for visual review.';
  const confidence = el('confidence');
  confidence.textContent = 'No recording available';
  if (ready) {
    confidence.textContent = Number.isInteger(run.score)
      ? `Confidence ${run.score}/100 · ${run.confidence}`
      : 'Confidence unavailable';
  }
  el('replay').disabled=!ready;
  el('trace').hidden=!run.files.includes('trace.osi');
  el('trace').href=filePath('trace.osi');
  downloads();
  snapshot(run);
  const name=Object.keys(files).find(key=>run.files.includes(key));
  if (name) {preview(name); if (!ready) tab(true);}
}
async function follow(id,restore) {
  let errors=0;
  for (;;) {
    let run;
    try {
      run=await (await request('/api/runs/'+id)).json();
      errors=0;
    } catch (error) {
      if (++errors>5) throw error;
      badge('Reconnecting','busy');
      await new Promise(resolve=>setTimeout(resolve,1500));
      continue;
    }
    if (restore) {
      el('prompt').value=run.prompt;
      el('version').value=run.options.version||'1.2';
      el('weather').value=run.options.weather||'auto';
      el('xml-mode').checked=run.options.mode==='xml';
      el('version').onchange();
      selectExample();
      restore=false;
    }
    if (['complete','failed'].includes(run.stage)) {present(run); return;}
    progress(run.stage);
    badge(run.stage==='repair'?'Refining':run.stage==='queued'?'Queued':'Working','busy');
    await new Promise(resolve=>setTimeout(resolve,900));
  }
}
async function work(start) {
  active=null;
  previewToken++;
  downloads();
  tab(false);
  progress('queued');
  badge('Working','busy');
  el('snapshot').hidden=el('trace').hidden=true;
  el('empty').hidden=false;
  el('empty').lastElementChild.textContent='Preparing the recording…';
  el('code').textContent='Waiting for the XML files…';
  el('replay').disabled=true;
  el('feedback').textContent='';
  el('confidence').textContent='In progress';
  for (const input of el('form').elements) input.disabled=true;
  try {await start();}
  catch(error) {
    badge('Interrupted','warn');
    el('feedback').textContent=error.message+' Refresh to reconnect to a submitted run.';
    el('empty').lastElementChild.textContent='No recording loaded.';
    el('confidence').textContent='Unavailable';
  } finally {for (const input of el('form').elements) input.disabled=false;}
}
el('form').onsubmit=event=>{
  event.preventDefault();
  work(async()=>{
    const options={weather:el('weather').value,version:el('version').value,mode:el('xml-mode').checked?'xml':'auto'};
    const run=await (await request('/api/runs',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({prompt:el('prompt').value,options})})).json();
    location.hash=run.id;
    await follow(run.id,false);
  });
};
el('scenario').onclick=()=>preview('scenario.xosc');
el('road').onclick=()=>preview('road.xodr');
el('replay').onclick=async()=>{
  try {
    const result=await (await request('/api/runs/'+active.id+'/replay',{method:'POST'})).json();
    if(result.uri) location.href=result.uri;
  } catch(error) {el('feedback').textContent=error.message;}
};
downloads();
if(/^#[a-f0-9]{32}$/.test(location.hash)) work(()=>follow(location.hash.slice(1),true));
