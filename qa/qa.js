import {chrome,getQA,esc,qaUrl,topicPill,copyText,toast,atlas} from '/common.js';
import {mountFeedback} from '/feedback.js';
chrome('');const M=document.getElementById('main');
const id=(new URLSearchParams(location.search).get('id')||'').trim();
if(!/^qa-[a-f0-9]{16}$/.test(id)){M.innerHTML=`<h1>Q&amp;A not found</h1><p>Links look like <code>/qa/?id=qa-</code> followed by 16 letters and numbers. <a href="/browse/">Search all Q&amp;As</a>.</p>`}
else{const r=await getQA(id);const A=await atlas();const TL=Object.fromEntries(A.topics.map(t=>[t.id,t.label]));const CN=Object.fromEntries(A.nodes.map(n=>[n.id,n]));
if(!r){M.innerHTML=`<h1>Q&amp;A ${esc(id)} isn't public</h1><p>It may be held-out evaluation material, retired, or under review. <a href="/browse/">Search all Q&amp;As</a>.</p>`}
else if(r.alias_of){location.replace(qaUrl(r.alias_of)+(qaUrl(r.alias_of).includes('?')?'&':'?')+'merged_from='+encodeURIComponent(id));M.innerHTML=`<h1>This Q&amp;A was merged</h1><p>It is now <a href="${esc(qaUrl(r.alias_of))}">${esc(r.alias_of)}</a>.</p>`}
else{const mf=(new URLSearchParams(location.search).get('merged_from')||'').trim();document.title=r.q.slice(0,70)+' · RF Safe Training Atlas';
const link=location.origin+qaUrl(id);
const turn=t=>{if(t.role==='tool')return `<div class="turn tool"><div class="who">Tool result · ${esc(t.name||'')}</div><div class="msg">${esc(t.content)}</div></div>`;
 let h='';if(t.tool_calls)for(const c of t.tool_calls)h+=`<div class="turn tool"><div class="who">Assistant calls ${esc(c.function?.name)}</div><div class="msg">${esc(typeof c.function?.arguments==='string'?c.function.arguments:JSON.stringify(c.function?.arguments))}</div></div>`;
 if(t.content)h+=`<div class="turn ${t.role}"><div class="who">${t.role==='user'?'Question':'RF Safe AI'}</div><div class="msg">${esc(t.content)}</div></div>`;return h};
M.innerHTML=`${/^qa-[a-f0-9]{16}$/.test(mf)?`<p class="card" style="margin:0 0 12px">You opened ${esc(mf)}, a near-identical card that was merged into this one. The old link still works.</p>`:''}<p class="mute">${esc(id)} · ${r.kind==='dpo'?'preference pair':r.topic==='how-to'?'how-to card':'training example'} · ${esc(r.split)} · batch ${esc(r.batch)}${r.batch_date?' ('+r.batch_date+')':''}</p>
<h1>${esc(r.q.length>160?r.q.slice(0,157)+'…':r.q)}</h1>
<div class="row"><a class="btn primary" href="${esc(link)}" target="_blank" rel="noopener">Open</a><button class="btn" id="copy">Copy link</button><input aria-label="Link to this Q&amp;A" readonly value="${esc(link)}" style="flex:1;min-width:220px;background:var(--panel2);color:var(--mute);border:1px solid var(--line);border-radius:10px;padding:8px 10px" onclick="this.select()"></div>
<div class="card">${r.turns.map(turn).join('')}</div>
${r.rejected?`<div class="card"><div class="who mute">Rejected answer in this preference pair (the model is trained away from this)</div><div class="msg" style="opacity:.75">${esc(r.rejected)}</div></div>`:''}
<div class="card"><h2 style="margin-top:0">Tags</h2>
<p>${r.topics.map(t=>topicPill(t,TL[t])).join('')}</p>
<p>${r.concepts.map(c=>`<a class="pill" href="/?node=${encodeURIComponent('c:'+c)}#details">${esc(CN['c:'+c]?.label||c)}</a>`).join('')}</p>
${r.codes.length?`<p>Connections: ${r.codes.map(c=>`<a class="pill code" href="/connections/#${esc(c)}">${esc(c)}</a>`).join('')}</p>`:''}
${r.pmids.length?`<p>Studies: ${r.pmids.map(p=>`<a class="pill" href="https://pubmed.ncbi.nlm.nih.gov/${esc(p)}/" target="_blank" rel="noopener">PMID ${esc(p)}</a>`).join('')}</p>`:''}
${r.sources.length?`<p class="mute">Sources: ${r.sources.map(esc).join(' · ')}</p>`:''}
${r.fixes.length?`<p class="mute">Audit fixes applied in v3: ${r.fixes.map(esc).join(', ')}</p>`:''}
${r.history.length?`<p class="mute">Corrections: ${r.history.map(h=>esc((h.date||'')+' '+(h.note||''))).join('; ')}</p>`:''}
</div>
<div id="kit-feedback"></div>`;
document.getElementById('copy').onclick=async()=>toast(await copyText(link)?'Link copied':'Select the link and copy it');
mountFeedback(document.getElementById('kit-feedback'), {record_id:id, showReviewer:false});}}
