'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const root=path.join(__dirname,'..'),src=fs.readFileSync(path.join(root,'app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
const m={k:81,d:80,hist:1,prev:.5,rsi:72,bias:9,pos:11,top:[{}],bottom:[],ma:[1,2,3],mdi:30,pdi:10,adx:30,obvDelta:-1,ret:.09,ratio:1.5,hot:true,cooling:false,stall:false,shadow:false};
const base={k:55,d:60,hist:-1};
const row=(events=[],metrics=m)=>({p:4235,pct:10,name:'漲幅上限',events,x:{m:metrics,label:'突破待確認'}});
const markup=r=>ctx.r254RowMarkup(r,base,{net:-100},null,null,3850);
let n=0;function t(name,fn){fn();n++;console.log('PASS',name)}
t('visible actual extra signals, not merely tooltip',()=>{const h=markup(row([{type:'頭肩頂',phase:'本日收盤穿越',risk:true}]));for(const x of ['RSI過熱','乖離過大','高檔背離','DMI偏弱','OBV下降','頭肩頂 本日收盤穿越'])assert(h.includes('<span>'+x+'</span>'),x);assert.equal((h.match(/data-price="4235"/g)||[]).length,1)});
t('four baseline tiles and exact duplicate suppression',()=>{const h=markup(row());assert.equal((h.match(/class="r254-tech /g)||[]).length,4);assert(!h.includes('<span>KD金叉</span>'));assert(!h.includes('<span>MACD金叉</span>'));assert(!h.includes('<span>布林上軌</span>'));});
t('no cap, deduplicates 20 or more distinct signals',()=>{const events=Array.from({length:22},(_,i)=>({type:'測試型態'+i,phase:'本日收盤穿越',risk:false}));const h=markup(row([...events,events[0]]));for(const e of events)assert(h.includes('<span>'+e.type+' '+e.phase+'</span>'));assert.equal((h.match(/<span>測試型態0 本日收盤穿越<\/span>/g)||[]).length,1);assert.equal((h.match(/data-price="4235"/g)||[]).length,1);});
t('empty extras and missing signals do not create fake tags',()=>{assert.equal(ctx.r255ExtraSignals([],[]).length,0);const h=markup(row([],{...m,k:50,d:50,hist:0,prev:0,rsi:50,bias:0,pos:0,top:[],ma:[3,3,3],mdi:10,pdi:10,obvDelta:0,ratio:1}));assert(!h.includes('r255-extra-grid'));});
t('volume and shape risk displayed once when covered',()=>{const h=markup(row([],{...m,stall:true,shadow:false}));assert(!h.includes('<span>量增價滯</span>'));assert(h.includes('價滯'));});
if(process.env.R255_FIXTURE){fs.writeFileSync(process.env.R255_FIXTURE,markup(row())+markup(row(Array.from({length:20},(_,i)=>({type:'測試型態'+i,phase:'本日收盤穿越',risk:false})))));}
console.log(`${n}/${n} passed`);
