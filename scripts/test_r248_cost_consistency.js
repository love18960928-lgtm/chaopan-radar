'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const src=fs.readFileSync(path.join(__dirname,'../app-detail-swipe-v222.js'),'utf8');
const c={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};c.window=c;c.addEventListener=()=>{};vm.createContext(c);vm.runInContext(src,c);
let count=0;function t(name,fn){fn();console.log('PASS',name);count++}
t('exact total supersedes rounded average',()=>{const opts={total:206050,fee:.03915,tax:.1};assert.equal(c.r248CostBasis(8.23,25000,opts),206050/25000);assert.equal(c.r248CostBasis('',25000,opts),c.r228Net('',25000,8.24,opts).base/25000);});
t('no total preserves average-only price scenario, including no qty',()=>{assert.equal(c.r248CostBasis(100,NaN,{}),100);assert.equal(c.r248CostBasis('',100,{}),null);});
t('invalid explicit cost cannot silently fall back',()=>{for(const x of [0,-1,'bad',Infinity,1e30,.001])assert.equal(c.r248CostBasis(100,100,{total:x}),null);for(const q of [0,1.5,NaN,1e9])assert.equal(c.r248CostBasis(100,q,{total:1000}),null)});
t('gross basis remains available when sale fee missing',()=>{assert.equal(c.r248CostBasis(100,100,{total:10500,fee:''}),105);assert.equal(c.r228Net(100,100,101,{total:10500,fee:'',tax:.3}),null)});
t('same basis for MA P/L and broker total',()=>{const n=25000,b=c.r248CostBasis(8.23,n,{total:206050});assert(Math.abs(c.r194Scenario(8.24,b,n,8.24).amount+50)<1e-6);});
t('gross profit and net loss no longer show profit protection',()=>{const x=c.r228Net(100,100,101.1,{total:10000,fee:.1425,tax:1.2});assert(x.gross>0&&x.net<0);assert(!c.r248ProtectStyle(x,{fresh:true}));assert.equal(c.r234PlanDisplay({title:'獲利保護'},x).title,'風險觀察');});
t('profit highlight retains 1 percent threshold and freshness',()=>{assert(c.r248ProtectStyle({net:200,pct:2},{fresh:true}));assert(!c.r248ProtectStyle({net:200,pct:2},{fresh:false}));assert(!c.r248ProtectStyle({net:1,pct:1},{fresh:true}));assert(!c.r248ProtectStyle(null,{fresh:true}));});
t('profit-label conversion does not mutate share counts or original plan',()=>{const p={title:'獲利減碼',shares:25};assert.equal(c.r234PlanDisplay(p,{net:-2}).shares,25);assert.equal(c.r234PlanDisplay(p,null).title,'風險減碼');assert.equal(p.title,'獲利減碼');});
const bars=Array.from({length:34},(_,i)=>[new Date(Date.UTC(2026,8,i+1)).toISOString().slice(0,10),100,103,99,101,1000]);const row={date:bars.at(-1)[0],close:101,bars};
t('mini chart validates 34 plotted bars and labels actual 26-bar window',()=>{assert.equal(c.r248MiniChartWindow(row).length,34);assert.equal(c.r248MiniChartWindow({...row,bars:bars.slice(-26)}).length,26);});
t('invalid early candle outside last 26 still blocks 34-bar chart',()=>{for(const bad of [[bars[0][0],100,90,99,101,1000],[bars[0][0],100,103,99,101,null],[bars[1][0],100,103,99,101,1000]])assert.equal(c.r248MiniChartWindow({...row,bars:[bad,...bars.slice(1)]}),null);});
t('date or closing quote mismatch suppresses chart',()=>{assert.equal(c.r248MiniChartWindow({...row,close:102}),null);assert.equal(c.r248MiniChartWindow({...row,date:bars.at(-2)[0]}),null);});
t('stock and ETF use basis in actual render wiring',()=>{assert(c.r82BindCost.toString().includes('r99Action(c,basis??NaN,qty,mode)'));assert(c.r82BindCost.toString().includes('refreshCostDefense(data,basis,qty)'));assert(c.r82BindCost.toString().includes('r248ProtectStyle(net,data)'));assert(c.renderR177EtfDetail.toString().includes('refreshCostDefense(costDefenseData,r248CostBasis(cv,actualShares,fees),actualShares)'));});
console.log(`${count}/${count} passed`);
