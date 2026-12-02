const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const s=fs.readFileSync(path.join(__dirname,'..','app-detail-swipe-v222.js'),'utf8');
const ctx={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};ctx.window=ctx;ctx.addEventListener=()=>{};vm.createContext(ctx);vm.runInContext(s,ctx);
const base=Array.from({length:29},(_,i)=>[new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),100,i%6===0?106:103,i%6===3?94:97,100+(i%3-1),1000]);
const bars=[...base,['2026-01-30',112,114,108,112,2000]], date=bars.at(-1)[0];
const stock={bars,date,code:'2330',market:'上市',breakoutEvent:{level:120},breakoutSequence:{phase:'first'},close:112,starPhase:'first',breakoutQuality:'strong',continuationEligible:true};
// Legacy test omitted required event dates and upstream evidence; real strict gate must fail closed.
assert.equal(ctx.strictBreakoutDecision(stock,'first').eligible,false);
assert.equal(ctx.auditConsolidationBreakout(stock).status,'conflict');
const aligned={...stock,breakoutEvent:{level:106,date}};
assert.equal(ctx.auditConsolidationBreakout(aligned).status,'aligned');
assert.equal(ctx.strictBreakoutDecision(aligned,'first').eligible,false,'chart alignment alone cannot certify stock');
const broken={...aligned,bars:bars.map((b,i)=>i===5?[...b.slice(0,3),null,...b.slice(4)]:b)};
assert.equal(ctx.auditConsolidationBreakout(broken).status,'data_gap');
assert.equal(ctx.strictBreakoutDecision(broken,'first').eligible,false);
assert.equal(ctx.strictBreakoutDecision(stock,'hold').eligible,true);
console.log('r59: 7 strict gate and independent chart audit assertions passed');
