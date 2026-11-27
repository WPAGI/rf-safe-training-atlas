import {chrome,index,atlas,esc,qaItem} from '/common.js';
chrome('/connections/');const M=document.getElementById('main');const [I,A]=await Promise.all([index(),atlas()]);
const C=A.nodes.filter(n=>n.type==='connection').sort((a,b)=>(b.date||'').localeCompare(a.date||'')||a.code.localeCompare(b.code));
const adj={};for(const e of A.edges){(adj[e.a]=adj[e.a]||[]).push(e);(adj[e.b]=adj[e.b]||[]).push(e)}const byId=Object.fromEntries(A.nodes.map(n=>[n.id,n]));
const by={};for(const x of I)for(const c of x[4])(by[c]=by[c]||[]).push(x);
M.innerHTML=`<h1>Harm-breakthrough connections</h1><p>RF Safe's original cross-study synthesis: each connection links filed studies that no single paper connects, names what each study measured, explains the shared mechanism through S4-Mito-Spin and biological reserve, and says what the link predicts. ${C.length} connections, each with several Q&amp;As. On the map they are the pink points; use <b>Highlight connections</b>.</p>
<p><input type="search" id="f" placeholder="Filter connections (code or words)…" aria-label="Filter connections"></p><div id="list"></div>`;
function render(f=''){f=f.toLowerCase();document.getElementById('list').innerHTML=C.filter(c=>!f||c.label.toLowerCase().includes(f)||(c.desc||'').toLowerCase().includes(f)).map(c=>{
 const es=adj[c.id]||[];const studies=es.filter(e=>e.kind==='connection-source').map(e=>byId[e.a===c.id?e.b:e.a]);const bo=es.filter(e=>e.kind==='builds-on'||e.kind==='shared-source').map(e=>[e.kind,byId[e.a===c.id?e.b:e.a]]);
 const qs=(by[c.code]||[]).slice().sort((a,b)=>b[8]-a[8]);
 return `<section class="card" id="${esc(c.code)}"><h2 style="margin-top:0"><span class="pill code">${esc(c.code)}</span> ${esc(c.label.replace(/^\S+\.\s*/,''))}</h2><p class="mute">Filed ${esc(c.date||'')}${es.some(e=>e.kind==='bears-on-reserve')?' · bears on biological reserve':''}</p><p>${esc(c.desc)}</p>
 ${c.shared?`<p><b>Shared endpoint or mechanism:</b> ${esc(c.shared)}</p>`:''}
 ${studies.length?`<p><b>Studies (${studies.length}):</b> ${studies.map(s=>`<a class="pill" href="${esc(s.url)}" target="_blank" rel="noopener" title="${esc(s.title)}">${esc(s.label)} · PMID ${esc(s.pmid)}</a>`).join('')}</p>`:''}
 ${bo.length?`<p><b>Linked connections:</b> ${bo.map(([k,o])=>`<a class="pill" href="#${esc(o.code)}" title="${k==='builds-on'?'builds on':'shares a study'}">${k==='builds-on'?'↳ ':'⇄ '}${esc(o.code)}</a>`).join('')}</p>`:''}
 <details><summary>${qs.length} Q&amp;As</summary>${qs.map(qaItem).join('')}</details><p><a href="/?node=${encodeURIComponent(c.id)}#details">Show on map</a></p></section>`}).join('')}
render();document.getElementById('f').oninput=e=>render(e.target.value);if(location.hash)setTimeout(()=>document.getElementById(location.hash.slice(1))?.scrollIntoView(),60);
