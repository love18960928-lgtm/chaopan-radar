'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),cp=require('node:child_process'),risk=require('../index-risk-r375.js');
const SITE='https://love18960928-lgtm.github.io/chaopan-radar/',BRANCH='radar-index-alert-state',PATH='data/taiex-daily.json';
const digest=x=>crypto.createHash('sha256').update(x).digest('hex');
const day=d=>new Date(d.getTime()+8*3600000).toISOString().slice(0,10);
function fresh(asOf,now,manual=false){
 if(!risk.dateOK(asOf)||asOf>day(now))return false;
 const t=new Date(now.getTime()+8*3600000),today=t.toISOString().slice(0,10),dow=t.getUTCDay(),minutes=t.getUTCHours()*60+t.getUTCMinutes();
 if(asOf===today)return dow>=1&&dow<=5&&minutes>=810;
 if(manual)return (Date.parse(today)-Date.parse(asOf))/86400000<=4;
 if(dow>=1&&dow<=5&&minutes>=810)return false;
 const prior=new Date(Date.parse(today)-86400000);while([0,6].includes(prior.getUTCDay()))prior.setUTCDate(prior.getUTCDate()-1);
 return asOf===prior.toISOString().slice(0,10);
}
function classify(doc,now,manual=false){
 if(doc?.schema!=='chaopan-taiex-daily-v1'||!['TWSE/TAIEX/MI_5MINS_HIST','TWSE/indicesReport/MI_5MINS_HIST'].includes(doc.source)||!Array.isArray(doc.missingMonths)||doc.missingMonths.length||!Array.isArray(doc.bars)||doc.bars.length<65||doc.bars.at(-1)?.[0]!==doc.asOf||!fresh(doc.asOf,now,manual))return null;
 // Align strict raw validation with chart; reject discontinuous/corrupt price.
 if(doc.bars.some((b,i,a)=>!risk.valid(b,i,a)||i&&Math.abs(b[4]/a[i-1][4]-1)>.35))return null;
 return risk.analyze(doc.bars);
}
function plan(r,old){
 if(!r||old&&r.date<old.date)return {send:false,next:old};
 const freshDay=!old||r.date>old.date;
 const higher=r.level>0&&(!old||r.level>old.level);
 const acute=r.shock&&(!old||freshDay||!old.shock);
 const send=!!(higher||acute);
 // Do not lower same-date status on a correction: avoid re-alerting the same event.
 const next={date:r.date,level:freshDay?r.level:Math.max(old.level,r.level),shock:freshDay?r.shock:old.shock||r.shock};
 return {send,next,tag:'index-'+r.date+'-'+(acute?'shock':r.level)};
}
function payload(r,tag,test=false){
 if(test)return {kind:'chaopan-index-alert',title:'超盤手｜手機通知測試',body:'背景推播測試成功。這不是市場警報。',tag:'index-test'};
 const title='超盤手｜'+(r.shock?'加權急跌警報':r.label);
 const body=`${r.date} 盤後｜${r.close.toFixed(2)} 點\n${r.label}／${r.short}｜60日高點回落 ${r.draw60.toFixed(2)}%\nMA20 ${r.m20.toFixed(2)}／MA60 ${r.m60.toFixed(2)}｜DMI ${r.pdi.toFixed(1)}/${r.mdi.toFixed(1)}｜ADX ${r.adx.toFixed(1)}\n非即時，不是買賣指令。`;
 return {kind:'chaopan-index-alert',title,body,tag};
}
function getChannels(env=process.env){
 const c=[];
 if(env.RADAR_WEB_PUSH_JSON?.trim())c.push('web');
 if(env.NTFY_URL?.trim()&&env.NTFY_TOKEN?.trim()&&!c.length)c.push('ntfy'); // prefer native browser; avoid duplicate
 return c;
}
function webConfig(raw){
 let x,s,u;try{x=JSON.parse(raw);s=x.subscription;u=new URL(s?.endpoint);}catch(_){throw Error('Invalid Web Push configuration');}
 const b64=(x,n)=>typeof x==='string'&&/^[A-Za-z0-9_-]+$/.test(x)&&Buffer.from(x,'base64url').length===n;
 if(u.protocol!=='https:'||u.username||u.password||u.port||!['fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com'].includes(u.hostname)||!b64(x.publicKey,65)||!b64(x.privateKey,32)||!b64(s.keys?.p256dh,65)||!b64(s.keys?.auth,16))throw Error('Invalid Web Push configuration');
 return x;
}
async function send(channel,msg,env=process.env,webpush=null,fetcher=fetch){
 try{
  if(channel==='web'){
   const x=webConfig(env.RADAR_WEB_PUSH_JSON);
   const wp=webpush||require('web-push');await wp.sendNotification(x.subscription,JSON.stringify(msg),{vapidDetails:{subject:SITE,publicKey:x.publicKey,privateKey:x.privateKey},TTL:21600,urgency:'high',timeout:20000});return;
  }
  const url=new URL(env.NTFY_URL);if(url.protocol!=='https:'||url.username||url.password||!url.pathname.replace(/\//g,'')||url.search||url.hash)throw Error();
  const resp=await fetcher(url,{method:'POST',redirect:'error',headers:{Authorization:'Bearer '+env.NTFY_TOKEN,Title:'Chaopan TAIEX Alert',Priority:'4',Click:SITE,'Content-Type':'text/plain; charset=utf-8'},body:msg.title+'\n'+msg.body,signal:AbortSignal.timeout(20000)});
  if(!resp.ok)throw Error();
 }catch(e){throw Error(channel+' push failed: check repository Secret, subscription and phone permission (details hidden)');}
}
async function verify(fetcher=fetch){
 const local=fs.readFileSync(PATH),res=await fetcher(SITE+PATH+'?r375='+Date.now(),{cache:'no-store',redirect:'error',signal:AbortSignal.timeout(30000)});
 if(!res.ok)throw Error('Pages unavailable');
 const bytes=Buffer.from(await res.arrayBuffer());if(digest(local)!==digest(bytes))throw Error('Pages data not synchronized with repository');
 return JSON.parse(bytes);
}
const git=(args,input)=>cp.execFileSync('git',args,{input,encoding:'utf8',stdio:['pipe','pipe','pipe']}).trim();
function loadState(){
 const ref='refs/heads/'+BRANCH;
 if(!git(['ls-remote','--heads','origin',ref]))return {state:{schema:1,channels:{}},base:null};
 git(['fetch','--no-tags','origin',ref]);const base=git(['rev-parse','FETCH_HEAD']),state=JSON.parse(git(['show',base+':state.json']));
 if(state.schema!==1||!state.channels||typeof state.channels!=='object'||Array.isArray(state.channels))throw Error('Bad alert state');
 for(const v of Object.values(state.channels))if(!risk.dateOK(v.date)||![0,1,2].includes(v.level)||typeof v.shock!=='boolean')throw Error('Invalid alert state');
 return {state,base};
}
function saveState(state,base){
 const blob=git(['hash-object','-w','--stdin'],JSON.stringify(state)+'\n'),tree=git(['mktree'],'100644 blob '+blob+'\tstate.json\n');
 if(base&&tree===git(['rev-parse',base+'^{tree}']))return base;
 const commit=git(['commit-tree',tree,'-m','R375 index alert state',...(base?['-p',base]:[])]);
 git(['push','origin',commit+':refs/heads/'+BRANCH]);return commit;
}
async function main(){
 const channels=getChannels();if(!channels.length){
  const message='PUSH_NOT_CONFIGURED: no push was sent. Configure RADAR_WEB_PUSH_JSON or the ntfy credentials.';
  if(process.env.TEST_PUSH==='true')throw Error(message);
  console.log('::warning::'+message);return;
 }
 if(process.env.TEST_PUSH==='true'){for(const c of channels){await send(c,payload(null,null,true));console.log('TEST_PUSH_ACCEPTED',c);}return;}
 const doc=await verify(),r=classify(doc,new Date(),process.env.MANUAL==='true');
 if(!r){console.log('NO_ALERT: data date, calendar, integrity or freshness not verified');return;}
 const {state,base}=loadState();let head=base;
 // Use a hash of public key only as identity, never persist subscription or private key.
 for(const c of channels){const id=c==='web'?'web-'+digest(webConfig(process.env.RADAR_WEB_PUSH_JSON).publicKey).slice(0,16):'ntfy';
  const p=plan(r,state.channels[id]);if(!p.next)continue;
  if(p.send){await send(c,payload(r,p.tag));console.log('PUSH_ACCEPTED',c,r.date,r.state);}
  else console.log('NO_NEW_ALERT',r.date,r.state);
  state.channels[id]=p.next;head=saveState(state,head);
 }
}
module.exports={fresh,classify,plan,payload,getChannels,webConfig,send,verify};
if(require.main===module)main().catch(e=>{console.error('R375 alert stopped:',e.message);process.exitCode=1;});
