/* Public miss report. Live from the lookup service; falls back to the stored file on the repo's feedback branch.
   Topics are concept tags only. No question text, IP addresses or personal details exist anywhere in this data. */
import {chrome,esc,V} from '/common.js';
import {FEEDBACK_API} from '/feedback.js';
chrome('/misses/');
const M=document.getElementById('main');
const RAW='https://raw.githubusercontent.com/WPAGI/rf-safe-training-atlas/feedback/misses/topics.json';
const KIND={none:'Zero results',weak:'Weak',partial:'Partial',flagged:'Flagged by readers'};
M.innerHTML=`<h1>Search misses</h1><p class="mute">Questions the <a href="/search/">Atlas search</a> couldn't fully answer, grouped by topic. A miss is a search with zero results, a weak match or a partial answer, or one a reader marked <em>This missed</em>. Each topic is built from the Atlas concept tags the question matched (or sat nearest to). Nobody's words are kept: no question text, IP addresses or personal details are stored or shown.</p><div id="sum"></div><div id="t"></div><div id="c"></div>`;
async function live(){
  const t0=Date.now();
  while(Date.now()-t0<60000){
    try{const r=await fetch(FEEDBACK_API+'/api/misses');if(r.ok)return {src:'live',...await r.json()}}catch(_){}
    document.getElementById('sum').innerHTML='<p class="mute">Waking the free lookup service…</p>';
    await new Promise(r=>setTimeout(r,4000));
  }
  throw new Error('timeout');
}
async function stored(){
  const d=await (await fetch(RAW,{cache:'no-store'})).json();
  const topics=Object.entries(d.topics||{}).map(([key,t])=>{const c={none:0,weak:0,partial:0,flagged:0,...(t.counts||{})};return {key,label:t.label,concepts:t.concepts||[],counts:c,total:Object.values(c).reduce((a,b)=>a+b,0),first_seen:t.first_seen,last_seen:t.last_seen}}).sort((a,b)=>b.total-a.total);
  return {src:'stored',updated_at:d.updated_at,topics};
}
let data;
try{data=await live()}catch(_){try{data=await stored()}catch(e){data={src:'none',topics:[]}}}
let reruns={};try{const r=await fetch('/data/search/miss_reruns.json?v='+V);if(r.ok)reruns=await r.json()}catch(_){}
const R=reruns.topics||{};
const T=data.topics||[];
const tot={none:0,weak:0,partial:0,flagged:0};for(const t of T)for(const k in tot)tot[k]+=t.counts[k]||0;
document.getElementById('sum').innerHTML=`<div class="grid">${Object.entries(KIND).map(([k,l])=>`<div class="card"><div class="mute">${l}</div><div style="font-size:28px;font-weight:800">${tot[k]}</div></div>`).join('')}<div class="card"><div class="mute">Topics</div><div style="font-size:28px;font-weight:800">${T.length}</div></div></div>
<p class="mute" style="font-size:13px">${data.src==='live'?'Live counts':data.src==='stored'?'Stored counts (the live service is asleep)':'Counts unavailable right now'}${data.updated_at?' · last saved '+esc(new Date(data.updated_at).toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}))+' ET':''}${reruns.ran_at?' · missed topics last rerun '+esc(new Date(reruns.ran_at).toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}))+' ET':''}</p>`;
const cl=id=>`<a class="pill" href="/?node=${encodeURIComponent('c:'+id)}#details">${esc(id)}</a>`;
document.getElementById('t').innerHTML=T.length?`<h2>By topic</h2><div class="card" style="overflow-x:auto;padding:0"><table><thead><tr><th>Topic</th><th>Zero</th><th>Weak</th><th>Partial</th><th>Flagged</th><th>Total</th><th>Last seen</th><th>Last rerun</th></tr></thead><tbody>${T.map(t=>{const rr=R[t.key];return `<tr><td><strong>${esc(t.label)}</strong><div>${t.concepts.map(cl).join('')}</div></td><td>${t.counts.none}</td><td>${t.counts.weak}</td><td>${t.counts.partial}</td><td>${t.counts.flagged}</td><td><strong>${t.total}</strong></td><td>${esc(t.last_seen||'')}</td><td>${rr?esc(rr.status)+(rr.fixed?' (fixed)':''):'<span class="mute">not yet</span>'}</td></tr>`}).join('')}</tbody></table></div>`:'<div class="card">No misses recorded yet.</div>';
// roll-up by single concept
const by={};for(const t of T)for(const c of (t.concepts.length?t.concepts:['(unmapped)'])){by[c]=(by[c]||0)+t.total}
const rows=Object.entries(by).sort((a,b)=>b[1]-a[1]);
document.getElementById('c').innerHTML=rows.length?`<h2>By concept</h2><div class="card">${rows.map(([c,n])=>`<span class="pill">${esc(c)}: ${n}</span>`).join('')}</div><p class="mute" style="font-size:13px">Data: <a href="${FEEDBACK_API}/api/misses">live JSON</a> · <a href="${RAW}">stored file</a>. After each Atlas fix, every recorded topic is searched again and the result appears under Last rerun.</p>`:'';
