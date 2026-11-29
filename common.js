export const TOPIC_COLORS={framework:'#ffb347',mechanisms:'#5cc8ff','harm-map':'#ff6b9a',reserve:'#7dffb0',disease:'#c792ff',boundary:'#ffd86b',studies:'#6bb6ff',regulation:'#ff8f5c',sar:'#4fe0d0',rebuttals:'#ff5c7a',children:'#ffa3e0',practical:'#a8d672',identity:'#ffe08a',voice:'#b0b8ff','how-to':'#8ad4ff'};
export const EDGE_KINDS={'connection-source':['Connection cites study','#ff6b9a'],'shared-source':['Connections share a study','#ff9ec0'],'builds-on':['Connection builds on connection','#ffffff'],'bears-on-reserve':['Bears on biological reserve','#7dffb0'],'connection-concept':['Connection uses concept','#c9a0ff'],'concept-link':['Concepts co-occur in Q&As','#5c7bbf'],'concept-source':['Concept supported by study','#4a90c0'],'topic-concept':['Topic contains concept','#8a6f3a']};
const PAGES=[['/','Atlas map'],['/search/','Ask the Atlas'],['/how-to/','How to'],['/connections/','Connections'],['/browse/','Search & filter'],['/latest/','Latest'],['/stats/','Stats & comparison'],['/quality/','Reviewed by'],['/rf-safe-training/','Downloads'],['/misses/','Search misses']];
export function chrome(active){
  const h=document.createElement('header');h.className='top';
  h.innerHTML=`<div class="bar"><a class="brand" href="/">RF Safe <span>Training Atlas</span></a><nav class="menu" aria-label="Main">${PAGES.map(([u,l])=>`<a href="${u}"${u===active?' aria-current="page"':''}>${l}</a>`).join('')}</nav></div>`;
  document.body.prepend(h);
  const f=document.createElement('footer');f.innerHTML=`RF Safe Training Atlas, v3.1 training set (latest batch dated 2026-11-26). Training kit downloads: <a href="/rf-safe-training/">/rf-safe-training/</a>. Built from RF Safe's own records: the Harm Mechanism Map, the Biological Reserve Thesis, rfsafe.org study pages and PubMed-checked abstracts. RF Safe is a brand of Quanta X Technology LLC. Q&A links are stable: <code>/qa/?id=qa-…</code>.`;
  document.body.append(f);
}
export const V='2dec78b0cb';
let _atlas;export async function atlas(){return _atlas||(_atlas=fetch('/data/atlas.json?v='+V).then(r=>r.json()))}
let _index;export async function index(){return _index||(_index=fetch('/data/index.json?v='+V).then(r=>r.json()))}
const shardCache={};export async function getQA(id){const k=id.slice(3,5);if(!shardCache[k])shardCache[k]=fetch(`/data/qa/${k}.json?v=${V}`).then(r=>r.ok?r.json():{});return (await shardCache[k])[id]}
export const esc=s=>(s??'').toString().replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
export const qaUrl=id=>`/qa/?id=${encodeURIComponent(id)}`;
export function topicPill(t,label){return `<a class="pill topic" style="background:${TOPIC_COLORS[t]||'#888'}" href="/?topic=${encodeURIComponent(t)}#details">${esc(label||t)}</a>`}
export function qaItem(x){ // index row
  const [id,q,t,cs,codes,batch,date,alen,np,kind,tool]=x;
  return `<a class="qa-item" href="${qaUrl(id)}"><div class="q">${esc(q)}</div><div class="m">${esc(t)} · ${esc(batch)}${date?' · '+date:''}${codes.length?' · '+codes.map(esc).join(' '):''}${np?' · '+np+' PMID':''}${tool?' · tool call':''}${kind==='dpo'?' · preference pair':''}${t==='how-to'?' · how to':''}</div></a>`}
export function toast(msg){let t=document.querySelector('.toast');if(!t){t=document.createElement('div');t.className='toast';t.setAttribute('role','status');document.body.append(t)}t.textContent=msg;t.style.display='block';setTimeout(()=>t.style.display='none',1800)}
export async function copyText(s){try{await navigator.clipboard.writeText(s);return true}catch(e){const i=document.createElement('textarea');i.value=s;document.body.append(i);i.select();let ok=false;try{ok=document.execCommand('copy')}catch(_){}i.remove();return ok}}
