/* Ask the Atlas: one box over the concept map and the text. Calls the public read-only lookup API
   (POST /api/search, so questions never sit in URLs or request logs). The question lives only in the
   page's #fragment, which browsers never send to a server. */
import {chrome,esc,copyText,toast,index,qaUrl} from '/common.js';
import {FEEDBACK_API} from '/feedback.js';
const API=FEEDBACK_API;
chrome('/search/');
const M=document.getElementById('main');
const EX=['How does S4-Mito-Spin connect low-fidelity biology to the meta-disease state?','Is 5G safe?','What is SAR?','NTP rat study','Is it OK to keep my phone in my bra?','Can Wi-Fi hurt my kids?'];
M.innerHTML=`<h1>Ask the Atlas</h1>
<p class="mute">Ask in plain English. The Atlas maps your question to its concept tags, searches every public Q&amp;A by keyword and by meaning, puts exact study titles and record IDs first, and follows the strongest links between cards. It also tells you which parts it couldn't answer.</p>
<form class="card" id="f" role="search"><label class="sr-only" for="q">Your question</label>
<div class="row"><input type="search" id="q" maxlength="500" placeholder="e.g. How does S4-Mito-Spin connect low-fidelity biology to the meta-disease state?" autocomplete="off" style="flex:1;min-width:220px"><button class="btn primary" type="submit">Search</button></div>
<div class="row" style="margin-top:8px">${EX.map(e=>`<button type="button" class="pill ex" style="cursor:pointer;background:none">${esc(e)}</button>`).join('')}</div></form>
<div id="status" role="status" aria-live="polite"></div><div id="out"></div>
<p class="mute" style="font-size:13px">What gets recorded: when a search comes back empty, weak or partial, or you press <em>This missed</em>, the public <a href="/misses/">miss report</a> adds one count to the matched concept tags (for example "5G and millimeter waves + Children"). Your words, your IP address and anything personal are never stored. Agents can use the same lookup as JSON: <a href="/api/">API</a>.</p>`;
const $=id=>document.getElementById(id);
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function call(q){
  const t0=Date.now();
  for(let i=0;;i++){
    try{
      const r=await fetch(API+'/api/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({q,k:10})});
      if(r.ok) return await r.json();
      if(r.status!==503&&r.status!==502) throw new Error('HTTP '+r.status);
    }catch(e){ if(Date.now()-t0>100000) throw e; }
    if(Date.now()-t0>100000) throw new Error('timeout');
    $('status').innerHTML=`<div class="card mute">Waking the free search service (up to about a minute after a quiet spell)… <span id="quick-note"></span></div>`;
    if(i===0) quick(q);
    await sleep(4000);
  }
}
async function quick(q){ // instant question-text matches from the static index while the service wakes
  const I=await index();const w=q.toLowerCase().split(/[^a-z0-9-]+/).filter(x=>x.length>2);
  if(!w.length) return;
  const R=I.filter(x=>w.every(t=>x[1].toLowerCase().includes(t))).slice(0,8);
  if(R.length&&!$('out').dataset.full) $('out').innerHTML=`<div class="card"><h2 style="margin-top:0">Quick matches by question text</h2><p class="mute">Shown while the full search wakes up.</p>${R.map(x=>`<a class="qa-item" href="${qaUrl(x[0])}"><div class="q">${esc(x[1])}</div><div class="m">${esc(x[2])}</div></a>`).join('')}</div>`;
}
const STATUS={full:['Answered','var(--ok)'],partial:['Partly answered','var(--acc)'],weak:['Weak match','var(--bad)'],none:['Not in the Atlas yet','var(--bad)']};
function linkList(label,arr){return arr&&arr.length?`<div class="m" style="font-size:13px"><span class="mute">${label}:</span> ${arr.map(x=>`<a href="${esc(x.url)}">${esc(x.label.length>60?x.label.slice(0,59)+'…':x.label)}</a>`).join(', ')}</div>`:''}
function card(c){
  const L=c.links||{};
  return `<div class="card"><div><span class="pill">${esc(c.type)}</span> <a href="${esc(c.url)}"><strong>${esc(c.label)}</strong></a></div>
  ${c.summary?`<p style="margin:.4em 0">${esc(c.summary)}</p>`:''}
  ${c.source_url?`<div class="m" style="font-size:13px"><a href="${esc(c.source_url)}">Study page</a>${c.pmid?' · PMID '+esc(c.pmid):''}</div>`:''}
  <div class="m mute" style="font-size:13px">${esc(c.why)}${c.covers&&c.covers.length?' · covers: '+c.covers.map(esc).join(', '):''}</div>
  ${linkList('Builds on',L.builds_on)}${linkList('Built on by',L.built_on_by)}${linkList('Shares a study with',L.shared_study)}${linkList('Concepts',L.concepts)}
  <div class="row" style="margin-top:6px"><button class="btn" data-copy="${esc(c.url)}">Copy link</button></div></div>`}
function passage(p,i){
  return `<div class="card"><div class="q"><span class="mute">${i+1}.</span> <a href="${esc(p.url)}"><strong>${esc(p.question.length>300?p.question.slice(0,299)+'…':p.question)}</strong></a></div>
  <p style="margin:.4em 0">${esc(p.snippet)}</p>
  <div class="m mute" style="font-size:13px">${esc(p.topic||'')}${p.concepts.length?' · '+p.concepts.map(esc).join(', '):''}${p.connection_codes.length?' · '+p.connection_codes.map(esc).join(' '):''}${p.pmids.length?' · PMID '+p.pmids.map(esc).join(', '):''} · matched by ${esc(p.matched_by.join(' + ')||'exact id')}</div>
  ${p.source_labels.length?`<div class="m" style="font-size:13px"><span class="mute">Sources:</span> ${p.source_labels.map(s=>{const m=s.match(/^(.*?):\s(https?:\/\/\S+)$/);return m?`<a href="${esc(m[2])}">${esc(m[1])}</a>`:esc(s)}).join(' · ')}</div>`:''}
  <div class="row" style="margin-top:6px"><a class="btn" href="${esc(p.url)}">Open</a><button class="btn" data-copy="${esc(p.url)}">Copy link</button><span class="mute" style="font-size:12px">${esc(p.id)}</span></div></div>`}
function render(r){
  const cv=r.coverage,[lab,col]=STATUS[cv.status]||['',''];
  $('status').innerHTML='';$('out').dataset.full='1';
  $('out').innerHTML=`<div class="card" style="border-color:${col}"><strong style="color:${col}">${lab}</strong> <span>${esc(cv.note)}</span>
   ${cv.unanswered.length?`<ul style="margin:.4em 0 0">${cv.unanswered.map(u=>`<li><strong>${esc(u.part)}</strong>: <span class="mute">${esc(u.reason)}</span></li>`).join('')}</ul>`:''}
   <div class="row" style="margin-top:8px"><button class="btn" id="missed">This missed</button><span class="mute" style="font-size:12px">Records only the topic "${esc(r.miss_topic.label)}" on the <a href="/misses/">miss report</a>.</span></div></div>
  ${r.matched_concepts.length?`<p class="mute" style="font-size:14px">Mapped to: ${r.matched_concepts.map(c=>`<a class="pill" href="${esc(c.url)}" title="${esc(c.how)}">${esc(c.label)}${c.how==='similar'?' (similar)':''}</a>`).join('')}</p>`:''}
  ${r.cards.length?`<h2>Best card</h2>${card(r.cards[0])}`:''}
  <h2>Passages</h2>${r.passages.map(passage).join('')||'<p class="mute">No passages.</p>'}
  ${r.cards.length>1?`<h2>Linked cards</h2><div class="grid">${r.cards.slice(1).map(card).join('')}</div>`:''}`;
  $('missed').onclick=async e=>{e.target.disabled=true;try{const x=await fetch(API+'/api/miss',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({topic:r.miss_topic.key})});toast(x.ok?'Thanks. Recorded the topic only.':'Could not record right now.')}catch(_){toast('Could not record right now.')}};
}
document.addEventListener('click',async e=>{const b=e.target.closest('[data-copy]');if(b){toast(await copyText(b.dataset.copy)?'Link copied':'Copy failed')}
  const x=e.target.closest('.ex');if(x){$('q').value=x.textContent;go()}});
async function go(){
  const q=$('q').value.trim();if(!q)return;
  history.replaceState(null,'','#q='+encodeURIComponent(q));
  delete $('out').dataset.full;$('out').innerHTML='';$('status').innerHTML='<div class="card mute">Searching…</div>';
  try{render(await call(q))}catch(e){$('status').innerHTML=`<div class="card">The search service did not answer. <a href="/browse/">Search question text instead</a>.</div>`}
}
$('f').onsubmit=e=>{e.preventDefault();go()};
const h=new URLSearchParams(location.hash.slice(1)).get('q');
if(h){$('q').value=h;go()}
fetch(API+'/api/health').catch(()=>{}); // start waking the free service as soon as the page opens
