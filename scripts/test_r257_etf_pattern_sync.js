'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const root=path.join(__dirname,'..'),src=fs.readFileSync(path.join(root,'app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
const ds=[];for(let d=new Date('2026-06-01T00:00:00Z');ds.length<120;d.setUTCDate(d.getUTCDate()+1)){if(d.getUTCDay()!==0&&d.getUTCDay()!==6)ds.push(d.toISOString().slice(0,10));}
vm.runInContext('r214Sessions={dates:'+JSON.stringify(ds)+'}',ctx);
const interp=anchors=>ds.map((_,i)=>{let j=anchors.findIndex(([k])=>k>=i);if(j<=0)return anchors[Math.max(j,0)][1];const [a,x]=anchors[j-1],[b,y]=anchors[j];return x+(y-x)*(i-a)/(b-a);});
const make=vs=>vs.map((p,i)=>[ds[i],p+(i&&p<vs[i-1]? .03:-.03),p+.06,p-.06,p,1000]);
const w=make(interp([[0,15],[85,13.5],[96,10],[103,11.3],[111,10.05],[119,10.8]]));
const mono=make(ds.map((_,i)=>10+i*.01));
const c=(bars,extra={})=>({code:'00406A',assetType:'ETF',market:'上市',date:bars.at(-1)[0],close:bars.at(-1)[4],bars,...extra});
const panel=x=>ctx.r256PatternPanel(x,ctx.r201TechnicalInput(x),ds);
let n=0;function t(name,fn){fn();n++;console.log('PASS',name)}
t('ETF long research stays disabled on ordinary decision call; enabled only on research panel',()=>{const x=c(w),b=ctx.r201TechnicalInput(x);assert.equal(ctx.r217LongDouble(x,b.bars,ds).candidates.length,0);assert.equal(ctx.r217LongDouble(x,b.bars,ds,true).coverage[120],'checked');const h=panel(x);assert(h.includes('W底'));assert(h.includes('24／60／120日'));assert(h.includes('<svg'));});
t('ETF no pattern draws actual 60 candles',()=>{const h=panel(c(mono));assert(h.includes('尚無明確型態'));assert.equal((h.match(/<rect /g)||[]).length,60);});
t('ETF dividend adjustment uses previous verified trading date and labels adjusted K',()=>{const amt=.138,i=100,prev=w[i-1][4],factor=(prev-amt)/prev;const raw=w.map((b,j)=>j<i?[b[0],...b.slice(1,5).map(v=>v/factor),b[5]]:b.slice());const actual=raw[i-1][4],a=actual*(1-factor);const x=c(raw,{distributionDetail:{history:[{source:'SITCA open data 11109/160547',exDate:ds[i],payDate:ds[i+5],amount:a}]}});const z=ctx.r201TechnicalInput(x);assert.equal(z.reason,'');assert.equal(z.adjusted,1);assert(Math.abs(z.bars[i-1][4]-w[i-1][4])<1e-7);const h=panel(x);assert(h.includes('配息還原日K'));assert(h.includes('<svg'));});
t('unknown action or dividend conflict blocks misleading pattern chart',()=>{for(const x of [c(w,{possiblePriceAdjustment:true}),c(w,{distributionDetail:{conflictDates:[ds[100]]}})]){const h=panel(x);assert(h.includes('<svg'));assert(h.includes('停止型態判斷'));assert(!h.includes('W底'));}});
t('ETF render uses common pattern block but retains dedicated income and raw full K chart',()=>{const f=ctx.renderR177EtfDetail.toString();assert(f.includes('research=r251ResearchMini(c)'));assert(ctx.r258BindEtf.toString().includes('r196BindIncome'));assert(f.includes('r195EtfExtra'));assert(f.includes('etfMode:true'));assert(!f.includes('r252Bind('));});
t('ETF share and lot units and default fee calculation',()=>{assert.equal(ctx.r196Shares('10','lots'),10000);assert.equal(ctx.r196Shares('10','shares'),10);const x=ctx.r228Net(7,10000,7.2,{fee:.1425,tax:.1});assert.equal(x.net,1825);});
console.log(`${n}/${n} passed`);
