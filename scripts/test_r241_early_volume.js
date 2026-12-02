'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const src=fs.readFileSync(path.resolve(__dirname,'../app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
let count=0;function test(n,f){f();count++;console.log('PASS',n)}
const v={ok:true,fresh:true,v:12343,nextTarget:19146,date:'2026-12-02'};
test('12343 -> 1235',()=>assert.equal(ctx.r241EarlyVolume(v),1235));
test('exact integer and small fraction',()=>{assert.equal(ctx.r241EarlyVolume({...v,v:2000}),200);assert.equal(ctx.r241EarlyVolume({...v,v:0.1}),1)});
test('reject stale or missing volume',()=>{for(const x of [null,{...v,fresh:false},{...v,ok:false},{...v,v:0},{...v,v:-5},{...v,v:NaN},{...v,v:Infinity}])assert.equal(ctx.r241EarlyVolume(x),null)});
test('existing card includes both amounts and explicit research caveat',()=>{ctx.r234VolumeEvidence=()=>v;ctx.r234VolumeMarkup=()=>'';const h=ctx.r235VolumeCompact({},{});for(const text of ['1,235 張','19,146 張','12,343 張','2026-12-02','非開盤必達','適用時間待回測'])assert(h.includes(text),text)});
test('invalid evidence suppresses both thresholds',()=>{ctx.r234VolumeEvidence=()=>({...v,fresh:false});const h=ctx.r235VolumeCompact({},{});assert(!h.includes('1,235'));assert(!h.includes('19,146'));assert(h.includes('待核對'))});
console.log(`${count}/${count} passed`);
