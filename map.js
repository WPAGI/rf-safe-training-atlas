import * as THREE from 'three';
import {OrbitControls} from '/vendor/OrbitControls.js';
import {chrome,atlas,index,esc,qaUrl,TOPIC_COLORS,EDGE_KINDS,topicPill} from '/common.js';
chrome('/');
const A=await atlas(); const IDX=await index(); const QI=new Map(IDX.map(x=>[x[0],x]));
const S=A.stats, nodes=A.nodes, edges=A.edges, byId=new Map(nodes.map(n=>[n.id,n]));
const TL=Object.fromEntries(A.topics.map(t=>[t.id,t.label]));
document.getElementById('kpis').innerHTML=[[S.public_qas.toLocaleString(),'public Q&As, all linkable'],[S.connection_codes,'harm-breakthrough connections'],[S.connection_qas,'connection Q&As naming studies'],[S.unique_pmids.toLocaleString(),'distinct PubMed studies cited'],[S.tool_call_rows,'SAR tool-call examples'],[S.edges.toLocaleString(),'labeled edges, 8 kinds'],[0,'unclassified']].map(([b,s])=>`<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join('');
// ---------- adjacency ----------
const adj=new Map(nodes.map(n=>[n.id,[]]));for(const e of edges){adj.get(e.a)?.push(e);adj.get(e.b)?.push(e)}
// ---------- layout (seeded, deterministic) ----------
let seed=7;const rnd=()=>{seed=(seed*16807)%2147483647;return seed/2147483647};
const topics=nodes.filter(n=>n.type==='topic');const TP={};
topics.forEach((t,i)=>{const k=topics.length,phi=Math.acos(1-2*(i+.5)/k),th=Math.PI*(1+Math.sqrt(5))*i;const R=t.id==='reserve'?0:300;t.p=new THREE.Vector3(R*Math.cos(th)*Math.sin(phi),R*Math.cos(phi),R*Math.sin(th)*Math.sin(phi));TP[t.topic]=t.p});
const rv=()=>new THREE.Vector3(rnd()-.5,rnd()-.5,rnd()-.5);
for(const n of nodes){if(n.p)continue;const base=TP[n.topic]||new THREE.Vector3();
 if(n.type==='concept')n.p=base.clone().add(rv().normalize().multiplyScalar(55+rnd()*45));
 else if(n.type==='connection')n.p=TP['harm-map'].clone().multiplyScalar(.5).add(rv().normalize().multiplyScalar(70+rnd()*80));
 else n.p=rv().multiplyScalar(500)}
// light force relaxation: sources pulled to neighbours, everything repelled a bit
const movable=nodes.filter(n=>n.type==='source');const others=nodes.filter(n=>n.type!=='topic');
for(let it=0;it<60;it++){
 for(const n of movable){const nb=adj.get(n.id);if(!nb.length)continue;const c=new THREE.Vector3();let w=0;
  for(const e of nb){const o=byId.get(e.a===n.id?e.b:e.a);if(!o)continue;const ww=(e.kind==='topic-concept'||e.kind==='bears-on-reserve')?3:1;c.addScaledVector(o.p,ww);w+=ww}
  if(w){c.multiplyScalar(1/w);n.p.lerp(c,.3)}}
 for(let k=0;k<others.length;k++){const a=others[k];for(let j=0;j<6;j++){const b=others[(k*31+j*97+it)%others.length];if(a===b)continue;const d=a.p.clone().sub(b.p);const L=d.length()||1;if(L<30){d.multiplyScalar((30-L)/L*.5);if(a.type==='source')a.p.add(d);if(b.type==='source')b.p.sub(d)}}}}
// ---------- scene ----------
const wrap=document.getElementById('mapwrap'),el=document.getElementById('map');
const renderer=new THREE.WebGLRenderer({antialias:true,alpha:true});renderer.setPixelRatio(Math.min(2,devicePixelRatio));el.append(renderer.domElement);
const scene=new THREE.Scene();const cam=new THREE.PerspectiveCamera(55,1,1,6000);cam.position.set(0,120,900);
const ctl=new OrbitControls(cam,renderer.domElement);ctl.enableDamping=true;ctl.autoRotate=true;ctl.autoRotateSpeed=.35;
scene.add(new THREE.AmbientLight(0xffffff,1.1));const dl=new THREE.DirectionalLight(0xffffff,1.2);dl.position.set(1,1,1);scene.add(dl);
const SIZE={topic:11,connection:6,concept:4.5,source:2.8};const geo=new THREE.SphereGeometry(1,16,12);
const meshes=[];const TYPEC={source:'#9fb0cc'};
for(const n of nodes){const col=n.type==='connection'?TOPIC_COLORS['harm-map']:n.type==='source'?TYPEC.source:(TOPIC_COLORS[n.topic]||'#ccc');
 const m=new THREE.Mesh(geo,new THREE.MeshStandardMaterial({color:col,emissive:col,emissiveIntensity:n.type==='topic'?.55:.25,transparent:true,opacity:1}));
 const s=SIZE[n.type]*(n.type==='topic'&&n.id==='t:reserve'?1.4:1)*(n.type==='concept'?Math.min(1.8,.8+Math.log10(1+n.n)/3):1);m.scale.setScalar(s);m.position.copy(n.p);m.userData=n;n.mesh=m;scene.add(m);meshes.push(m)}
const lines={};
for(const k of Object.keys(EDGE_KINDS)){const pos=[];for(const e of edges){if(e.kind!==k)continue;const a=byId.get(e.a),b=byId.get(e.b);if(!a||!b)continue;pos.push(a.p.x,a.p.y,a.p.z,b.p.x,b.p.y,b.p.z)}
 const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));
 const op={'concept-link':.10,'concept-source':.07,'topic-concept':.22,'connection-concept':.14}[k]??.42;
 const L=new THREE.LineSegments(g,new THREE.LineBasicMaterial({color:EDGE_KINDS[k][1],transparent:true,opacity:op,depthWrite:false}));L.userData={k,op};scene.add(L);lines[k]=L}
const hlGeo=new THREE.BufferGeometry();const hl=new THREE.LineSegments(hlGeo,new THREE.LineBasicMaterial({color:0xffffff,transparent:true,opacity:.95}));scene.add(hl);
// labels for topics
const labels=[];for(const t of topics){const d=document.createElement('div');d.className='label3d';d.textContent=t.label;wrap.append(d);labels.push([t,d])}
let selLabel=document.createElement('div');selLabel.className='label3d';selLabel.style.color='#ffb347';wrap.append(selLabel);
function resize(){const w=wrap.clientWidth,h=wrap.clientHeight;renderer.setSize(w,h);cam.aspect=w/h;cam.updateProjectionMatrix()}addEventListener('resize',resize);resize();
// ---------- legend & filters ----------
const typeOn={topic:true,concept:true,connection:true,source:true};const kindOn=Object.fromEntries(Object.keys(EDGE_KINDS).map(k=>[k,true]));
const cnt={};nodes.forEach(n=>cnt[n.type]=(cnt[n.type]||0)+1);const ecnt={};edges.forEach(e=>ecnt[e.kind]=(ecnt[e.kind]||0)+1);
document.getElementById('legend').innerHTML=`<details ${innerWidth>1000?'open':''}><summary style="cursor:pointer;font-weight:700">Legend &amp; filters</summary><h4>Points</h4>`+[['topic','Topics','#ffb347'],['concept','Concepts (topic colour)','#5cc8ff'],['connection','Harm-breakthrough connections','#ff6b9a'],['source','Studies (PMID)','#9fb0cc']].map(([t,l,c])=>`<label><input type="checkbox" data-type="${t}" checked><span class="sw" style="background:${c}"></span>${l} (${cnt[t]||0})</label>`).join('')+
`<h4>Edges (labeled)</h4>`+Object.entries(EDGE_KINDS).map(([k,[l,c]])=>`<label><input type="checkbox" data-kind="${k}" checked><span class="ln" style="background:${c}"></span>${l} (${ecnt[k]||0})</label>`).join('')+
`<h4>Topic colours</h4>`+A.topics.map(t=>`<label><a href="?topic=${t.id}#details" style="display:flex;gap:7px;align-items:center;color:inherit;text-decoration:none"><span class="sw" style="background:${TOPIC_COLORS[t.id]}"></span>${esc(t.label)}</a></label>`).join('')+'</details>';
document.getElementById('legend').addEventListener('change',e=>{const t=e.target;if(t.dataset.type){typeOn[t.dataset.type]=t.checked}if(t.dataset.kind){kindOn[t.dataset.kind]=t.checked}apply()});
let mode=null,sel=null;
function apply(){const focus=mode==='conn'?n=>n.type==='connection'||n.id==='t:reserve'||n.id==='t:harm-map'||(n.type==='source'&&adj.get(n.id).some(e=>e.kind==='connection-source')):mode==='res'?n=>n.id==='t:reserve'||adj.get('t:reserve').some(e=>e.a===n.id||e.b===n.id)||n.topic==='reserve':null;
 for(const m of meshes){const n=m.userData;m.visible=typeOn[n.type];m.material.opacity=focus?(focus(n)?1:.12):1}
 for(const [k,L] of Object.entries(lines)){L.visible=kindOn[k];const connK=['connection-source','shared-source','builds-on','bears-on-reserve'].includes(k);L.material.opacity=mode==='conn'?(connK?.75:.03):mode==='res'?(k==='bears-on-reserve'?.95:.04):L.userData.op}}
function toggle(btn,m){mode=mode===m?null:m;document.querySelectorAll('.maptools [aria-pressed]').forEach(b=>b.setAttribute('aria-pressed','false'));if(mode)btn.setAttribute('aria-pressed','true');apply();if(mode==='res')select(byId.get('t:reserve'));if(mode==='conn'&&!sel)select(byId.get('t:harm-map'))}
document.getElementById('hlConn').onclick=e=>toggle(e.currentTarget,'conn');document.getElementById('hlRes').onclick=e=>toggle(e.currentTarget,'res');
document.getElementById('reset').onclick=()=>{mode=null;sel=null;hlGeo.setAttribute('position',new THREE.Float32BufferAttribute([],3));selLabel.textContent='';apply();cam.position.set(0,120,900);ctl.target.set(0,0,0);ctl.autoRotate=true;document.querySelectorAll('.maptools [aria-pressed]').forEach(b=>b.setAttribute('aria-pressed','false'))};
// ---------- picking ----------
const ray=new THREE.Raycaster(),mv=new THREE.Vector2(),tip=document.getElementById('tip');let down=null;
function pick(ev){const r=renderer.domElement.getBoundingClientRect();mv.x=((ev.clientX-r.left)/r.width)*2-1;mv.y=-((ev.clientY-r.top)/r.height)*2+1;ray.setFromCamera(mv,cam);const h=ray.intersectObjects(meshes.filter(m=>m.visible),false);return h[0]?.object.userData}
renderer.domElement.addEventListener('pointermove',ev=>{const n=pick(ev);if(n){tip.style.display='block';const r=wrap.getBoundingClientRect();tip.style.left=(ev.clientX-r.left+14)+'px';tip.style.top=(ev.clientY-r.top+10)+'px';tip.innerHTML=`<b>${esc(n.label)}</b><br><span class="mute">${n.type}${n.n?' · '+n.n+' Q&As':''}</span>`;renderer.domElement.style.cursor='pointer'}else{tip.style.display='none';renderer.domElement.style.cursor=''}});
renderer.domElement.addEventListener('pointerdown',ev=>down=[ev.clientX,ev.clientY]);
renderer.domElement.addEventListener('pointerup',ev=>{if(down&&Math.hypot(ev.clientX-down[0],ev.clientY-down[1])<6){const n=pick(ev);if(n){select(n);history.replaceState(null,'',`?${n.type==='topic'?'topic='+n.topic:'node='+encodeURIComponent(n.id)}#details`)}}});
// ---------- details ----------
const det=document.getElementById('details');
function nodeLink(n){return `<a href="?${n.type==='topic'?'topic='+n.topic:'node='+encodeURIComponent(n.id)}#details" data-node="${esc(n.id)}">${esc(n.label)}</a>`}
function select(n,fly=true){sel=n;ctl.autoRotate=false;
 const pos=[];for(const e of adj.get(n.id)){const a=byId.get(e.a),b=byId.get(e.b);if(a&&b&&a.mesh.visible&&b.mesh.visible)pos.push(a.p.x,a.p.y,a.p.z,b.p.x,b.p.y,b.p.z)}
 hlGeo.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));selLabel.textContent=n.label;
 if(fly){const dir=cam.position.clone().sub(ctl.target).normalize();ctl.target.copy(n.p);cam.position.copy(n.p.clone().add(dir.multiplyScalar(n.type==='topic'?560:320)))}
 const groups={};for(const e of adj.get(n.id)){const o=byId.get(e.a===n.id?e.b:e.a);if(!o)continue;(groups[e.kind]=groups[e.kind]||[]).push([o,e.w])}
 const ex=(n.ex||[]).map(id=>QI.get(id)).filter(Boolean);
 let h=`<p class="mute" style="margin:0">${n.type==='connection'?'Harm-breakthrough connection':n.type}${n.date?' · filed '+n.date:''}</p><h2 style="margin:.2em 0">${esc(n.label)}</h2>`;
 if(n.type==='topic')h+=`<p>${esc(n.desc)}</p>`;
 if(n.type==='connection'){h+=`<p>${esc(n.desc)}</p>${n.shared?`<p><b>Shared endpoint or mechanism:</b> ${esc(n.shared)}</p>`:''}${n.bridges?`<p><b>Bridges:</b> ${esc(n.bridges)}</p>`:''}<p><a class="btn" href="/connections/#${esc(n.code)}">All Q&amp;As for ${esc(n.code)}</a></p>`}
 if(n.type==='concept')h+=`<p>${esc(n.desc)}</p>`;
 if(n.type==='source')h+=`<p>${esc(n.title)}</p><p><a href="${esc(n.url)}" target="_blank" rel="noopener">Open the study (PMID ${esc(n.pmid)})</a> · cited by ${n.n} public Q&amp;As</p>`;
 const order=['bears-on-reserve','builds-on','shared-source','connection-source','connection-concept','topic-concept','concept-source','concept-link'];
 for(const k of order){const g=groups[k];if(!g)continue;g.sort((a,b)=>b[1]-a[1]);h+=`<h4 style="margin:12px 0 4px">${EDGE_KINDS[k][0]} (${g.length})</h4><div>${g.slice(0,24).map(([o])=>`<span class="pill">${nodeLink(o)}</span>`).join('')}${g.length>24?` <span class="mute">+${g.length-24} more</span>`:''}</div>`}
 h+=`<h4 style="margin:14px 0 4px">Q&amp;As (${n.n||ex.length}${ex.length<(n.n||0)?', showing '+ex.length:''})</h4>`+ex.map(x=>`<a class="qa-item" href="${qaUrl(x[0])}"><div class="q">${esc(x[1])}</div><div class="m">${esc(x[5])} · ${x[6]||''}${x[8]?' · '+x[8]+' PMID':''}</div></a>`).join('');
 const f=n.type==='topic'?`topic=${n.topic}`:n.type==='concept'?`concept=${n.id.slice(2)}`:n.type==='connection'?`code=${n.code}`:`pmid=${n.pmid}`;
 h+=`<p><a class="btn primary" href="/browse/?${f}">Browse all in search</a></p>`;
 det.innerHTML=h;det.querySelectorAll('[data-node]').forEach(a=>a.onclick=ev=>{ev.preventDefault();const o=byId.get(a.dataset.node);select(o);history.replaceState(null,'',a.getAttribute('href'))})}
