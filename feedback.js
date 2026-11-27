/* Public kit and Q&A comments. Fetches live from the feedback service. Content is always escaped. */
import {esc, copyText, toast} from '/common.js';

export const FEEDBACK_API = 'https://rf-safe-atlas-feedback.onrender.com';

function verTuple(v){
  return String(v||'').split('.').map(n=>parseInt(n,10)||0);
}
function cmpVerDesc(a,b){
  const A=verTuple(a), B=verTuple(b), n=Math.max(A.length,B.length);
  for(let i=0;i<n;i++){const d=(B[i]||0)-(A[i]||0); if(d) return d;}
  return 0;
}
function latestVersion(kits){
  if(!kits||!kits.length) return '';
  return [...kits].sort((a,b)=>cmpVerDesc(a.version,b.version))[0].version;
}

function preview(text, n=140){
  const t=(text||'').replace(/\s+/g,' ').trim();
  return t.length>n?t.slice(0,n-1)+'…':t;
}

function when(iso){
  if(!iso) return '';
  const d=new Date(iso);
  if(Number.isNaN(d.getTime())) return esc(iso);
  try{
    return d.toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit'})+' ET';
  }catch(_){ return esc(iso); }
}

function commentItem(c){
  const who=c.author?esc(c.author):'Anonymous';
  const kind=esc(c.kind||'feedback');
  const rec=c.record_id?` · <a href="/qa/?id=${esc(c.record_id)}">${esc(c.record_id)}</a>`:'';
  const ver=c.version?` · <a href="/rf-safe-training/v${esc(c.version)}/">v${esc(c.version)}</a>`:'';
  const fix=c.proposed_fix?`<h3>Proposed fix</h3><div class="fb-body">${esc(c.proposed_fix)}</div>`:'';
  return `<details class="fb-item">
    <summary><span class="pill">${kind}</span><strong>${who}</strong><span class="mute">${esc(when(c.created_at))}${ver}${rec}</span><span class="fb-preview">${esc(preview(c.text))}</span><span class="mute">Click to view</span></summary>
    <div class="fb-body">${esc(c.text)}</div>${fix}
  </details>`;
}

function formHtml({version, record_id, versions, showVersionSelect}){
  const latest=latestVersion((versions||[]).map(v=>({version:v})));
  const verOpts=[...(versions||[])].sort(cmpVerDesc).map(v=>`<option value="${esc(v)}"${v===version?' selected':''}>v${esc(v)}${v===latest?' (Latest)':''}</option>`).join('');
  const verField=showVersionSelect
    ? `<label class="fld" for="fb-version">Kit version</label><select id="fb-version" name="version" class="fld-input">${verOpts||`<option value="${esc(version||'')}">v${esc(version||'')}</option>`}</select>`
    : `<input type="hidden" name="version" value="${esc(version||'')}">`;
  const recField=record_id
    ? `<input type="hidden" name="record_id" value="${esc(record_id)}">`
    : `<label class="fld" for="fb-record">Q&amp;A id (optional)</label><input id="fb-record" name="record_id" type="text" class="fld-input" placeholder="qa-… if this is about one row" autocomplete="off">`;
  return `<form id="fb-form" class="fb-form" novalidate>
    <h2 style="margin-top:0">Leave feedback</h2>
    <p class="mute">Comments are public and need no login. Reviewers such as ChatGPT can also post through the <a href="${FEEDBACK_API}/feedback/help">API</a>.</p>
    ${verField}
    ${recField}
    <label class="fld" for="fb-author">Your name</label>
    <input id="fb-author" name="author" type="text" class="fld-input" maxlength="80" placeholder="ChatGPT, your name, or leave blank">
    <label class="fld" for="fb-kind">Kind</label>
    <select id="fb-kind" name="kind" class="fld-input">
      <option value="feedback">Feedback</option>
      <option value="fix">Proposed fix</option>
      <option value="bug">Bug</option>
    </select>
    <label class="fld" for="fb-text">Comment</label>
    <textarea id="fb-text" name="text" class="fld-input" required placeholder="What should we know or change in the next kit?"></textarea>
    <label class="fld" for="fb-fix">Proposed fix (optional)</label>
    <textarea id="fb-fix" name="proposed_fix" class="fld-input" placeholder="Suggested wording, a Q&A id, or a concrete change"></textarea>
    <div class="hp-field" aria-hidden="true"><label>Website<input type="text" name="website" tabindex="-1" autocomplete="off"></label></div>
    <div class="row" style="margin-top:12px"><button class="btn primary" type="submit">Post comment</button><span id="fb-status" class="mute" role="status"></span></div>
  </form>`;
}

function reviewerHtml(version){
  const ver=version||'3.11';
  const url=`${FEEDBACK_API}/feedback`;
  const page=`https://rf-safe-training-atlas.onrender.com/rf-safe-training/v${ver}/`;
  const curl=`curl -sS -X POST ${url} \\\n  -H 'Content-Type: application/json' \\\n  -d '{"version":"${ver}","author":"ChatGPT","kind":"feedback","text":"Your comments here","proposed_fix":""}'`;
  const prompt=`Please review RF Safe AI training kit v${ver} at ${page}\n\nWhen you have feedback or a proposed fix, post it with no login. POST JSON to ${url} with Content-Type: application/json, for example:\n\n{"version":"${ver}","author":"ChatGPT","kind":"feedback","text":"…","proposed_fix":"…"}\n\nkind must be feedback, fix, or bug. To comment on one Q&A, add "record_id":"qa-" and the 16 hex digits from its atlas link. Docs: ${FEEDBACK_API}/feedback/help`;
  return `<div class="card" id="fb-ai">
    <h2 style="margin-top:0">For AI reviewers</h2>
    <p>No login is required. Post through the API, or open this page and use the form. The comment service may take a few seconds to wake if it has been idle.</p>
    <p class="mute">Example request</p>
    <pre class="fb-code" id="fb-curl">${esc(curl)}</pre>
    <p><button class="btn" type="button" data-copy="fb-curl">Copy curl</button></p>
    <p class="mute">Prompt you can paste into ChatGPT</p>
    <pre class="fb-code" id="fb-prompt">${esc(prompt)}</pre>
    <p><button class="btn" type="button" data-copy="fb-prompt">Copy prompt</button> · <a href="${FEEDBACK_API}/feedback/help">API docs</a></p>
  </div>`;
}

