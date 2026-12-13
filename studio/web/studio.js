const $ = id => document.getElementById(id);
const stages = [['retrieve','Retrieve references'],['generate','Generate XML pair'],['validate','Validate schemas'],['simulate','Run simulation'],['assess','Assess ground truth']];
function progress(stage) {
  const pos = stage === 'complete' ? stages.length : stages.findIndex(([key]) => key === stage);
  $('steps').replaceChildren(...stages.map(([,label],i) => {
    const li = document.createElement('li');
    li.textContent = label;
    li.className = i < pos ? 'done' : i === pos ? 'active' : '';
    return li;
  }));
}
function message(text,user=false) {
  const row = document.createElement('div');
  row.className = user ? 'msg user' : 'msg';
  row.textContent = text;
  $('history').append(row);
  $('history').scrollTop = $('history').scrollHeight;
}
async function api(url, options) {
  const res = await fetch(url,options);
  if (!res.ok) throw Error((await res.text()).slice(0,400));
  return res.json();
}
function results(run) {
  const box = $('results');
  const title = document.createElement('h2');
  title.textContent = 'Validated scenario';
  const info = document.createElement('p');
  info.textContent = Object.entries(run.versions).map(([k,v])=>k+' '+v).join(' · ')+' · '+run.grade.score+'/100';
  const observations = document.createElement('div');
  const motion = run.evidence.motion;
  const lines = [
    'Ego · ' + motion.ego_kmh + ' km/h at start',
    ...motion.actors.map(actor => 'Traffic · ' + actor.type + ' · ' + actor.initial_gap_m + ' m longitudinal offset · ' +
      (actor.cut_in ? 'cut-in at ' + actor.start_s + ' s, entered ego lane at ' + actor.entered_s + ' s' :
       actor.hard_braking_s >= 0.25 ? 'emergency braking at up to ' + actor.peak_deceleration_mps2 + ' m/s²' : actor.following ? 'lead vehicle' : 'observed actor') + ' · ' + actor.initial_kmh.toFixed(1) + ' → ' + actor.final_kmh.toFixed(1) + ' km/h')
  ];
  for (const line of lines) {
    const row = document.createElement('p'); row.textContent = line; observations.append(row);
  }
  const actions = document.createElement('div');
  actions.className='actions';
  for(const name of ['scenario.xosc','road.xodr','trace.osi']){
    const a=document.createElement('a'); a.href='/api/runs/'+run.id+'/files/'+name; a.textContent=name; actions.append(a);
  }
  const button=document.createElement('button'); button.textContent='Open in esmini';
  button.onclick=async()=>{try{const r=await api('/api/runs/'+run.id+'/replay',{method:'POST'}); if(r.uri) location.href=r.uri;}catch(e){message(e.message);}};
  actions.append(button);
  const detail=document.createElement('details'), summary=document.createElement('summary'), pre=document.createElement('pre');
  summary.textContent='Evidence and sources'; pre.textContent=JSON.stringify({requirements:run.requirements,evidence:run.evidence,sources:run.references},null,2);
  detail.append(summary,pre); box.append(title,info,observations,actions,detail);
}
async function follow(id) {
  let seen=0, lastStage='', since=Date.now(), disconnects=0;
  $('submit').disabled=true;
  try {
    for(;;) {
      let run;
      try {
        run = await api('/api/runs/'+id);
        disconnects = 0;
      } catch (error) {
        if (++disconnects > 5) throw error;
        $('run-status').textContent = 'Reconnecting to run…';
        await new Promise(resolve=>setTimeout(resolve,1500));
        continue;
      }
      if (!seen && !$('prompt').value) $('prompt').value=run.prompt;
      if (run.stage !== lastStage) { since=Date.now(); lastStage=run.stage; }
      const elapsed=Math.floor((Date.now()-since)/1000);
      $('run-status').textContent = (run.attempt ? 'Attempt '+run.attempt+' · ' : '') +
        ((stages.find(([key])=>key===run.stage)||[null,run.stage])[1]) +
        (['failed','complete'].includes(run.stage) ? '' : ' · '+elapsed+' s');
      progress(run.stage);
      for(const event of run.events.slice(seen)) message(event.message);
      seen=run.events.length;
      if(run.stage==='complete'){results(run);break;}
      if(run.stage==='failed') {
        const heading=document.createElement('h2'), reason=document.createElement('p');
        heading.textContent='Scenario generation failed';
        reason.textContent=run.failures?.length ? run.failures.join('. ') : run.events.at(-1)?.message.slice(0,400);
        $('results').replaceChildren(heading,reason);
        $('submit').textContent='Retry scenario';
        break;
      }
      await new Promise(resolve=>setTimeout(resolve,900));
    }
  } finally {$('submit').disabled=false;}
}
$('form').onsubmit=async e=>{
  e.preventDefault(); $('submit').textContent='Run scenario'; $('run-status').textContent='Submitting…'; $('results').replaceChildren(); $('submit').disabled=true;
  const prompt=$('prompt').value; message(prompt,true);
  try{
    const r=await api('/api/runs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt,threshold:Number($('threshold').value)})});
    location.hash=r.id; await follow(r.id);
  } catch(e){message(e.message);$('submit').disabled=false;}
};
$('threshold').oninput=()=>$('score').value=$('threshold').value;
progress('queued');
if(/^#[a-f0-9]{32}$/.test(location.hash)) follow(location.hash.slice(1)).catch(e=>message(e.message));
