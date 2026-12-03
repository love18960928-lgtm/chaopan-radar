'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const root=path.resolve(__dirname,'..'),src=fs.readFileSync(path.join(root,'app-detail-swipe-v222.js'),'utf8');
const stub={readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}};
const c={console,document:stub,navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};c.window=c;c.addEventListener=()=>{};vm.createContext(c);vm.runInContext(src,c);
let count=0;const test=(n,f)=>{f();console.log('PASS',n);count++};
// Synthetic 20 prior sessions, not a historical reproduction of the volume average.
const days=[];for(let i=1;days.length<21;i++){const d=new Date(Date.UTC(2026,10,i));if(d.getUTCDay()>0&&d.getUTCDay()<6)days.push(d.toISOString().slice(0,10));}
const bars=days.map(d=>[d,4070,4200,4025,4160,11553]);bars[20]=[days[20],4300,4300,3890,3925,12343];
c.fixture={date:days[20],bars,close:3925,lots:12343};c.days=days;vm.runInContext('r214Sessions={dates:days}',c);
const data={ok:true,fresh:true,close:3925};
test('opening failure example and prior day high',()=>{const x=c.r234VolumeEvidence(c.fixture,data);assert(x.ok);assert(x.gapFailure);assert(x.highAtOpen);assert.equal(x.prevHigh,4200);assert(Math.abs(x.gap-3.3653846)<.00001);assert(Math.abs(x.closePos-35/410)<1e-9)});
test('prior mean excludes today, next mean includes today',()=>{const x=c.r234VolumeEvidence(c.fixture,data);assert.equal(x.priorMean,11553);assert.equal(x.nextMean,11592.5);assert.equal(x.nextTarget,15071);assert.equal(x.nextHeavy,17389);assert(!x.heavy)});
test('missing market session rejected',()=>{const b=bars.slice();b.splice(10,1);assert(!c.r234VolumeEvidence({...c.fixture,bars:b},data).ok)});
test('unit mismatch rejected',()=>assert(!c.r234VolumeEvidence({...c.fixture,lots:12},data).ok));
test('stale data no next-day threshold displayed',()=>{const html=c.r234VolumeMarkup(c.fixture,{...data,fresh:false});assert(html.includes('歷史資料'));assert(!html.includes('下個交易日量能門檻'))});
test('stock only, adjustments blocked',()=>{assert(!c.r234VolumeEvidence({...c.fixture,assetType:'ETF'},data).ok);assert(!c.r234VolumeEvidence({...c.fixture,possiblePriceAdjustment:true},data).ok)});
test('invalid close and unknown cost do not certify',()=>{assert(!c.r234VolumeEvidence(c.fixture,{...data,close:4000}).ok);assert(c.r234HoldingMode(null).label.includes('待設定'))});
test('net loss despite positive gross selects loss mode',()=>{const x=c.r228Net(100,100,100.1,{fee:.1425,tax:.3});assert(x.gross>0);assert(x.net<0);assert(c.r234HoldingMode(x).label.includes('虧損'))});
test('broker total takes priority',()=>{const x=c.r228Net(100,100,101,{fee:0,tax:0,total:10200});assert(c.r234HoldingMode(x).label.includes('虧損'))});
test('net gain and exact break even modes',()=>{assert(c.r234HoldingMode({net:1}).label.includes('獲利'));assert(c.r234HoldingMode({net:0}).label.includes('打平'))});
test('buying cost unknown and bad explicit cost rejected',()=>{assert.equal(c.r228Net(100,100,101,{fee:0,tax:0,total:'bad'}),null)});
test('mode hooked only into stock panel',()=>{assert.equal((src.match(/class="r164-panel r234-adaptive"/g)||[]).length,1);assert(src.includes('net=r228Net(cost,qty,numeric(c.close),fees)'));assert(src.includes('r234HoldingRender(card,net,data,a'));assert(src.includes('無盤中即時量'))});
test('opening failure changes label by net position, not confirmed trade',()=>{const v=c.r234VolumeEvidence(c.fixture,data),p={valid:true,shares:0};const a=c.r234AdaptiveMode(data,p,v,{net:-1});assert(a.title.includes('反彈減碼'));assert(a.note.includes('不等於已確認減碼'));assert(c.r234AdaptiveMode(data,p,v,{net:1}).title.includes('獲利保護'))});
test('healthy bullish stock does not sell just because cost is low',()=>{const a=c.r234AdaptiveMode(data,{valid:true,shares:0,title:'偏多續抱'},{ok:true,gapFailure:false},{net:100});assert.equal(a.title,'偏多續抱觀察');assert(!a.swing)});
test('stale or missing volume does not certify',()=>{assert.equal(c.r234AdaptiveMode({...data,fresh:false},{valid:true,shares:100},{ok:true},{net:-1}).title,'資料待核對');assert.equal(c.r234AdaptiveMode(data,{valid:true,shares:100},{ok:false},{net:-1}).title,'原策略減碼警戒｜量價待核對')});
test('risk and one-share warning retained regardless of profit',()=>{for(const p of [{valid:true,shares:100},{valid:true,shares:0,partialBlocked:true}])assert(c.r234AdaptiveMode(data,p,{ok:true},{net:1}).title.includes('原策略減碼警戒'))});
test('old gross-profit label does not override net loss',()=>{const p={title:'獲利減碼',shares:10};assert.equal(c.r234PlanDisplay(p,{net:-1}).title,'風險減碼');assert.equal(c.r234PlanDisplay(p,{net:1}).title,'獲利減碼');assert.equal(p.title,'獲利減碼')});
console.log(`${count}/${count} passed`);
