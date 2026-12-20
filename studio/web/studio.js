/* SPDX-License-Identifier: MPL-2.0 */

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
function filePath(name) {return '/api/runs/'+active.id+'/files/'+name;}
async function preview(name) {
  const token=++previewToken;
  el('scenario').setAttribute('aria-pressed',String(name==='scenario.xosc'));
  el('road').setAttribute('aria-pressed',String(name==='road.xodr'));
  el('copy-xml').disabled = true;
  el('copy-xml').textContent = 'Copy XML';
  el('code').textContent='Loading…';
  try {
    const content=await (await request(filePath(name))).text();
    if (token===previewToken) {
      el('code').textContent=content;
      el('copy-xml').disabled = !content;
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
function present(run) {
  active=run;
  if (run.stage==='needs_input') {
    progress('queued');
    badge('More detail needed','warn');
    el('feedback').textContent=run.summary;
    el('confidence').textContent='Waiting for your input';
    el('code').textContent='Update the description and generate again.';
    return;
  }
  el('model-details').hidden = false;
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
  el('desktop-replay').hidden = !ready;
  el('trace').hidden=!run.files.includes('trace.osi');
  el('trace').href=filePath('trace.osi');
  downloads();
  const name=Object.keys(files).find(key=>run.files.includes(key));
  if (name) preview(name);
  else el('code').textContent = 'No XML files available for this run.';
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
      el('version').onchange();
      selectExample();
      restore=false;
    }
    if (['complete','failed','needs_input'].includes(run.stage)) {present(run); return;}
    progress(run.stage);
    badge(run.stage==='repair'?'Refining':run.stage==='queued'?'Waiting for worker':'Working','busy');
    await new Promise(resolve=>setTimeout(resolve,900));
  }
}
async function work(start) {
  active=null;
  el('model-details').hidden = true;
  el('model-details').open = false;
  el('model-messages').replaceChildren();
  previewToken++;
  el('copy-xml').disabled = true;
  el('copy-xml').textContent = 'Copy XML';
  downloads();
  progress('queued');
  badge('Working','busy');
  el('trace').hidden = el('desktop-replay').hidden = true;
  el('code').textContent='Waiting for the XML files…';
  el('feedback').textContent='';
  el('confidence').textContent='In progress';
  for (const input of el('form').elements) input.disabled=true;
  try {await start();}
  catch(error) {
    badge('Interrupted','warn');
    el('feedback').textContent=error.message+' Refresh to reconnect to a submitted run.';
    el('code').textContent='No XML files loaded.';
    el('confidence').textContent='Unavailable';
  } finally {for (const input of el('form').elements) input.disabled=false;}
}
el('form').onsubmit=event=>{
  event.preventDefault();
  work(async()=>{
    const options={weather:el('weather').value,version:el('version').value};
    const run=await (await request('/api/runs',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({prompt:el('prompt').value,options})})).json();
    location.hash=run.id;
    await follow(run.id,false);
  });
};
el('model-details').ontoggle = async () => {
  if (!el('model-details').open || !active) return;
  const id = active.id;
  const output = el('model-messages');
  output.textContent = 'Loading model messages…';
  try {
    const {calls} = await (await request('/api/runs/' + id + '/model-messages')).json();
    if (active?.id !== id) return;
    output.replaceChildren();
    if (!calls.length) output.textContent = 'No model messages recorded for this run.';
    for (const [index, call] of calls.entries()) {
      const entry = node('details');
      entry.append(node('summary', 'Call ' + (index + 1) + ' · Attempt ' + call.attempt + ' · ' + call.stage));
      for (const message of call.messages) {
        entry.append(node('p', message.role), node('pre', message.content));
      }
      output.append(entry);
    }
  } catch (error) {
    if (active?.id === id) output.textContent = error.message;
  }
};

el('copy-xml').onclick = async () => {
  const button = el('copy-xml');
  const code = el('code');
  const token = previewToken;
  try {
    await navigator.clipboard.writeText(code.textContent);
    if (token === previewToken) button.textContent = 'Copied';
  } catch {
    if (token !== previewToken) return;
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(code);
    selection.removeAllRanges();
    selection.addRange(range);
    button.textContent = 'XML selected';
  }
};

el('scenario').onclick=()=>preview('scenario.xosc');
el('road').onclick=()=>preview('road.xodr');
el('desktop-replay').onclick=async()=>{
  try {
    const result=await (await request('/api/runs/'+active.id+'/replay',{method:'POST'})).json();
    if(result.uri) location.href=result.uri;
  } catch(error) {el('feedback').textContent=error.message;}
};
downloads();
if(/^#[a-f0-9]{32}$/.test(location.hash)) work(()=>follow(location.hash.slice(1),true));
