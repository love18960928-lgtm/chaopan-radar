'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const root=path.join(__dirname,'..'),src=fs.readFileSync(path.join(root,'app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
const ds=[];for(let d=new Date('2026-06-01T00:00:00Z');ds.length<120;d.setUTCDate(d.getUTCDate()+1)){if(d.getUTCDay()!==0&&d.getUTCDay()!==6)ds.push(d.toISOString().slice(0,10));}
const make=vals=>vals.map((p,i)=>[ds[i],p+(i&&p<vals[i-1]? .3:-.3),p+.6,p-.6,p,1000]);
const mono=make(ds.map((_,i)=>100+i*.1));
function interpolate(anchors){return ds.map((_,i)=>{let j=anchors.findIndex(([k])=>k>=i);if(j<=0)return anchors[Math.max(j,0)][1];const [a,x]=anchors[j-1],[b,y]=anchors[j];return x+(y-x)*(i-a)/(b-a);});}
const w=make(interpolate([[0,150],[85,135],[96,100],[103,113],[111,100.5],[119,108]]));
const box=make(interpolate([[0,99],[75,99],[82,110],[88,100],[94,110],[100,100],[106,110],[112,100],[119,105]]));
const c=b=>({code:'TEST',assetType:'STOCK',market:'上市',date:b.at(-1)[0],close:b.at(-1)[4],bars:b});
const panel=(b,ss=ds)=>ctx.r256PatternPanel(c(b),{bars:b,reason:''},ss);
let n=0;function t(name,fn){fn();n++;console.log('PASS',name)}
t('no qualifying pattern still draws actual recent 60 candles, not M/W or invented guides',()=>{const h=panel(mono);assert(h.includes('尚無明確型態'));assert(h.includes('近期實際日K'));assert.equal((h.match(/<rect /g)||[]).length,60);assert(!h.includes('stroke-dasharray'));assert(!h.includes('M頭'));assert(!h.includes('W底'));});
t('actual W geometry renders original chart and guides from input candle dates',()=>{const h=panel(w);assert(h.includes('W底'));assert(h.includes('實際日K與形態上下緣'));assert(h.includes('stroke-dasharray'));assert((h.match(/<rect /g)||[]).length>10);assert(!/NaN|Infinity/.test(h));});
t('actual box pattern is not restricted to M/W',()=>{const h=panel(box);assert(h.includes('箱型整理'),h.slice(0,700));assert(h.includes('實際日K與形態上下緣'));});
t('exclude invalid/no-volume, prefer recent, no fixed type list',()=>{const x={type:'下降楔形',phase:'形態候選',startDate:ds[90],endDate:ds[119],upper:110,lower:100,nextUpper:109,nextLower:100};const rows=ctx.r256PatternCandidates({candidates:[{...x,type:'M頭',phase:'型態失效'},{...x,type:'W底',phase:'無成交待確認'},{...x,type:'頭肩頂',startDate:ds[80]}]},{status:'ok',chartCandidates:[x,{...x,startDate:ds[85]}]});assert.equal(rows.map(r=>r.type).join(','),'下降楔形,頭肩頂');});
t('missing sessions are pending, still shows raw valid bars, no pattern claims',()=>{const h=panel(w,[]);assert(h.includes('型態待核對'));assert(h.includes('近期實際日K'));assert(!h.includes('W底'));});
t('zero current volume does not produce a current geometry signal',()=>{const bars=w.map(b=>b.slice());bars[bars.length-1]=[ds.at(-1),bars.at(-2)[4],bars.at(-2)[4],bars.at(-2)[4],bars.at(-2)[4],0];const h=panel(bars);assert(h.includes('無成交待確認'));assert(h.includes('近期實際日K'));assert(!h.includes('實際日K與形態上下緣'));});
t('wrong date/price and missing data blocked',()=>{assert(!ctx.r256PatternPanel({...c(w),close:999},{bars:w},ds).includes('<svg'));assert(!ctx.r256PatternPanel(c(w),{reason:'日K不足'},ds).includes('<svg'));});
t('compact route invokes original chart and preserves bottom main K chart',()=>{assert(src.includes('${r256PatternPanel(c,t,r214Sessions?.dates).replace('));assert(src.includes('svg:r203PatternChart(bars,x)'));assert(src.includes('details.append(chart);r264BindPeriods(details,c);page.append(details)'));assert(fs.readFileSync(path.join(root,'index.html'),'utf8').includes('r256-pattern-charts'));});
if(process.env.R256_FIXTURE){vm.runInContext('r214Sessions={dates:'+JSON.stringify(ds)+'}',ctx);fs.writeFileSync(process.env.R256_FIXTURE,ctx.r251ResearchMini(c(box))+'<hr>'+ctx.r251ResearchMini(c(mono)));}
console.log(`${n}/${n} passed`);
