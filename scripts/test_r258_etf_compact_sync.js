'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const root=path.join(__dirname,'..'),src=fs.readFileSync(path.join(root,'app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
const ds=[];for(let d=new Date('2026-06-01T00:00:00Z');ds.length<120;d.setUTCDate(d.getUTCDate()+1)){if(d.getUTCDay()!==0&&d.getUTCDay()!==6)ds.push(d.toISOString().slice(0,10));}
vm.runInContext('r214Sessions={dates:'+JSON.stringify(ds)+'}',ctx);
const prices=ds.map((_,i)=>Number((6.4+i*.004+Math.sin(i/5)*.18).toFixed(2)));
const bars=ds.map((d,i)=>[d,prices[i]-.02,prices[i]+.05,prices[i]-.06,prices[i],20000+i*20]);
const c={code:'00406A',assetType:'ETF',market:'上市',date:ds.at(-1),close:prices.at(-1),bars};
let n=0;function t(name,fn){fn();n++;console.log('PASS',name)}
t('ETF uses shared compact UI with distinct quantity unit and preserved stock card',()=>{const h=ctx.r252Card(c);assert(h.includes('r254-topline'));assert(h.includes('r258-unit'));assert(h.includes('r253-price-select'));assert(!ctx.r252Card({...c,assetType:'STOCK'}).includes('r258-unit'));assert(ctx.renderR177EtfDetail.toString().includes('r252Card(c)'));assert(!ctx.renderR177EtfDetail.toString().includes('r182EtfMaStrip'));});
t('valid research rows, unique ETF ticks and recalculated metrics',()=>{const x=ctx.r258EtfScenarioModel(c,true);assert(x.ok,x.reason);assert.equal(x.keys.length,new Set(x.keys.map(k=>k.p)).size);assert(x.keys.length>=3);for(const k of x.keys){assert.equal(ctx.r213SnapFor(c,k.p,'down'),k.p);assert(k.p>=x.lim.down&&k.p<=x.lim.up);assert(!/漲幅上限|跌幅下限/.test(k.name));const a=ctx.r251Scenario(c,x.t.bars,x.lim,k.p,1,'direct',x.levels);assert(a&&Number.isFinite(a.m.rsi));}});
t('past and pending ex-dividend never generate hypothetical technical rows',()=>{for(const x of [ctx.r258EtfScenarioModel(c,false),ctx.r258EtfScenarioModel({...c,distributionDetail:{nextExPending:ds.at(-1)}},true),ctx.r258EtfScenarioModel({...c,possiblePriceAdjustment:true},true)]){assert(!x.ok);assert.equal(x.rows.length,0);}});
t('blocked ETF still shows raw candle chart, never a pattern claim',()=>{const x={...c,distributionDetail:{nextExPending:ds.at(-1)}};const h=ctx.r256PatternPanel(x,ctx.r201TechnicalInput(x),ds);assert(h.includes('<svg'));assert(h.includes('停止型態判斷'));assert(!h.includes('W底'));});
t('ETF observation never produces stock order quantity; pattern risk and defense remain observation',()=>{assert.equal(ctx.r258EtfOutcome({label:'突破待確認'},{net:10},[{risk:true}]),'獲利保護觀察');assert.equal(ctx.r258EtfOutcome({label:'防守失守觀察'},{net:-10}),'防守觀察');assert(!ctx.r258BindEtf.toString().includes('r99Action'));assert(ctx.r254ActionBand('防守觀察').includes('r254-band-3 active'));});
t('lot conversion, default ETF tax and separate selected net profit',()=>{const qty=ctx.r196Shares('375','lots');assert.equal(qty,375000);const a=ctx.r228Net(7.23,qty,6.99,{fee:.1425,tax:.1});assert.equal(a.net,-96356);assert(ctx.r228Net(7.23,qty,7.5,{fee:.1425,tax:.1}).net>0);});
console.log(`${n}/${n} passed`);
