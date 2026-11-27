import {chrome,atlas,esc} from '/common.js';
chrome('/stats/');const M=document.getElementById('main');const A=await atlas();const S=A.stats,C=S.competitor||{};const cm=C.meta||{};
const f=n=>typeof n==='number'?n.toLocaleString():esc(n??'—');
const rows=[
['Q&As you can open and link to',S.public_qas,C.public_examples,'Every public record has a stable /qa/?id= link. ChatGPT\'s atlas indexes '+f(cm.indexed)+' and publishes '+f(cm.publicSamples)+' samples.'],
['Training examples in the exported set',(S.export?.train||0)+(S.export?.val||0)+(S.export?.dpo||0)+(S.export?.sar_tools_train||0)+(S.export?.sar_tools_val||0),cm.training,'Ours: v'+(S.export?.version||'3')+' text train '+f(S.export?.train)+' + validation '+f(S.export?.val)+' + SAR tool-call rows '+f((S.export?.sar_tools_train||0)+(S.export?.sar_tools_val||0))+' + preference pairs '+f(S.export?.dpo)+', after the audit and hedging gate. Downloads: /rf-safe-training/. Theirs: as stated in their meta.'],
['Held-out evaluation items (never trained on)',S.held_eval,cm.eval,'Kit evaluation plus SAR evaluation. A separate blind head-to-head eval is kept entirely off this site.'],
['Average answer length (characters)',S.avg_answer_chars,C.avg_answer_chars,'Longer is not automatically better; ours carries the studies, mechanism and prediction in the answer.'],
['Q&As citing a PubMed ID',S.with_pmid,C.with_pmid,'Every PMID is checked against a local PubMed abstract or RF Safe study page.'],
['Distinct PubMed studies cited',S.unique_pmids,'—','Their data.js does not expose study IDs per example.'],
['Q&As that use S4-Mito-Spin',S.s4_mentions,C.s4_mentions,''],
['Cross-study harm-breakthrough connections covered',S.connection_codes,C.connection_code_examples,'Codes like BA1, V1, W1, X1, each with several Q&As that name the studies (with PMIDs), what each measured and what the link predicts.'],
['Connection Q&As',S.connection_qas,0,''],
['Q&As on biological reserve and load',S.reserve_qas,'—',''],
['SAR answers that call the lookup tool',S.tool_call_rows,C.tool_call_examples,'The model learns to call sar_lookup with the phone and model number or FCC ID, match the exact variant and return the RF Safe page and six labeled readings.'],
['Map nodes',Object.values(S.nodes).reduce((a,b)=>a+b,0),150,'Ours: '+Object.entries(S.nodes).map(([k,v])=>v+' '+k+'s').join(', ')+'. Theirs: 9 topics, 97 concepts, 44 sources.'],
['Map edges',S.edges,C.edges,'Ours have 8 labeled kinds; theirs have 2 (concept, source).'],
['Edge kinds',Object.keys(S.edge_kinds).length,Object.keys(C.edge_kinds||{}).length,Object.entries(S.edge_kinds).map(([k,v])=>k+' '+v).join(', ')],
['"Unclassified" bucket',0,C.unclassified_count,'Every record has a topic from its tags.'],
['Dated batches on Latest',Object.keys(S.by_batch).length,0,'Their examples carry no dates.'],
];
const win=(a,b,i)=>{if(typeof a!=='number'||typeof b!=='number')return '';const low=i===14;return (low?a<b:a>b)?'win':''};
M.innerHTML=`<h1>Stats &amp; honest comparison</h1><p class="mute">As of ${esc(S.asOf)}. Our numbers are computed from the record store at build time. ChatGPT's come from the public data file of <a href="https://rf-safe-training-atlas.melanie.chatgpt.site/" rel="noopener">rf-safe-training-atlas.melanie.chatgpt.site</a>, fetched 2026-11-26. Where their file doesn't expose a measure, it says "—" rather than a guess.</p>
<div class="card" style="overflow-x:auto"><table><thead><tr><th>Measure</th><th>This atlas (v3)</th><th>ChatGPT atlas</th><th>Note</th></tr></thead><tbody>${rows.map((r,i)=>`<tr><td>${esc(r[0])}</td><td class="${win(r[1],r[2],i)}">${f(r[1])}</td><td>${f(r[2])}</td><td class="mute">${esc(r[3])}</td></tr>`).join('')}</tbody></table></div>
<h2>Where ours is not ahead, or the comparison is unfair</h2><div class="card"><ul>
<li>Their atlas indexes the 662 RF Safe article quizzes as a listing and pairs ${f(cm.articleCompanions)} with companion examples. We read the quiz articles too; see the article-quiz batch in Latest.</li>
<li>Most of our volume is earlier batches (v1, v1.1, v2), audited and fixed for v3. The v3 additions are ${f(S.v3_new)} new records.</li>
<li>Counting rows rewards size. The fair test is the blind head-to-head evaluation John runs on the two trained models; its questions are kept off this site so neither model can have seen them.</li></ul></div>
<h2>Our set, by topic</h2><div class="card" style="overflow-x:auto"><table><tbody>${Object.entries(S.by_topic).sort((a,b)=>b[1]-a[1]).map(([k,v])=>`<tr><td><a href="/?topic=${k}#details">${esc(A.topics.find(t=>t.id===k)?.label||k)}</a></td><td>${f(v)}</td></tr>`).join('')}</tbody></table></div>
<h2>By batch</h2><div class="card"><table><tbody>${Object.entries(S.by_batch).map(([k,v])=>`<tr><td>${esc(k)}</td><td>${f(v)}</td></tr>`).join('')}</tbody></table></div>`;
