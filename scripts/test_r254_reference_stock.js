'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const root=path.join(__dirname,'..'),src=fs.readFileSync(path.join(root,'app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(src,ctx);
const m={k:81,d:80,hist:1,prev:.5,rsi:72,bias:9,pos:11,top:[],bottom:[],ma:[1,2,3],mdi:30,pdi:10,adx:30,obvDelta:-1,ret:.09,ratio:1.5,hot:true,cooling:false,stall:false,shadow:false};
const r={p:4235,pct:10,name:'漲幅上限',events:[],x:{m,label:'突破待確認'}},base={k:55,d:60,hist:-1};let n=0;function t(name,fn){fn();n++;console.log('PASS',name)}
t('four computed cells per unique price, full tags in accessible name',()=>{const html=ctx.r254RowMarkup(r,base,{net:-100},null,null,3850);assert.equal((html.match(/data-price="4235"/g)||[]).length,1);assert.equal((html.match(/class="r254-tech /g)||[]).length,4);for(const tag of ctx.r252Signals(m,base))assert(html.includes(tag));});
t('gold cross not fabricated if no state change',()=>{assert.equal(ctx.r254TechCells(m,base)[0].v,'金叉');assert.equal(ctx.r254TechCells(m,{k:82,d:80,hist:1})[0].v,'高檔');assert.equal(ctx.r254TechCells({...m,k:50,d:60,hist:-1},{k:60,d:55,hist:1})[1].v,'死叉');});
t('volume cell changes with assumptions, not price alone',()=>{assert.equal(ctx.r254TechCells(m,base)[2].v,'放量');assert.equal(ctx.r254TechCells({...m,ratio:.7},base)[2].v,'量縮');assert.equal(ctx.r254TechCells({...m,stall:true},base)[2].v,'價滯');});
t('one active band, defense priority',()=>{for(const a of ['突破待確認','震盪觀察','反彈減碼觀察','防守失守觀察'])assert.equal((ctx.r254ActionBand(a).match(/aria-current="true"/g)||[]).length,1);assert(ctx.r254ActionBand('防守失守觀察').includes('r254-band-3 active'));});
t('holding input and collapsed assumptions kept',()=>{const h=ctx.r252Card({code:'TEST',date:'2026-12-04'});for(const name of ['r82-cost-input','r91-qty-input','r254-topline','r254-assumptions','r253-price-select','r254-band'])assert(h.includes(name));});
t('reference style loaded and core chart preserved',()=>{assert(fs.readFileSync(path.join(root,'index.html'),'utf8').includes('r254-reference-stock'));assert(src.includes('details.append(chart);r264BindPeriods(details,c);page.append(details)'));assert(src.includes('r254RowMarkup'));});
console.log(`${n}/${n} passed`);
