// Public catalog projection is independent of WebGL and bounds each 3D page.
const PAGE_SIZE=48, OWNERS=['SZLHOLDINGS','betterwithage'], KINDS=['space','model','dataset'];
function revisionId(x){return typeof x==='string'&&/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/.test(x)?x:null;}
function publicNode(n,stale){
 if(!n||!OWNERS.includes(n.owner)||!KINDS.includes(n.kind)||typeof n.slug!=='string'||!/^[A-Za-z0-9_.-]+$/.test(n.slug)||n.slug==='.'||n.slug.includes('..')||typeof n.repo_id!=='string'||n.repo_id.toLowerCase()!==(n.owner+'/'+n.slug).toLowerCase()||n.id!==n.kind+':'+n.repo_id)return null;
 const revision=revisionId(n.revision),runtime_revision=n.kind==='space'?revisionId(n.runtime_revision):null;
 const revision_relation=n.kind!=='space'?'NOT_APPLICABLE':!revision||!runtime_revision?'UNOBSERVED':revision===runtime_revision?'MATCH':'MISMATCH';
 const url='https://huggingface.co/'+(n.kind==='space'?'spaces/':n.kind==='dataset'?'datasets/':'')+n.repo_id;
 const observation_state=stale?'STALE':['FRESH','PARTIAL','STALE','UNAVAILABLE'].includes(n.observation_state)?n.observation_state:'UNAVAILABLE';
 const runtime_stage=n.kind!=='space'?'NOT_APPLICABLE':typeof n.runtime_stage==='string'&&/^[A-Z_]{1,40}$/.test(n.runtime_stage)?n.runtime_stage:'UNKNOWN';
 return {...n,url,revision,runtime_revision,revision_relation,observation_state,runtime_stage,revision_url:revision?url+'/tree/'+revision:null};
}
function projectCatalog(data,f={},requested=0,stale=false){
 const seen=new Set(),nodes=[];
 for(const raw of Array.isArray(data?.nodes)?data.nodes:[]){const n=publicNode(raw,stale);if(n&&!seen.has(n.id)){seen.add(n.id);nodes.push(n);}}
 const q=(f.query||'').trim().toLowerCase();
 const matches=nodes.filter(n=>(!f.kind||n.kind===f.kind)&&(!f.owner||n.owner===f.owner)&&(!f.relation||n.revision_relation===f.relation)&&(!f.freshness||(f.freshness==='FRESH'?n.observation_state==='FRESH':n.observation_state!=='FRESH'))&&n.repo_id.toLowerCase().includes(q));
 const pages=Math.max(1,Math.ceil(matches.length/PAGE_SIZE)),page=Math.min(pages-1,Math.max(0,Number.isInteger(requested)?requested:0));
 return {nodes:matches.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE),page,pages,matched:matches.length,total:nodes.length,counts:Object.fromEntries(KINDS.map(k=>[k,nodes.filter(n=>n.kind===k).length]))};
}
if(typeof module!=='undefined'&&module.exports)module.exports={projectCatalog,publicNode,PAGE_SIZE};
if(typeof document!=='undefined'){
const panel=document.createElement('section');panel.id='catalog-panel';
panel.innerHTML=`<details><summary>Explore public catalog <span id="catalog-count"></span></summary>
<p id="catalog-state" role="status">Connecting to public Hugging Face metadata...</p>
<p class="catalog-note">Public metadata only. Provider RUNNING is not app health. Revision MATCH compares reported identifiers, not artifact provenance or training proof. Lines show catalog membership.</p>
<p id="catalog-overview" class="catalog-note"></p><div class="catalog-filters">
<label>Search <input id="catalog-search" type="search" placeholder="Name or namespace"></label>
<label>Type <select id="catalog-kind"><option value="">All types</option><option selected value="space">Spaces</option><option value="model">Models</option><option value="dataset">Datasets</option></select></label>
<label>Owner <select id="catalog-owner"><option value="">Both owners</option><option>SZLHOLDINGS</option><option>betterwithage</option></select></label>
<label>Revision relation <select id="catalog-relation"><option value="">Any</option><option>MATCH</option><option>MISMATCH</option><option>UNOBSERVED</option><option>NOT_APPLICABLE</option></select></label>
<label>Observation <select id="catalog-freshness"><option value="">Any</option><option>FRESH</option><option value="NONFRESH">Not fresh</option></select></label></div>
<nav class="catalog-pagination" aria-label="Catalog and 3D pages"><button id="catalog-prev" type="button">Previous</button><span id="catalog-page" aria-live="polite"></span><button id="catalog-next" type="button">Next</button></nav>
<p id="catalog-scene-note" class="catalog-note"></p><div id="catalog-results"></div>
<details><summary>Freshness by source</summary><div id="catalog-sources"></div></details><a href="/api/catalog" target="_blank" rel="noopener">Open catalog JSON</a></details>`;
document.body.append(panel);
const by=id=>document.getElementById('catalog-'+(id==='query'?'search':id)),filters=['query','kind','owner','relation','freshness'];
let catalog=null,unavailable=false,page=0,sceneReady=false;
function focusRow(id,action){const el=Array.from(by('results').querySelectorAll('[data-catalog-id]')).find(e=>e.dataset.catalogId===id&&e.dataset.action===action&&!e.disabled);(el||by('query')).focus({preventScroll:true});}
function link(n,action,url,label){const a=document.createElement('a');a.href=url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=label;a.dataset.catalogId=n.id;a.dataset.action=action;return a;}
function draw(){
 const active=document.activeElement,restore=by('results').contains(active)&&active.dataset.catalogId?[active.dataset.catalogId,active.dataset.action]:null;
 const view=projectCatalog(catalog,Object.fromEntries(filters.map(k=>[k,by(k).value])),page,unavailable);page=view.page;
 by('count').textContent=catalog?' | '+view.matched+'/'+view.total+' observed':'';
 by('overview').textContent=Object.entries(view.counts).map(([k,v])=>v+' '+k+'s').join(' | ')+' observed; private assets excluded.';
 by('state').textContent=unavailable?'UNAVAILABLE - retained observations are STALE':catalog?catalog.state+' | '+(catalog.refreshing?'refreshing | ':'')+'served '+new Date(catalog.served_at).toLocaleTimeString()+' | '+catalog.sources.filter(s=>s.truncated||s.state!=='FRESH').length+' limited/non-fresh sources':'Connecting...';
 by('page').textContent='Page '+(page+1)+'/'+view.pages+' | '+view.nodes.length+'/'+view.matched+' matches | 3D limit '+PAGE_SIZE;
 by('prev').disabled=page===0;by('next').disabled=page+1>=view.pages;
 by('scene-note').textContent=sceneReady?'View in 3D inspects a node on this page.':'3D unavailable or initializing; repository links still work.';
 const result=by('results');result.replaceChildren();
 for(const n of view.nodes){
  const row=document.createElement('article');row.className='catalog-result';row.dataset.stage=n.observation_state==='FRESH'?n.runtime_stage:'STALE';
  row.append(link(n,'repo',n.url,n.repo_id));
  const detail=document.createElement('small');detail.textContent=[n.kind,n.runtime_stage,n.observation_state,'reported revision '+n.revision_relation,(n.revision||'revision unknown').slice(0,12)].join(' | ');row.append(detail);
  const actions=document.createElement('div');actions.className='catalog-actions';
  if(n.revision_url)actions.append(link(n,'revision',n.revision_url,'Pinned revision'));
  const b=document.createElement('button');b.type='button';b.textContent='View in 3D';b.disabled=!sceneReady;b.dataset.catalogId=n.id;b.dataset.action='focus';b.setAttribute('aria-label','View '+n.repo_id+' in 3D');
  b.addEventListener('click',()=>window.dispatchEvent(new CustomEvent('cosmos-catalog-focus',{detail:{id:n.id}})));
  actions.append(b);row.append(actions);result.append(row);
 }
 if(!view.nodes.length)result.textContent=view.total?'No matching repositories.':'No public observations available yet.';
 by('sources').replaceChildren();
 for(const s of catalog?.sources||[]){const r=document.createElement('p');r.textContent=s.owner+' / '+s.kind+': '+(unavailable?'STALE / connection unavailable':s.state)+' | '+(s.observed_at?new Date(s.observed_at).toLocaleString():'never observed')+(s.truncated?' | limited results':'');by('sources').append(r);}
 window.dispatchEvent(new CustomEvent('cosmos-catalog',{detail:{nodes:view.nodes}}));if(restore)focusRow(...restore);
}
for(const k of filters)by(k).addEventListener('input',()=>{page=0;draw();});
by('prev').addEventListener('click',()=>{page--;draw();if(by('prev').disabled)(by('next').disabled?by('query'):by('next')).focus();});by('next').addEventListener('click',()=>{page++;draw();if(by('next').disabled)(by('prev').disabled?by('query'):by('prev')).focus();});
window.addEventListener('cosmos-catalog-request',()=>{sceneReady=true;draw();});
window.addEventListener('cosmos-scene-unavailable',()=>{sceneReady=false;draw();});
window.addEventListener('cosmos-catalog-focus-return',e=>{panel.querySelector('details').open=true;focusRow(e.detail.id,'focus');});
async function refresh(){const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),10000);
 try{const r=await fetch('/api/catalog',{signal:controller.signal,cache:'no-store'});if(!r.ok)throw Error('catalog unavailable');const data=await r.json();if(!Array.isArray(data.nodes)||!Array.isArray(data.sources))throw Error('invalid catalog');catalog=data;unavailable=false;}
 catch(_){unavailable=true;}finally{clearTimeout(timeout);draw();setTimeout(refresh,catalog?.refreshing?2000:30000);}
}
refresh();
}
