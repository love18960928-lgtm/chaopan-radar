'use strict';
const fs=require('fs'),vm=require('vm'),a=require('node:assert/strict'),path=require('path');
const src=fs.readFileSync(path.resolve(__dirname,'../app-detail-swipe-v222.js'),'utf8');
const stub={readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}};
const c={console,document:stub,navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};c.window=c;c.addEventListener=()=>{};vm.createContext(c);vm.runInContext(src,c);
const dates=Array.from({length:85},(_,i)=>new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10));const bars=dates.map((d,i)=>[d,100+i,101+i,99+i,100+i,1000]);const copy=()=>bars.map(x=>[...x]);let n=0;const t=(name,f)=>{f();n++;console.log('PASS',name)};
t('normal Fibonacci window',()=>a.equal(c.r225FibAnchors(bars,dates).ready,true));
t('price discontinuity blocks Fibonacci',()=>{const b=copy();b[40][1]=b[40][2]=250;a.equal(c.r225FibAnchors(b,dates).ready,false)});
t('zero volume equity or ETF blocks Fibonacci',()=>{const b=copy();b[40][5]=0;a.equal(c.r225FibAnchors(b,dates,false).ready,false);a.equal(c.r225FibAnchors(b,dates,true).ready,true)});
t('price adjustment flag and missing calendar block Fibonacci',()=>{a.equal(c.r225FibAnchors(bars,dates,false,true).ready,false);a.equal(c.r225FibAnchors(bars,null).ready,false)});
t('ETF chart uses equity volume guard and not stock defense overlays',()=>{a.match(src,/indexMode:true,etfMode:true,priceAdjustment:/);a.match(src,/historicalDefense=indexMode\?\[\]/);a.match(src,/r214Sessions\?\.dates,indexMode&&!opts\?\.etfMode\)\.map/)});
t('missing calendar is unknown, not no defense signals',()=>a.match(c.defenseHistoryText({bars}),/不能判定有無訊號/));
c.sessions=dates;vm.runInContext('r214Sessions={dates:sessions}',c);
t('defense coverage full and incomplete',()=>{a.match(c.defenseHistoryText({bars}),/60\/60 根可核對/);const b=copy();b.at(-1)[5]=0;a.match(c.defenseHistoryText({bars:b}),/59\/60 根可核對，1 根待核對/)});
// Isolate the rounding rule from the market-data/technical signal engines. The full historical
// sample integration audit is separate; this fixture controls upstream decision inputs only.
vm.runInContext(`r101Quality=()=>({ok:true});r82Plan=()=>({ok:true,close:100,resistance:110,defense:95,rebound:105,date:'2026-03-26'});r92Decision=()=>({status:'減碼警戒',trend:'偏多',volume:'1'});r103ConditionalLevels=()=>({defense:95,rebound:105});`,c);
const flat=dates.map(d=>[d,100,101,99,100,1000]);const stock={bars:flat,date:dates.at(-1),close:100};
t('partial risk cannot round one share into full exit',()=>{const r=c.r99Action(stock,100,1,'short');a.equal(r.valid,true);a.equal(r.partialBlocked,true);a.equal(r.shares,0);a.match(r.note,/不自動改成全數出場/)});
t('two and one hundred shares preserve partial sizing',()=>{a.equal(c.r99Action(stock,100,2,'short').shares,1);a.equal(c.r99Action(stock,100,100,'short').shares,25)});
t('single share risk card suppresses conditional prices',()=>{const r=c.r99Action(stock,100,1,'short'),html=c.r164ActionPreview(r,stock,{ok:true,fresh:true});a.match(html,/僅1股/);a.match(html,/無法分批/);a.equal((html.match(/價位待更新/g)||[]).length,2)});
console.log(`${n}/${n} recovered regression checks passed`);
