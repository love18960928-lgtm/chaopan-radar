'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict'),path=require('path');
const src=fs.readFileSync(path.resolve(__dirname,'../app-detail-swipe-v222.js'),'utf8');
const c={console,document:{readyState:'loading',addEventListener(){},querySelector(){return null},querySelectorAll(){return []},documentElement:{dataset:{}}},navigator:{},localStorage:{getItem(){return null},setItem(){},removeItem(){}},setTimeout(){},clearTimeout(){},Intl};c.window=c;c.addEventListener=()=>{};vm.createContext(c);vm.runInContext(src,c);
const dates=[];for(let i=1;dates.length<21;i++){const d=new Date(Date.UTC(2026,10,i));if(d.getUTCDay()>0&&d.getUTCDay()<6)dates.push(d.toISOString().slice(0,10));}
// The last two OHLCV rows are screenshot examples; earlier dates/volumes are synthetic.
const bars=dates.map(d=>[d,4070,4200,4025,4160,11553]);bars[20]=[dates[20],4300,4300,3890,3925,12332];
const row={date:dates[20],market:'上市',close:3925,bars,lots:12332};const data={ok:true,fresh:true,close:3925};c.dates=dates;vm.runInContext('r214Sessions={dates}',c);
let n=0;function test(name,fn){fn();n++;console.log('PASS',name)}
test('daily-K volume agrees, reference 1234',()=>{const v=c.r234VolumeEvidence(row,data);assert(v.ok);assert.equal(c.r241EarlyVolume(v),1234);assert(v.gapFailure)});
test('rounding differences up to one lot are tolerated',()=>{for(const lots of [12331,12332,12333,12332.5])assert(c.r234VolumeEvidence({...row,lots},data).ok)});
test('same-snapshot 11-lot disagreement blocks targets',()=>{const r={...row,lots:12343};const v=c.r234VolumeEvidence(r,data);assert(!v.ok);assert(v.reason.includes('統計口徑'));const html=c.r235VolumeCompact(r,data);assert(!html.includes('1,234 張'));assert(html.includes('待核對'));assert(html.includes('統計口徑待核對'))});
test('full-scope exchange 13351.946 lots not mixed with 12332',()=>assert(!c.r234VolumeEvidence({...row,lots:13351.946},data).ok));
test('source note is clear but detailed scope folded',()=>{const html=c.r235VolumeCompact(row,data);assert(html.split('<details>')[0].includes('日K量口徑'));assert(!html.split('<details>')[0].includes('盤後定價'));assert(html.includes('券商可能另含盤後定價、零股等交易'))});
test('12/01 close basis: hypothetical 4300 high yields 4255 and 4210',()=>{const s=c.r235OpeningModel({market:'上市',date:'2026-12-01',close:4160},{ok:true,fresh:true},4300,'');assert.equal(s.warn,4255);assert.equal(s.risk,4210);assert.equal(s.up,4345);assert(s.up<=s.limit.up)});
test('12/02 actual open-high-low-close crosses both candidate levels',()=>{const s=c.r235OpeningModel({market:'上市',date:'2026-12-01',close:4160},{ok:true,fresh:true},4300,4300);assert(3890<s.warn&&3890<s.risk);assert(3925<s.risk);assert(4300===s.h);/* no fill/time/return claim */});
test('12/02 close basis limits next-day scenario',()=>{const s=c.r235OpeningModel({market:'上市',date:'2026-12-02',close:3925},{ok:true,fresh:true},4300,'');assert.equal(s.limit.up,4315);assert.equal(s.up,null);assert.equal(s.warn,4255);assert.equal(s.risk,4210)});
console.log(`${n}/${n} passed`);
