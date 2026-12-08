'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const src=fs.readFileSync(path.join(__dirname,'../app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
let count=0;function t(n,f){f();console.log('PASS',n);count++}
const c={date:'2026-12-04',market:'上市',close:3850},lim=ctx.r164LimitBand(c),data={ok:true,fresh:true,close:3850,hard:3835,mas:[{n:5,touch:3982.5},{n:10,touch:3889.4444},{n:20,touch:3848.6842}]};
const lv={rebound:4050,defense:3595,exit:3350},base={k:55,d:60,hist:-1},m={k:81,d:80,hist:1,rsi:72,bias:9,pos:11,top:[],bottom:[],ma:[1,2,3],mdi:30,pdi:10,adx:30,obvDelta:-1,ret:.09,ratio:1.5,hot:true,cooling:false,stall:false,shadow:false};
t('unique legal price, grouped labels and outside band removed',()=>{const rows=ctx.r252Keys(c,data,lim,lv,4125,{kd:{direction:'黃金',trigger:4122},macd:{direction:'死亡',trigger:3290}},[]);assert.equal(new Set(rows.map(r=>r.p)).size,rows.length);assert(rows.find(r=>r.p===4125).name.includes('KD'));assert(!rows.some(r=>r.p===3290));assert(rows.every(r=>r.p>=lim.down&&r.p<=lim.up&&ctx.r213SnapFor(c,r.p,'down')===r.p));});
t('stale rows blocked',()=>assert.equal(ctx.r252Keys(c,{...data,fresh:false},lim,lv,4125,null,[]).length,0));
t('cross and overheated indicator tags derived from scenario',()=>{const tags=ctx.r252Signals(m,base);for(const a of ['KD金叉','MACD金叉','KD高檔','RSI過熱','乖離過大','布林上軌'])assert(tags.includes(a));assert(!tags.includes('MACD死叉'));});
t('unchanged bearish crossover not mislabeled new cross',()=>assert(!ctx.r252Signals({...m,k:50,d:60,hist:-1},base).some(s=>s.includes('死叉'))));
t('pattern tags and risk override',()=>{const e=[{type:'W底',phase:'型態失效',risk:true}];assert(ctx.r252Signals(m,base,e).includes('W底 型態失效'));assert.equal(ctx.r252Outcome({m,label:'突破待確認'},e,{net:-100},{valid:true,shares:0},null),'反彈減碼觀察');});
t('existing plan overrides bullish scenario',()=>assert.equal(ctx.r252Outcome({m,label:'突破待確認'},[],{net:100},{valid:true,shares:50},null),'獲利保護觀察'));
t('defense takes precedence',()=>assert.equal(ctx.r252Outcome({m,label:'防守失守觀察'},[],{net:100},null,null),'防守失守觀察'));
t('loss not a profit label',()=>assert.equal(ctx.r252Outcome({m:{...m,ret:-.01,stall:true},label:'轉弱／保護觀察'},[],{net:-100},null,null),'減碼觀察'));
t('unknown price and missing cost not profit',()=>{assert.equal(ctx.r252Outcome(null,[],null,null,null),'待核對');assert.equal(ctx.r252Outcome({m:{...m,stall:true},label:'轉弱／保護觀察'},[],null,null,null),'風險觀察');});
t('actual net scenario includes sale fees',()=>{const x=ctx.r228Net(4691.91,200,4235,{fee:.1425,tax:.3});assert.equal(x.net,-95130);assert(x.net<0);});
t('compact route uses new card and only one bottom original chart',()=>{assert(src.includes('card.innerHTML=r252Card(c);r252Bind(card,c)'));assert(src.includes('extra.innerHTML=r251ResearchMini(c)'));assert(src.includes("summary.textContent='個股K線圖'"));assert(src.includes('details.append(chart);r264BindPeriods(details,c);page.append(details)'));});
console.log(`${count}/${count} passed`);
