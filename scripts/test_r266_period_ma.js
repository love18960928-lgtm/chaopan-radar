'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const root=path.join(__dirname,'..'),src=fs.readFileSync(path.join(root,'app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
const data={ok:true,fresh:true,close:100},lim={up:110,down:90};
const c={code:'2454',date:'2026-11-26',close:100};
const merge=(z,keys=[{p:100,name:'今日收盤'}],asset=c)=>ctx.r265MergeKeys(asset,data,lim,keys,z);
const z=(name,ma)=>({name,last:{h:130,l:70},ma});
let count=0;function t(n,f){f();count++;console.log('PASS',n)}
t('nearest upper and lower MA; no additional distant rows',()=>{const r=merge([z('週K',{5:103,10:97.5,20:108}),z('月K',{5:105,10:96})]);assert.equal(r.length,3);assert(r.some(x=>x.p===103&&x.name.includes('週K MA5站回')));assert(r.some(x=>x.p===97.4&&x.name.includes('週K MA10跌破')));});
t('strict down threshold exact tick and current equality',()=>{for(const [v,p] of [[100,99.9],[99,98.9],[95.04,95]]){const a=z('週K',{5:v}),r=merge([a]);assert(r.some(x=>x.p===p));assert(ctx.r265Events([a],100,p).some(x=>x.phase==='跌破參考'));}});
t('up threshold snapped to valid tick, triggers event',()=>{const a=z('週K',{5:101.01});const r=merge([a]);assert(r.some(x=>x.p===101.5));assert(ctx.r265Events([a],100,101.5).some(x=>x.phase==='站回參考'));});
t('ETF tick and stock tick are distinct',()=>{const a=z('週K',{5:100.06,10:99.95}),r=merge([a],[],{...c,assetType:'ETF'});assert(r.some(x=>x.p===100.1));assert(r.some(x=>x.p===99.9));});
t('same tick combines with existing names and other periods',()=>{const r=merge([z('週K',{5:103}),z('月K',{10:103})],[{name:'原關卡',p:103}]);assert.equal(r.length,1);assert(r[0].name.includes('原關卡')&&r[0].name.includes('週K MA5')&&r[0].name.includes('月K MA10'));});
t('no out of range or unavailable data',()=>{assert.equal(merge([z('週K',{5:120,10:80}),{name:'年K',reason:'不足'}]).length,1);assert.equal(ctx.r265MergeKeys(c,{...data,fresh:false},lim,[],[z('週K',{5:103})]).length,0);});
console.log(`${count}/${count} passed`);
