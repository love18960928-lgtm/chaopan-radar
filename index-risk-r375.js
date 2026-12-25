/* R375 TAIEX regime: one implementation for chart and server-side notifications.
   Uses only closed daily OHLCV. Thresholds are research heuristics, not probabilities. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ChaopanIndexRisk=api;})(typeof globalThis==='object'?globalThis:this,function(){
 'use strict';
 const VERSION='r391-index-nextday-plan',finite=x=>typeof x==='number'&&Number.isFinite(x);
 const dateOK=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
 const valid=(b,i,a)=>Array.isArray(b)&&b.length>=6&&dateOK(b[0])&&(!i||b[0]>a[i-1][0])&&b.slice(1,5).every(x=>finite(x)&&x>0)&&b[2]>=Math.max(b[1],b[3],b[4])&&b[3]<=Math.min(b[1],b[4])&&(b[5]===null||finite(b[5])&&b[5]>=0);
 function series(bars){
  if(!Array.isArray(bars)||!bars.every(valid))return [];
  const result=[];let e12=bars[0]?.[4],e26=e12,dea=0,gain=0,loss=0,tr=0,plus=0,minus=0,adx=null,dx=[],k=50,d=50;
  const ma=(i,n)=>bars.slice(i-n+1,i+1).reduce((v,b)=>v+b[4],0)/n;
  for(let i=0;i<bars.length;i++){
   const [date,o,h,l,c,v]=bars[i],p=bars[i-1],delta=p?c-p[4]:0;
   e12+=(c-e12)*2/13;e26+=(c-e26)*2/27;const dif=e12-e26;dea+=(dif-dea)*2/10;const hist=dif-dea;
   if(i){const u=h-p[2],dn=p[3]-l,t=Math.max(h-l,Math.abs(h-p[4]),Math.abs(l-p[4])),up=u>dn&&u>0?u:0,down=dn>u&&dn>0?dn:0;
    if(i<=14){gain+=Math.max(delta,0)/14;loss+=Math.max(-delta,0)/14;tr+=t;plus+=up;minus+=down;}
    else{gain=(13*gain+Math.max(delta,0))/14;loss=(13*loss+Math.max(-delta,0))/14;tr=tr-tr/14+t;plus=plus-plus/14+up;minus=minus-minus/14+down;}
   }
   const pdi=tr?100*plus/tr:0,mdi=tr?100*minus/tr:0;
   if(i>=14){const z=pdi+mdi?100*Math.abs(pdi-mdi)/(pdi+mdi):0;if(adx===null){dx.push(z);if(dx.length===14)adx=dx.reduce((s,x)=>s+x,0)/14;}else adx=(13*adx+z)/14;}
   if(i>=8){const w=bars.slice(i-8,i+1),hi=Math.max(...w.map(b=>b[2])),lo=Math.min(...w.map(b=>b[3]));k=(2*k+(hi===lo?50:100*(c-lo)/(hi-lo)))/3;d=(2*d+k)/3;}
   if(i<64){result.push(null);continue;}
   // Do not bridge a long unverified gap. A complete session calendar is separately checked by chart.
   if(bars.slice(i-64,i+1).some((b,j,a)=>j&&Date.parse(b[0])-Date.parse(a[j-1][0])>14*86400000)){result.push(null);continue;}
   const m5=ma(i,5),m10=ma(i,10),m20=ma(i,20),m60=ma(i,60),m120=i>=119?ma(i,120):null,m240=i>=239?ma(i,240):null;
   const ret1=100*(c/p[4]-1),ret5=100*(c/bars[i-5][4]-1),draw60=100*(c/Math.max(...bars.slice(i-59,i+1).map(b=>b[4]))-1);
   const prior20=bars.slice(i-20,i),priorLow=Math.min(...prior20.map(b=>b[3])),prevHigh=p[2],vBase=prior20.every(b=>finite(b[5])&&b[5]>0)?prior20.reduce((t,b)=>t+b[5],0)/20:null;
   const volRatio=finite(v)&&v>0&&vBase?v/vBase:null,rsi=gain+loss?100*gain/(gain+loss):50;
   // R376: -8% is the start threshold, not a release condition. A rolling
   // high can disappear or a small rebound reduce drawdown without repairing
   // the independently bearish price/MA20/MA60 structure.
   const structureBear=c<m60&&m20<m60&&m60<ma(i-5,60);
   const bear=structureBear&&(draw60<=-8||result.at(-1)?.state==='bear');
   const bearRetained=bear&&draw60>-8;
   const directional=adx>=20&&mdi>pdi,negative=dif<0&&hist<0;
   const weakness=c<m20&&draw60<=-4&&(c<m10||negative||directional);
   const shock=(ret1<=-3&&c<m20)||(c<priorLow&&ret1<=-1.5);
   const shortRebound=c>m5&&c>m10&&c>bars[i-3][4]&&hist>0;
   const repaired=c>m20&&c>m60&&m20>=ma(i-5,20)&&dif>=0;
   const state=bear?'bear':weakness||shock?'warning':repaired?'repaired':'neutral';
   const level=bear?2:weakness||shock?1:0;
   const labels={bear:'中期空方結構',warning:'轉弱警戒',repaired:'多方結構觀察',neutral:'整理／未確認方向'};
   const short=shortRebound?'短線反彈':negative&&c<m10?'短線偏弱':c>m20&&hist>0?'短線改善':'短線整理';
   const range=h-l,giveback=h>p[4]?(h-c)/(h-p[4]):null;
   const stall=volRatio!==null&&volRatio>=1.1&&giveback!==null&&giveback>=.6&&range>0;
   // Legacy risk score only as a replay comparison, not an independent vote.
   const oldScore=+(c<m5)+ +(c<m10)+ +(c<m20)+ +(m5<m10)+ +(ret5<=-3)+ +(c/Math.max(...bars.slice(i-19,i+1).map(b=>b[4]))<=.95);
   const oldLevel=oldScore>=3?(directional&&hist<0?3:2):oldScore===2?1:0;
   const nextMA=n=>bars.slice(i-n+2,i+1).reduce((v,b)=>v+b[4],0)/(n-1);
   const nextDay={ma5:nextMA(5),ma10:nextMA(10),ma20:nextMA(20),ma60:nextMA(60),prevHigh:h,prevLow:l,priorDayHigh:p[2],priorDayLow:p[3],sellBelow:nextMA(10),weakBelow:l,bearBelow:p[3],repairAbove:nextMA(20),midBearRelease:nextMA(60)};
   result.push({version:VERSION,date,close:c,state,label:labels[state],level,short,shock,stall,bearRetained,draw60,ret1,ret5,m5,m10,m20,m60,m120,m240,ma60Slope5:100*(m60/ma(i-5,60)-1),dif,dea,hist,k,d,rsi,pdi,mdi,adx,volRatio,priorLow,prevHigh,giveback,oldLevel,oldScore,nextDay});
  }return result;
 }
 function analyze(bars){return series(bars).at(-1)||null;}
 return {VERSION,series,analyze,valid,dateOK};
});
