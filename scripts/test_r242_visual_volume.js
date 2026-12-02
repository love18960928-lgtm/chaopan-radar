'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const src=fs.readFileSync(path.resolve(__dirname,'../app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
let count=0;function test(n,f){f();count++;console.log('PASS',n)}
const v={ok:true,fresh:true,v:12343,nextTarget:19146,date:'2026-12-02'};
test('screen source 12332 => 1234; broker 12343 => 1235',()=>{assert.equal(ctx.r241EarlyVolume({...v,v:12332}),1234);assert.equal(ctx.r241EarlyVolume(v),1235)});
test('one panel two independent cells, unchanged graphics',()=>{ctx.r234VolumeEvidence=()=>v;ctx.r234VolumeMarkup=()=>'';const h=ctx.r235VolumeCompact({},{});assert.equal((h.match(/class="r242-volume-panel"/g)||[]).length,1);assert.equal((h.match(/class="r242-volume-cell"/g)||[]).length,2);assert.equal((h.match(/<svg /g)||[]).length,2);const main=h.split('<details>')[0];for(const text of ['1,235 張','19,146 張','昨量10%','非即時','早盤非必達量','量增價漲','量增價跌'])assert(main.includes(text),text);for(const text of ['12,343 張','2026-12-02','適用時間待回測']){assert(!main.includes(text),text);assert(h.includes(text),text)}});
test('stale data never appears as a target',()=>{ctx.r234VolumeEvidence=()=>({...v,fresh:false});const h=ctx.r235VolumeCompact({},{});assert(!h.includes('1,235'));assert(!h.includes('19,146'));assert(h.includes('待核對'))});
test('invalid full-day target not displayed',()=>{for(const val of [NaN,Infinity,-1,0,undefined]){ctx.r234VolumeEvidence=()=>({...v,nextTarget:val});const h=ctx.r235VolumeCompact({},{});assert(h.includes('待核對'));assert(h.includes('1,235 張'));assert(!h.includes('Infinity'));assert(!h.includes('NaN'))}});
test('no live progress or automatic trade',()=>{ctx.r234VolumeEvidence=()=>v;const h=ctx.r235VolumeCompact({},{});assert(!h.includes('<progress'));assert(!h.includes('已達標'));assert(h.includes('量達標不等於有效突破'))});
console.log(`${count}/${count} passed`);