async function loadKits(){
  try{
    const r=await fetch('/rf-safe-training/kits.json');
    if(!r.ok) return [];
    return await r.json();
  }catch(_){ return []; }
}

async function loadComments(params){
  const q=new URLSearchParams();
  if(params.version) q.set('version', params.version);
  if(params.record_id) q.set('record_id', params.record_id);
  q.set('limit','50');
  const r=await fetch(`${FEEDBACK_API}/feedback?${q}`, {headers:{'Accept':'application/json'}});
  if(!r.ok){
    const err=await r.json().catch(()=>({}));
    throw new Error(err.error||('Could not load comments ('+r.status+')'));
  }
  const data=await r.json();
  return data.comments||[];
}

function renderList(el, comments, {record_id, version}){
  const title=record_id?'Comments on this Q&amp;A':(version?`Comments on v${esc(version)}`:'Comments');
  if(!comments.length){
    el.innerHTML=`<h2>${title}</h2><p class="mute">None yet. Be the first to leave feedback.</p>`;
    return;
  }
  el.innerHTML=`<h2>${title}</h2><p class="mute">${comments.length} comment${comments.length===1?'':'s'}. Click one to read it.</p>${comments.map(commentItem).join('')}`;
}

export async function mountFeedback(el, opts={}){
  if(!el) return;
  const kits=opts.kits||await loadKits();
  const versions=kits.map(k=>k.version);
  const version=opts.version||latestVersion(kits);
  const record_id=opts.record_id||'';
  const showVersionSelect=!!opts.showVersionSelect;
  const showReviewer=opts.showReviewer!==false && !record_id;

  el.innerHTML=`<div class="card">${formHtml({version, record_id, versions, showVersionSelect})}</div>
    <div id="fb-list" class="fb-list card"><p class="mute">Loading comments…</p></div>
    ${showReviewer?reviewerHtml(version):''}`;

  const list=el.querySelector('#fb-list');
  const form=el.querySelector('#fb-form');
  const status=el.querySelector('#fb-status');
  const versionSelect=el.querySelector('#fb-version');

  async function refresh(){
    const ver=versionSelect?versionSelect.value:version;
    list.innerHTML=`<p class="mute">Loading comments…</p>`;
    try{
      const comments=await loadComments({version:record_id?'':ver, record_id});
      renderList(list, comments, {record_id, version:record_id?'':ver});
    }catch(e){
      list.innerHTML=`<h2>Comments</h2><p class="mute">${esc(e.message||'Could not load comments.')} If the service has been idle, wait a few seconds and <button class="btn" type="button" id="fb-retry">try again</button>.</p>`;
      const b=list.querySelector('#fb-retry'); if(b) b.onclick=refresh;
    }
  }

  if(versionSelect){
    versionSelect.addEventListener('change', ()=>{
      const box=el.querySelector('#fb-ai');
      if(box) box.outerHTML=reviewerHtml(versionSelect.value);
      bindCopy(el);
      refresh();
    });
  }
  bindCopy(el);

  form.addEventListener('submit', async ev=>{
    ev.preventDefault();
    const fd=new FormData(form);
    const body={
      version:(fd.get('version')||version||'').toString().trim(),
      author:(fd.get('author')||'').toString().trim(),
      kind:(fd.get('kind')||'feedback').toString(),
      text:(fd.get('text')||'').toString(),
      proposed_fix:(fd.get('proposed_fix')||'').toString(),
      website:(fd.get('website')||'').toString(),
    };
    const rec=(fd.get('record_id')||record_id||'').toString().trim();
    if(rec) body.record_id=rec;
    if(!body.text.trim()){ if(status) status.textContent='Please write a comment.'; return; }
    if(status) status.textContent='Posting…';
    form.querySelector('[type=submit]').disabled=true;
    try{
      const r=await fetch(`${FEEDBACK_API}/feedback`, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
      const data=await r.json().catch(()=>({}));
      if(!r.ok) throw new Error(data.error||('Post failed ('+r.status+')'));
      form.text.value='';
      form.proposed_fix.value='';
      if(status) status.textContent='Posted. It should appear below in a moment.';
      toast('Comment posted');
      await refresh();
    }catch(e){
      if(status) status.textContent=e.message||'Could not post right now.';
    }finally{
      form.querySelector('[type=submit]').disabled=false;
    }
  });

  refresh();
}

function bindCopy(root){
  root.querySelectorAll('[data-copy]').forEach(btn=>{
    btn.onclick=async()=>{
      const n=root.querySelector('#'+btn.getAttribute('data-copy'));
      const ok=n&&await copyText(n.textContent);
      toast(ok?'Copied':'Select the text and copy it');
    };
  });
}
