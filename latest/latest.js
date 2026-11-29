import {chrome,index,esc,qaItem,V} from '/common.js';
chrome('/latest/');const M=document.getElementById('main');const I=await index();const B=await fetch('/data/batches.json?v='+V).then(r=>r.json());
const NAMES={'howto-v1':'How to: when to call a tool, which tool to use, reading results, empty results and errors, and citing only what came back','v3':'v3: cross-study connections, reserve and load, SAR tool calls, identity, framework layers, Goldilocks, Section 704, article quizzes','sar-v1':'SAR set v1','v2':'v2','v1.1':'v1.1','v1':'v1 (first release)'};
let shown=60;const by={};for(const x of I)(by[x[5]]=by[x[5]]||[]).push(x);
function render(){M.innerHTML=`<h1>Latest</h1><p class="mute">Newest first. Every batch is dated; every Q&amp;A has a stable link.</p>`+B.map(b=>`<section class="card"><h2 style="margin-top:0">${esc(b.date)} · ${esc(NAMES[b.batch]||b.batch)}</h2><p class="mute">${b.count.toLocaleString()} public Q&amp;As</p>${(by[b.batch]||[]).slice(0,b.batch==='v3'?shown:12).map(qaItem).join('')}${b.batch==='v3'&&shown<b.count?'<p><button class="btn" id="more">Show more</button></p>':''}<p><a href="/browse/?batch=${encodeURIComponent(b.batch)}">Browse all ${b.count.toLocaleString()}</a></p></section>`).join('');
 const m=document.getElementById('more');if(m)m.onclick=()=>{shown+=120;render()}}
render();
