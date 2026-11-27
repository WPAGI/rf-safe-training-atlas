import {chrome,atlas,esc} from '/common.js';
chrome('/quality/');const M=document.getElementById('main');const A=await atlas();const S=A.stats;const f=n=>(n??0).toLocaleString();
const D=S.dropped||{},F=S.fix_kinds||{};
M.innerHTML=`<h1>Reviewed by: the quality gate</h1>
<p>Every record passes the same gate before it reaches training or this site. The gate is code (in the kit under <code>tools/audit.py</code>, <code>tools/hedge.py</code> and <code>tools/dehedge.py</code>), so every result below can be re-run.</p>
<div class="card"><h2 style="margin-top:0">Reviewed by</h2><ul>
<li><b>RF Safe AI's audit pipeline</b>: checks each record against RF Safe's written positions (John Coates's published articles and posts, the terminology table and the standards-shortcomings file), the Harm Mechanism Map, the Biological Reserve Thesis and the PubMed abstracts of every cited study.</li>
<li><b>Corrections</b>: anyone at RF Safe can send a Q&amp;A link. The fix is made to that one record, its ID and link stay the same, and the change is listed on its page.</li></ul></div>
<div class="card"><h2 style="margin-top:0">Checks run on every record</h2><table><tbody>
<tr><td>PubMed IDs exist and aren't retracted</td><td>Each PMID is matched to a local abstract or RF Safe study page (${f(S.unique_pmids)} distinct studies cited); retracted PMIDs are dropped.</td></tr>
<tr><td>Numbers trace to the cited studies</td><td>Numbers in an answer that aren't in its cited abstracts are flagged for review.</td></tr>
<tr><td>Limits come with their shortcomings first</td><td>Any "within limits means safe" wording without the heating-only basis, the 1996 date, the test distance or EHT v. FCC is flagged.</td></tr>
<tr><td>EHT v. FCC stated correctly</td><td>2021, "arbitrary and capricious", remanded, not vacated.</td></tr>
<tr><td>Disease framing</td><td>No direct "RF causes cancer/autism" claims; disease answers lead with the upstream case: low-fidelity biology, S4-Mito-Spin and biological reserve.</td></tr>
<tr><td>Hedging gate</td><td>Phrases that dilute the position without evidence ("more research is needed", "the science is mixed", "it's possible that"…) are flagged; new v3 records must pass with none.</td></tr>
<tr><td>Steady-signal nulls</td><td>Said as "pulsed fields do more", never "steady fields do nothing".</td></tr>
<tr><td>Names and facts</td><td>S4-Mito-Spin spelling; ceLLM = cellular Latent Learning Model; RF Safe is a brand of Quanta X Technology; John Coates is the founder; the air-tube headset is discontinued; no sale is running.</td></tr>
<tr><td>Privacy</td><td>No keys, tokens, customer emails or order numbers reach training or this site.</td></tr>
<tr><td>Leakage</td><td>Training prompts may not match evaluation prompts exactly or nearly (80% word overlap); validation prompts may not appear in training; duplicate pairs are removed.</td></tr></tbody></table></div>
<div class="card"><h2 style="margin-top:0">What the gate changed for v3</h2><p>${f(S.fixed)} records fixed in place:</p><ul>${Object.entries(F).sort((a,b)=>b[1]-a[1]).map(([k,v])=>`<li>${esc(k)}: ${f(v)}</li>`).join('')}</ul>
<p>Removed from training (kept in the record store with a reason):</p><ul>${Object.entries(D).sort((a,b)=>b[1]-a[1]).map(([k,v])=>`<li>${esc(k==='null'?'other':k)}: ${f(v)}</li>`).join('')}</ul>
<p>${f(S.review)} record(s) held for a decision. ${f(S.held_eval)} evaluation items are held out of training.</p></div>`;
