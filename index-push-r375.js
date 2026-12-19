/* Single-device Web Push onboarding. Private VAPID key and subscription are
   exported only to the owner's GitHub secret; never put them in public files. */
(function(){
 'use strict';
 const s=()=>document.getElementById('r375PushStatus'),show=t=>{if(s())s().textContent=t;};
 const b64=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
 async function bind(){
  const button=document.getElementById('r375PushEnable'),copy=document.getElementById('r375PushCopy'),box=document.getElementById('r375PushSecret'),reset=document.getElementById('r375PushReset');if(!button)return;
  if(!window.isSecureContext||!('serviceWorker' in navigator)||!('PushManager' in window)||!('Notification' in window)||!crypto?.subtle){show('此瀏覽器不支援網站背景推播；可改用 ntfy。');button.disabled=true;return;}
  let reg;try{reg=await navigator.serviceWorker.register('./sw.js',{scope:'./',updateViaCache:'none'});}catch(_){show('背景服務尚未可用，請確認新版網站已部署。');return;}
  const old=await reg.pushManager.getSubscription();
  if(old){show('此瀏覽器已訂閱；GitHub Secret 與實際收訊仍須確認。');button.disabled=true;reset.hidden=false;}
  else{button.disabled=false;show('尚未訂閱。只需設定一次，其後不必開啟網站。');}
  button.onclick=async()=>{
   button.disabled=true;
   try{
    if(await Notification.requestPermission()!=='granted'){show('通知權限尚未允許，請至 Chrome 網站設定開啟。');return;}
    reg=await navigator.serviceWorker.ready;
    if(await reg.pushManager.getSubscription()){show('已有訂閱；若遺失設定，請先重建。');reset.hidden=false;return;}
    const pair=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign','verify']);
    const raw=await crypto.subtle.exportKey('raw',pair.publicKey),jwk=await crypto.subtle.exportKey('jwk',pair.privateKey);
    const subscription=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:new Uint8Array(raw)});
    box.value=JSON.stringify({publicKey:b64(raw),privateKey:jwk.d,subscription:subscription.toJSON()});
    box.hidden=false;copy.hidden=false;reset.hidden=false;
    show('手機訂閱已建立；請將設定複製到 GitHub Secret RADAR_WEB_PUSH_JSON。這不是已送達確認。');
   }catch(_){show('訂閱未完成，請確認 Chrome 通知權限、網路，或重建。');}
   finally{button.disabled=!!(await reg.pushManager.getSubscription().catch(()=>null));}
  };
  copy.onclick=async()=>{try{await navigator.clipboard.writeText(box.value);show('已複製私密設定。只貼到 GitHub Secret，不要貼到聊天或公開檔案。');}catch(_){box.focus();box.select();show('請手動複製選取的私密設定。');}};
  reset.onclick=async()=>{if(!window.confirm('重建會停用原手機訂閱，必須更新 GitHub Secret。繼續？'))return;try{const sub=await reg.pushManager.getSubscription();if(sub&&!await sub.unsubscribe())throw Error();box.value='';box.hidden=true;copy.hidden=true;reset.hidden=true;button.disabled=false;show('舊訂閱已停用。請重新啟用並更新 Secret。');}catch(_){show('重建失敗，原設定可能仍有效。');}};
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>bind().catch(()=>show('通知設定尚未就緒。')));else bind().catch(()=>show('通知設定尚未就緒。'));
})();
