'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {publicNode,projectCatalog,PAGE_SIZE}=require('../catalog-ui.js');
const a='a'.repeat(40),b='b'.repeat(40);
const n=(i=0,kind='space',extra={})=>({id:kind+':SZLHOLDINGS/asset-'+i,repo_id:'SZLHOLDINGS/asset-'+i,slug:'asset-'+i,owner:'SZLHOLDINGS',kind,revision:a,runtime_revision:b,runtime_stage:'RUNNING',observation_state:'FRESH',...extra});
test('reported revision relation distinguishes runtime from repository',()=>{
 assert.equal(publicNode(n()).revision_relation,'MISMATCH');
 assert.equal(publicNode(n(0,'space',{runtime_revision:a})).revision_relation,'MATCH');
 assert.equal(publicNode(n(0,'space',{runtime_revision:'bad'})).revision_relation,'UNOBSERVED');
 assert.equal(publicNode(n(0,'model')).revision_relation,'NOT_APPLICABLE');
 assert.equal(publicNode(n(0,'model')).runtime_stage,'NOT_APPLICABLE');
});
test('canonical pinned links ignore untrusted URL and malformed identity',()=>{
 const x=publicNode(n(0,'dataset',{url:'javascript:alert(1)',revision_url:'https://bad.invalid'}));
 assert.equal(x.url,'https://huggingface.co/datasets/SZLHOLDINGS/asset-0');
 assert.equal(x.revision_url,x.url+'/tree/'+a);
 assert.equal(publicNode(n(0,'space',{revision:'../bad'})).revision_url,null);
 assert.equal(publicNode(n(0,'space',{owner:'evil'})),null);
 assert.equal(publicNode(n(0,'space',{repo_id:null})),null);
 assert.equal(publicNode(n(0,'space',{slug:'..',repo_id:'SZLHOLDINGS/..',id:'space:SZLHOLDINGS/..'})),null);
});
test('bounded pages retain every distinct matching node',()=>{
 const data={nodes:Array.from({length:137},(_,i)=>n(i))};
 const pages=[0,1,2].map(p=>projectCatalog(data,{},p));
 assert.equal(pages[0].pages,3);
 assert.deepEqual(pages.map(x=>x.nodes.length),[48,48,41]);
 assert.equal(new Set(pages.flatMap(x=>x.nodes.map(n=>n.id))).size,137);
 assert.ok(pages.every(x=>x.nodes.length<=PAGE_SIZE));
 assert.equal(projectCatalog(data,{query:'asset-136'},9).page,0);
});
test('stale evidence remains navigable without false freshness',()=>{
 const data={nodes:[n(),n(1,'model'),n(2,'space',{runtime_revision:a}),n()]};
 const p=projectCatalog(data,{relation:'MISMATCH',freshness:'NONFRESH'},0,true);
 assert.equal(p.total,3);assert.equal(p.matched,1);assert.equal(p.nodes[0].observation_state,'STALE');
 assert.equal(projectCatalog(data,{freshness:'FRESH'},0,true).matched,0);
 assert.equal(projectCatalog(data,{kind:'model'}).matched,1);
});
test('scene geometry and inspector contracts are wired',()=>{
 const src=fs.readFileSync(path.join(__dirname,'../app.js'),'utf8');
 assert.match(src,/if\(key===orgGeometryKey\)/);
 assert.match(src,/\.slice\(0,48\)/);
 assert.match(src,/cosmos-catalog-focus/);
 assert.match(src,/cosmos-catalog-focus-return/);
 assert.match(src,/if\(REDUCED\)\{flying=null;camera.position.copy/);
 assert.match(src,/motionPreference.addEventListener\('change'/);
});