document.getElementById('topicpicks').innerHTML=A.topics.map(t=>topicPill(t.id,t.label)).join('');
// find
const fl=document.getElementById('findlist');fl.innerHTML=nodes.filter(n=>n.type!=='source'||n.n>5).map(n=>`<option value="${esc(n.label)}">`).join('');
document.getElementById('find').addEventListener('change',e=>{const v=e.target.value.toLowerCase().trim();const n=nodes.find(n=>n.label.toLowerCase()===v)||nodes.find(n=>n.label.toLowerCase().startsWith(v))||nodes.find(n=>(n.code||'').toLowerCase()===v)||nodes.find(n=>n.label.toLowerCase().includes(v));if(n){select(n);document.getElementById('details').scrollIntoView({behavior:'smooth',block:'nearest'})}});
// deep link
const qs=new URLSearchParams(location.search);const qt=qs.get('topic'),qn=qs.get('node');
if(qt&&byId.get('t:'+qt))select(byId.get('t:'+qt));else if(qn&&byId.get(qn))select(byId.get(qn));
if((qt||qn)&&location.hash==='#details')setTimeout(()=>det.scrollIntoView({block:'start'}),50);
// list fallback
const lb=document.getElementById('listbody');
lb.innerHTML=A.topics.map(t=>{const tn=byId.get('t:'+t.id);const cs=nodes.filter(n=>n.type==='concept'&&n.topic===t.id&&n.n).sort((a,b)=>b.n-a.n);const hs=t.id==='harm-map'?nodes.filter(n=>n.type==='connection'):t.id==='reserve'?adj.get('t:reserve').filter(e=>e.kind==='bears-on-reserve').map(e=>byId.get(e.a==='t:reserve'?e.b:e.a)):[];
 return `<details><summary>${esc(t.label)} · ${tn?.n||0} Q&amp;As</summary><p>${esc(t.desc)}</p><p><a href="/browse/?topic=${t.id}">All ${esc(t.label)} Q&amp;As</a> · <a href="?topic=${t.id}#details">Show on map</a></p>${cs.length?`<p><b>Concepts:</b> ${cs.map(c=>`<a class="pill" href="/browse/?concept=${c.id.slice(2)}">${esc(c.label)} (${c.n})</a>`).join('')}</p>`:''}${hs.length?`<p><b>${t.id==='reserve'?'Connections bearing on reserve':'Connections'}:</b> ${hs.map(h=>`<a class="pill" href="/connections/#${h.code}">${esc(h.label)}</a>`).join('')}</p>`:''}</details>`}).join('');
// render loop
const v=new THREE.Vector3();
function frame(){ctl.update();renderer.render(scene,cam);const w=wrap.clientWidth,h=wrap.clientHeight;
 for(const [t,d] of labels){v.copy(t.p).project(cam);const vis=v.z<1&&typeOn.topic;d.style.display=vis?'block':'none';if(vis){d.style.left=((v.x+1)/2*w)+'px';d.style.top=((1-v.y)/2*h)+'px'}}
 if(sel&&sel.type!=='topic'){v.copy(sel.p).project(cam);selLabel.style.display=v.z<1?'block':'none';selLabel.style.left=((v.x+1)/2*w)+'px';selLabel.style.top=((1-v.y)/2*h-14)+'px'}else selLabel.style.display='none';
 requestAnimationFrame(frame)}
apply();frame();
