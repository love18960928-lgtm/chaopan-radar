'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const root=path.join(__dirname,'..'),src=fs.readFileSync(path.join(root,'app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
const ds=[];for(let d=new Date('2026-06-11T00:00:00Z');d.toISOString().slice(0,10)<='2026-12-04';d.setUTCDate(d.getUTCDate()+1)){if(d.getUTCDay()!==0&&d.getUTCDay()!==6)ds.push(d.toISOString().slice(0,10));}
vm.runInContext('r214Sessions={dates:'+JSON.stringify(ds)+'}',ctx);
const prices=ds.map((_,i)=>Number((6.4+i*.004+Math.sin(i/5)*.18).toFixed(2)));
const bars=ds.map((d,i)=>[d,prices[i]-.02,prices[i]+.05,prices[i]-.06,prices[i],20000+i*20]);
const c={code:'00406A',assetType:'ETF',market:'上市',date:ds.at(-1),close:prices.at(-1),bars};
let n=0;function t(name,fn){fn();n++;console.log('PASS',name)}

const official=ctx.r259MergeCash({...c,distributionDetail:{nextExPending:'2026-12-02'}});
t('official fallback repairs pending December 2 and all five dates',()=>{const ev=ctx.r201CashEvents(official);assert.equal(ev.length,5);assert.equal(ev.at(-1).amount,.138);assert.equal(ev[0].amount,.128);assert.equal(ev.at(-1).payDate,'2026-12-29');assert.equal(ctx.r201TechnicalInput(official).adjusted,5);const m=ctx.r258EtfScenarioModel(official,true);assert(m.ok,m.reason);assert(m.keys.length>2);assert(Number.isFinite(m.base.k));assert(Number.isFinite(m.base.rsi));});
t('no mutation, other ETFs unchanged, future pending stays pending',()=>{const old={...c,distributionDetail:{nextExPending:'2026-12-07'}};const a=ctx.r259MergeCash(old);assert.equal(old.distributionDetail.history,undefined);assert.equal(a.distributionDetail.nextExPending,'2026-12-07');assert(ctx.r201TechnicalInput(a).pending);const other={...c,code:'0050'};assert.equal(ctx.r259MergeCash(other),other);});
t('conflicting cash retained and price indicators remain blocked',()=>{const x=ctx.r259MergeCash({...c,distributionDetail:{history:[{exDate:'2026-12-02',payDate:'2026-12-29',amount:.2,source:'SITCA open data 11109/160547'}]}});assert(x.distributionDetail.conflictDates.includes('2026-12-02'));assert(!ctx.r258EtfScenarioModel(x,true).ok);assert(ctx.r259EtfVolume(x,true).ratio>0);assert(ctx.r259EtfVolume(x,true).target>0);});
t('unknown pending, bad quote, and stale data fail closed',()=>{const x=ctx.r259MergeCash({...c,distributionDetail:{nextExPending:'2026-12-04'}});assert(!ctx.r258EtfScenarioModel(x,true).ok);assert(ctx.r259EtfVolume(x,true).early>0);assert.equal(ctx.r259EtfVolume(x,false).early,undefined);assert.equal(ctx.r259EtfVolume({...x,close:1},true).early,undefined);});
t('source is limited to exact verified record and fund',()=>{const ev={...official.distributionDetail.latest};assert(ctx.r259OfficialCash(c,ev));assert(!ctx.r259OfficialCash({...c,code:'0050'},ev));assert(!ctx.r259OfficialCash(c,{...ev,amount:.139}));});
t('volume unaffected by cash adjustment',()=>{const a=ctx.r259EtfVolume(c,true),b=ctx.r259EtfVolume(official,true);assert.equal(a.ratio,b.ratio);assert.equal(a.target,b.target);assert.equal(a.early,b.early);});
console.log(`${n}/${n} passed`);
