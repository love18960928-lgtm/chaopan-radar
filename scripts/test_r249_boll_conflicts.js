'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const src=fs.readFileSync(path.join(__dirname,'../app-detail-swipe-v222.js'),'utf8');
const c={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};c.window=c;c.addEventListener=()=>{};vm.createContext(c);vm.runInContext(src,c);
const dates=Array.from({length:35},(_,i)=>new Date(Date.UTC(2026,9,i+1)).toISOString().slice(0,10));c.dates=dates;vm.runInContext('r214Sessions={dates}',c);
const closes=[...Array.from({length:33},(_,i)=>100+i*.12),111,105];
function fixture(values=closes){return {code:'TEST',market:'上市',date:dates.at(-1),close:values.at(-1),lots:1000,bars:values.map((v,i)=>[dates[i],v,v+.1,v-.1,v,1000])}}
const row=fixture(),data={ok:true,fresh:true,close:row.close},vol={ok:true,gapFailure:false,ratio:1,priorMean:1000};
const plan={valid:true,shares:0,title:'偏多續抱'},net={net:100},primary={title:'偏多續抱觀察'};
const context=()=>c.r249BollContext(row,data,vol);
let count=0;function t(name,fn){fn();console.log('PASS',name);count++}
t('20-day population standard deviation equals current indicator snapshot',()=>{const x=context(),i=c.indicatorSnapshot(row);assert(x.ok);assert(Math.abs(x.pos-(row.close-i.bollMid)/(i.bollUpper-i.bollMid)*10)<1e-9);assert.equal(x.month,'up')});
t('upper band retreat shows research profit observation only if net positive',()=>{const x=context();assert(x.cooling);const a=c.r249BollReadout(x,data,plan,vol,null,net,primary);assert(a.profitWatch);assert.equal(a.headline,primary.title);assert(!c.r249BollReadout(x,data,plan,vol,null,{net:-1},primary).profitWatch);assert(!c.r249BollReadout(x,data,plan,vol,null,null,primary).profitWatch)});
t('existing reduction quantity and headline remain unchanged',()=>{const p={...plan,shares:50},headline=c.r234AdaptiveMode(data,p,vol,net,null,null),a=c.r249BollReadout({...context(),reattack:true},data,p,vol,null,net,headline);assert(a.priority);assert.equal(a.headline,headline.title);assert.equal(p.shares,50);assert(!a.profitWatch)});
t('one share partial blocked plan cannot show new bullish observation',()=>{const p={...plan,partialBlocked:true};assert(c.r249BollReadout(context(),data,p,vol,null,net,primary).priority)});
t('gap failure or existing watch risk unknown overrides any reattack',()=>{const x={...context(),reattack:true};for(const status of ['risk','watch','unknown'])assert(c.r249BollReadout(x,data,plan,vol,{status},net,primary).priority);assert(c.r249BollReadout(x,data,plan,{...vol,gapFailure:true},null,net,primary).priority)});
t('stale missing volume or invalid plan never overrides existing headline',()=>{for(const d of [{...data,fresh:false},{...data,ok:false}])assert(!c.r249BollContext(row,d,vol).ok);assert(!c.r249BollContext(row,data,{ok:false}).ok);assert(c.r249BollReadout(context(),data,{valid:false},vol,null,net,primary).priority)});
t('ETF or possible price adjustment excluded',()=>{assert(!c.r249BollContext({...row,assetType:'ETF'},data,vol).ok);assert(!c.r249BollContext({...row,possiblePriceAdjustment:true},data,vol).ok)});
t('missing sessions and invalid candles block calculation',()=>{assert(!c.r249BollContext({...row,bars:row.bars.filter((_,i)=>i!==10)},data,vol).ok);const bars=row.bars.map(b=>[...b]);bars[8][2]=1;assert(!c.r249BollContext({...row,bars},data,vol).ok)});
t('flat band undefined rather than fabricated zero position',()=>{const r=fixture(Array(35).fill(100));assert(!c.r249BollContext(r,{...data,close:100},vol).ok)});
t('out of band position is not clamped',()=>{const r=fixture([...closes.slice(0,-2),104,111]);const x=c.r249BollContext(r,{...data,close:111},vol);assert(x.ok&&x.pos>10)});
t('price and date mismatch are rejected',()=>{assert(!c.r249BollContext({...row,date:dates.at(-2)},data,vol).ok);assert(!c.r249BollContext(row,{...data,close:90},vol).ok)});
t('non-bullish original headline stays unchanged',()=>{const p={title:'防守觀察'};assert(c.r249BollReadout(context(),data,plan,vol,null,net,p).priority);assert.equal(c.r249BollReadout(context(),data,plan,vol,null,net,p).headline,p.title)});
t('research appears once in stock main card and wiring shares same original evidence',()=>{assert.equal((src.match(/class="r249-boll"/g)||[]).length,1);assert(c.r82BindCost.toString().includes('r246HoldingRisk(c,data),c)'));assert(c.r234HoldingRender.toString().includes('r249BollReadout(x,data,plan,vol,extra,net,d)'));assert(c.r249BollMarkup(context(),c.r249BollReadout(context(),data,plan,vol,null,net,primary)).includes('不改原策略'))});
console.log(`${count}/${count} passed`);
