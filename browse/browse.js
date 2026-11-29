import {chrome,index,atlas,esc,qaItem} from '/common.js';
chrome('/browse/');const M=document.getElementById('main');const [I,A]=await Promise.all([index(),atlas()]);
const qs=new URLSearchParams(location.search);const st={q:qs.get('q')||'',topic:qs.get('topic')||'',concept:qs.get('concept')||'',code:qs.get('code')||'',batch:qs.get('batch')||'',pmid:qs.get('pmid')||'',kind:qs.get('kind')||''};
const concepts=A.nodes.filter(n=>n.type==='concept').sort((a,b)=>a.label.localeCompare(b.label));const codes=A.nodes.filter(n=>n.type==='connection');
const batches=[...new Set(I.map(x=>x[5]))];
let pmidSet=null;
M.innerHTML=`<h1>Search &amp; filter</h1><p class="mute">${I.length.toLocaleString()} public Q&amp;As. Every filter is a tag on the record, the same tags that draw the map.</p>
<div class="card"><div class="row"><label class="sr-only" for="q">Search</label><input type="search" id="q" placeholder="Search questions (e.g. NTP, Goldilocks, Section 704, iPhone 15)…" value="${esc(st.q)}"></div>
<div class="row" style="margin-top:8px">
<select id="topic" aria-label="Topic"><option value="">All topics</option>${A.topics.map(t=>`<option value="${t.id}">${esc(t.label)}</option>`).join('')}</select>
<select id="concept" aria-label="Concept"><option value="">All concepts</option>${concepts.map(c=>`<option value="${c.id.slice(2)}">${esc(c.label)} (${c.n})</option>`).join('')}</select>
<select id="code" aria-label="Connection code"><option value="">All connections</option>${codes.map(c=>`<option value="${c.code}">${esc(c.label.slice(0,70))}</option>`).join('')}</select>
<select id="batch" aria-label="Batch"><option value="">All batches</option>${batches.map(b=>`<option>${esc(b)}</option>`).join('')}</select>
<select id="kind" aria-label="Kind"><option value="">All kinds</option><option value="pmid">Cites a PMID</option><option value="tool">SAR tool call</option><option value="dpo">Preference pair</option><option value="howto">How to</option></select>
</div><p class="mute" id="count"></p></div><div class="card" id="res" style="padding:0"></div><p><button class="btn" id="more">Show more</button></p>`;
for(const k of ['topic','concept','code','batch','kind'])document.getElementById(k).value=st[k];
let lim=100;
async function run(){const q=st.q.toLowerCase().split(/\s+/).filter(Boolean);
 if(st.pmid&&!pmidSet){const n=A.nodes.find(n=>n.id==='s:'+st.pmid);pmidSet=new Set(n?.ex||[])}
 const R=I.filter(x=>(!st.topic||x[2]===st.topic)&&(!st.concept||x[3].includes(st.concept))&&(!st.code||x[4].includes(st.code))&&(!st.batch||x[5]===st.batch)&&(!st.kind||(st.kind==='pmid'?x[8]>0:st.kind==='tool'?x[10]:st.kind==='howto'?x[2]==='how-to':x[9]==='dpo'))&&(!st.pmid||pmidSet.has(x[0]))&&q.every(w=>x[1].toLowerCase().includes(w)||x[4].some(c=>c.toLowerCase()===w)));
 document.getElementById('count').textContent=`${R.length.toLocaleString()} match${R.length===1?'':'es'}${st.pmid?' citing PMID '+st.pmid:''}`;
 document.getElementById('res').innerHTML=R.slice(0,lim).map(qaItem).join('')||'<p style="padding:12px">No matches.</p>';document.getElementById('more').style.display=R.length>lim?'':'none';
 const u=new URLSearchParams(Object.entries(st).filter(([k,v])=>v));history.replaceState(null,'','?'+u)}
for(const k of ['topic','concept','code','batch','kind'])document.getElementById(k).onchange=e=>{st[k]=e.target.value;lim=100;run()};
let t;document.getElementById('q').oninput=e=>{clearTimeout(t);t=setTimeout(()=>{st.q=e.target.value;lim=100;run()},150)};
document.getElementById('more').onclick=()=>{lim+=200;run()};run();
