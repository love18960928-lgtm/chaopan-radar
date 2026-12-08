'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const root=path.join(__dirname,'..'),src=fs.readFileSync(path.join(root,'app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
const ds=[];for(let d=new Date('2026-01-02T00:00:00Z');ds.length<121;d.setUTCDate(d.getUTCDate()+1)){if(d.getUTCDay()>0&&d.getUTCDay()<6)ds.push(d.toISOString().slice(0,10));}
const setup=dates=>vm.runInContext('r214Sessions={dates:'+JSON.stringify(dates)+'}',ctx);
setup(ds);
const bars=ds.map((d,i)=>[d,10,10.1,9.9,10,1000001+i]);bars.at(-1)[5]=831030938;
const c={code:'TEST',assetType:'ETF',market:'上市',date:ds.at(-1),close:10,bars};
const expected=b=>({early:Math.ceil(b.at(-1)[5]/10000),target:Math.ceil(b.slice(-20).reduce((s,x)=>s+x[5],0)*13/200000),last:b.at(-1)[5]/1000});
function check(c){const v=ctx.r259EtfVolume(c,true),e=expected(c.bars);for(const k of Object.keys(e))assert.equal(v[k],e[k],c.code+' '+k);assert.equal(v.ratio,c.bars.at(-1)[5]/(c.bars.slice(-21,-1).reduce((s,b)=>s+b[5],0)/20));return v;}
let n=0;function t(name,fn){fn();n++;console.log('PASS',name);}
t('shares to whole lots, round thresholds upward, preserve ratios',()=>{const v=check(c);assert.equal(v.early,83104);assert.equal(v.last,831030.938);assert.deepEqual(bars.at(-1),[ds.at(-1),10,10.1,9.9,10,831030938]);});
t('exact threshold boundary and sub-lot quantity',()=>{const a={...c,bars:bars.map(b=>b.slice())};a.bars.at(-1)[5]=10000;assert.equal(check(a).early,1);a.bars.at(-1)[5]=10001;assert.equal(check(a).early,2);a.bars.at(-1)[5]=1;assert.equal(check(a).early,1);});
t('valid scenario model shares the same volume conversion',()=>{const m=ctx.r258EtfScenarioModel(c,true);assert(m.ok,m.reason);assert.equal(m.early,check(c).early);assert.equal(m.target,check(c).target);});
t('cash conflict preserves independent correctly converted volume',()=>{const x={...c,distributionDetail:{nextExPending:c.date}};assert(!ctx.r258EtfScenarioModel(x,true).ok);check(x);});
t('stale, wrong quote, missing calendar do not invent thresholds',()=>{assert.equal(ctx.r259EtfVolume(c,false).early,undefined);assert.equal(ctx.r259EtfVolume({...c,close:99},true).early,undefined);setup(ds.filter(d=>d!==ds.at(-2)));const v=ctx.r259EtfVolume(c,true);assert.equal(v.early,83104);assert.equal(v.target,undefined);assert.equal(v.ratio,undefined);setup(ds);});
t('historical volume displayed in lots for ETF only',()=>{const a={...c,bars:bars.map(b=>b.slice())};a.bars.at(-2)[5]=831030938;const html=ctx.r251ResearchMini(a);assert(html.includes('831,030.938'),html.slice(-1000));const b={...a,assetType:'STOCK'};assert(ctx.r251ResearchMini(b).includes('831,030,938'));});
t('scenario output uses exact lot formatting and preserves raw shares',()=>{assert.equal(ctx.r263EtfVolumeLots(1169650628),'1,169,650.628');assert.equal(ctx.r263EtfVolumeLots(NaN),'—');assert.equal(ctx.r263EtfVolumeLots(0),'0');assert(ctx.r258BindEtf.toString().includes('r263EtfVolumeLots(row.x.v)'));});
console.log(`${n}/${n} passed`);
// Optional offline archive audit. Does not certify latest/live or assume an arbitrary current feed.
if(process.env.R263_ARCHIVE==='1'){
 const feed=JSON.parse(fs.readFileSync(path.join(root,'data/etf-daily.json'))),ix=JSON.parse(fs.readFileSync(path.join(root,'data/taiex-daily.json')));setup(ix.bars.map(b=>b[0]));
 for(const r of feed.rows){const a={...ctx.r259MergeCash(r),date:r.latestDate};const v=check(a),m=ctx.r258EtfScenarioModel(a,true);if(m.ok){assert.equal(m.early,v.early);assert.equal(m.target,v.target)}console.log(JSON.stringify({code:r.code,date:r.latestDate,bars:r.bars.length,shares:r.bars.at(-1)[5],earlyLots:v.early,targetLots:v.target,scenario:m.ok,reason:m.reason||''}));}
}
