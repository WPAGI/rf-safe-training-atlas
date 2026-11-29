import {chrome,esc,copyText,toast,qaUrl,topicPill,V} from '/common.js';
chrome('/how-to/');
const M=document.getElementById('main');
const id=(new URLSearchParams(location.search).get('id')||'').trim();
if(/^qa-[a-f0-9]{16}$/.test(id)){location.replace(qaUrl(id));}
const CATS=[
  ['howto_when','When to call a tool'],
  ['howto_which','Which tool to use'],
  ['howto_read','Reading results'],
  ['howto_empty','Empty results and errors'],
  ['howto_cite','Citing only what came back']
];
const data=await fetch('/data/howto.json?v='+V).then(r=>r.json());
const cards=data.cards||[];
function copyLink(url){return async ev=>{ev.preventDefault();ev.stopPropagation();toast(await copyText(url)?'Link copied':'Select the link and copy it')}}
M.innerHTML=`<h1>How to</h1>
<p class="mute">How RF Safe AI decides when to call a tool, which tool to use, how to read a result, and how to cite only what came back. Each card has a stable copy-link. These cards are on the Atlas now; they stay out of the public training kit until they are reviewed for training.</p>
${CATS.map(([cid,label])=>{
  const rs=cards.filter(c=>c.category===cid);
  if(!rs.length) return '';
  return `<section class="card"><h2 style="margin-top:0">${esc(label)}</h2>${rs.map(c=>{
    const url=(typeof location!=='undefined'?location.origin:'')+qaUrl(c.id);
    return `<div class="qa-item" style="display:block">
      <div class="q"><a href="${qaUrl(c.id)}">${esc(c.title)}</a></div>
      <div class="m">${esc(c.q)}</div>
      <div class="row" style="margin-top:8px">
        <a class="btn" href="${qaUrl(c.id)}">Open</a>
        <button class="btn copy" data-url="${esc(url)}" type="button">Copy link</button>
        ${c.variant_id?`<a class="btn" href="${qaUrl(c.variant_id)}">Also asked as: ${esc(c.variant_q)}</a>`:''}
      </div>
    </div>`;
  }).join('')}</section>`;
}).join('')}
<p class="mute">${cards.length} how-to card${cards.length===1?'':'s'} · batch ${esc(data.batch||'howto-v1')}</p>`;
for(const b of M.querySelectorAll('button.copy')) b.onclick=copyLink(b.dataset.url);
