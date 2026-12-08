'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const root=path.join(__dirname,'..'),src=fs.readFileSync(path.join(root,'app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
const ds=['2025-12-29','2025-12-30','2025-12-31','2026-01-02','2026-01-05','2026-01-06','2026-03-31','2026-04-01'];
const bars=ds.map((d,i)=>[d,10+i,12+i,9+i,11+i,1000+i]);const asOf=ds.at(-1);const agg=(p,b=bars,s=ds,d=asOf)=>ctx.r264Aggregate(b,p,d,s);const same=(a,b)=>assert.deepEqual(JSON.parse(JSON.stringify(a)),b);
let n=0;function t(name,fn){fn();n++;console.log('PASS',name);}
t('weekly boundary across calendar year',()=>{const r=agg('week');assert(r.ok);same(r.rows.map(x=>x.key),['2025-12-29','2026-01-05','2026-03-30']);assert.equal(r.rows[0].o,10);assert.equal(r.rows[0].h,15);assert.equal(r.rows[0].l,9);assert.equal(r.rows[0].c,14);assert.equal(r.rows[0].v,4006);});
// March 31 and April 1 belong to same week, different month/quarter.
t('month quarter and year boundary',()=>{same(agg('month').rows.map(x=>x.key),['2025-12','2026-01','2026-03','2026-04']);same(agg('quarter').rows.map(x=>x.key),['2025-Q4','2026-Q1','2026-Q2']);same(agg('year').rows.map(x=>x.key),['2025','2026']);assert.equal(agg('year').rows[1].status,'截至資料日');});
t('first partial, intermediate verified, latest as of',()=>{const r=agg('month');assert.equal(r.rows[0].status,'起始區間未完整');assert.equal(r.rows[1].status,'已核對');assert.equal(r.rows.at(-1).status,'截至資料日');});
t('missing session flagged; entirely missing period counted',()=>{const r=agg('month',bars.filter(x=>x[0]!=='2026-01-05'));assert.equal(r.rows[1].status,'缺漏待核對');same(r.missingSessions,['2026-01-05']);const k=agg('month',bars.filter(x=>x[0]!=='2026-03-31'));same(k.missingSessions,['2026-03-31']);});
t('calendar unavailable and out of coverage not certified',()=>{assert(agg('month',bars,null).rows.every(x=>x.status==='日曆未覆蓋'));assert.equal(agg('month',bars,ds.slice(3)).rows[0].status,'日曆未覆蓋');});
t('invalid duplicate future and stale data rejected',()=>{assert(!agg('week',[...bars,bars.at(-1)]).ok);assert(!agg('week',bars,ds,'2026-03-31').ok);assert(!agg('week',bars.slice(0,-1)).ok);assert(!agg('week',bars.map((b,i)=>i===0?[b[0],1,2,9,1,0]:b)).ok);assert(!agg('unknown').ok);});
t('raw candles unchanged, volume sums preserved, ETF lots conversion',()=>{const before=JSON.stringify(bars);for(const p of ['day','week','month','quarter','year'])assert.equal(agg(p).rows.reduce((s,x)=>s+x.v,0),bars.reduce((s,x)=>s+x[5],0));assert.equal(JSON.stringify(bars),before);assert(ctx.r264PeriodSvg(agg('week').rows,true).includes('4.01 張'));});
console.log(`${n}/${n} passed`);
if(process.env.R264_ARCHIVE==='1'){
 const feed=JSON.parse(fs.readFileSync(path.join(root,'data/etf-daily.json'))),ix=JSON.parse(fs.readFileSync(path.join(root,'data/taiex-daily.json'))),cal=ix.bars.map(b=>b[0]);
 const stock=JSON.parse(fs.readFileSync(path.join(root,'data/stock-lookup/2.json'))).rows.find(r=>r.code==='2454');
 for(const r of [stock,...feed.rows]){const result={code:r.code,date:r.date||r.latestDate};for(const p of ['day','week','month','quarter','year']){const a=ctx.r264Aggregate(r.bars,p,result.date,cal);assert(a.ok,a.reason);assert.equal(a.rows.reduce((s,x)=>s+x.v,0),r.bars.reduce((s,x)=>s+Number(x[5]),0));assert.equal(a.rows.at(-1).c,r.bars.at(-1)[4]);result[p]=a.rows.length;}console.log(JSON.stringify(result));}
}
