const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const s=fs.readFileSync(__dirname+'/../app-detail-swipe-v222.js','utf8');
const ctx={r211HoldingDate:d=>!!d,r164Fmt:String};
vm.runInNewContext(s.slice(s.indexOf('function r272Drawdown('),s.indexOf('function r251MarketLights(')),ctx);
const bars=require('../data/taiex-daily.json').bars;
const flat=bars.slice(0,20).map(([d])=>[d,100,103,99,100,100]);
const inspect=(...rows)=>ctx.r384Reversals([...flat,...rows.map(([l,c,h],i)=>[bars[20+i][0],c,h,l,c,100])]).at(-1);
assert.equal(inspect([99,102,103]),null);
assert.equal(inspect([98,99,101]).reclaimed,null);
assert.equal(inspect([98,100,101],[99,101,102]).confirmed,null);
assert.equal(inspect([98,100,101],[99,102,103]).status,'破底翻確認');
assert.equal(inspect([98,100,101],[99,102,103],[97,100,102]).status,'破底翻失效');
assert.equal(inspect([98,98,100],[97,97,100],[96,99,101]).status,'破底翻未成立');
assert.equal(inspect([98,98,100],[97,100,102],[99,103,104]).lowDate,bars[21][0]);
const q=ctx.r272Drawdown(bars),flips=q.filter(x=>x.reversal?.confirmed===x.date);
for(const x of flips){
 const i=bars.findIndex(b=>b[0]===x.date),t=x.reversal;
 assert(i>t.start&&i-t.start<=4&&x.date>=t.reclaimed&&t.close>Math.max(t.level,t.high,x.ma5));
 assert.equal(t.level,Math.min(...bars.slice(t.start-20,t.start).map(b=>b[3])));
 assert.equal(t.low,Math.min(...bars.slice(t.start,i+1).map(b=>b[3])));
 assert(ctx.r272SignalText(x).includes(t.lowDate));
}
for(const x of q.slice(-30))assert.deepEqual(ctx.r384Reversals(bars.slice(0,bars.findIndex(b=>b[0]===x.date)+1)).at(-1),x.reversal);
console.log(bars.length,flips.length,ctx.r384Text(flips.at(-1).reversal))
