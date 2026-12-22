'use strict';
const assert=require('node:assert/strict');
const api=require('../portfolio-manager-v140.js');
const h=code=>({code,cost:7,lots:1,buyDate:'2025-01-01'});
const read=(...codes)=>api.parseBackup(JSON.stringify(codes.map(h)));
for(const code of ['00406a','006208','00679B','0050','2454','00878']){
 assert.equal(read(code)[0].code,code.toUpperCase());
}
assert.throws(()=>read('00406a','00406A'));
for(const bad of ['123456','123AB','00406@','abc','00406AA'])assert.throws(()=>read(bad));
const day='2026-12-21';
const quote={date:day,assetType:'ETF',close:8,bars:[[day,8,9,7,8,3000]]};
const holding=h('00406A');
assert.equal(api.review(holding,quote,day).pnl,1000);
assert.equal(api.review(holding,quote,day).add.kind,'wait');
assert.equal(api.review(holding,quote,'2026-12-22').pnl,null);
console.log('PASS R383 ETF portfolio');
