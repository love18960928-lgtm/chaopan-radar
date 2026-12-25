'use strict';
// V3.1.1-r44-index-regime-20261020 network-first shell: network-first app shell; preserve existing EOD snapshot cache.
// This helps recover from older cache-first service workers after a successful GitHub Pages deploy.
const STATIC = 'chaopan-static-r395-20261225-auto-list-visible';
const CORE = ["./index.html", "./index-risk-r375.js?v=r395-20261225-auto-list-visible", "./index-push-r375.js?v=r381-20261221", "./phase-regime-v307.js?v=20261016-v307", "./rank-lenses-v308.js?v=20261016-v308", "./institutional-amount-v312.js?v=20261019-r19", "./radar-extras-v311.js?v=20261018-v311-r15", "./trade-desk-v310.js?v=20261018-v311-r15", "./trade-guidance-v311.js?v=20261018-v311-r15", "./market-intel-v311.js?v=r395-20261225-auto-list-visible", "./stock-stage-v318.js?v=20261019-r31-trend-watch", "./maintrend_strategy_v320.js?v=20261019-r20", "./sector-stage-v325.js?v=20261027-combined-guard2", "./battle-six-v138.js?v=r45-trade-guard-20261107", "./portfolio-manager-v140.js?v=r383-portfolio", "./tomorrow-radar-v110.js?v=20261020-r42-liquidity-risk", "./investor-desk-v100.js?v=20261020-r44-5-investor", "./market-regime-v100.js?v=20261020-r44-4-market-compare", "./app-detail-swipe-v222.js?v=r395-20261225-auto-list-visible", "./app.css?v=20261031-remove-three-low", "./mobile-overflow-fix.css?v=20261024-1", "./manifest.webmanifest", "./assets/icon-192.png"];

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    // A missing optional script must not prevent the new worker from activating.
    try {
      const cache = await caches.open(STATIC);
      await Promise.allSettled(CORE.map(path => cache.add(new Request(path,{cache:'reload'}))));
    } catch (err) { /* Stay usable online even if precaching is unavailable. */ }
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    try {
      const keys = await caches.keys();
      await Promise.all(keys.filter(key => key.startsWith('chaopan-static-') && key !== STATIC)
        .map(key => caches.delete(key)));
    } catch (err) { /* Keep activation from being blocked by cache errors. */ }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  const isEod = /\/data\/(radar|universe|market-intel|index-history|taiex-daily|otc-daily|etf-daily|etf-watchlist)\.json$/.test(url.pathname) || /\/data\/stock-lookup\/(index|[0-9])\.json$/.test(url.pathname) || /\/data\/stock-history\/(?:twse|tpex)-[0-9A-Z]{2,10}\.json$/.test(url.pathname);
  if (isEod) {
    // Preserve the application's existing safety policy: never silently replace
    // failed network EOD responses with an old snapshot presented as current.
    event.respondWith(fetch(request)); // only the application may persist a verified snapshot
    return;
  }

  const isShell = request.mode === 'navigate' ||
    /\/(index\.html|index-risk-r375\.js|index-push-r375\.js|app\.css|mobile-overflow-fix\.css|app-detail-swipe-v222\.js|stock-stage-v318\.js|phase-regime-v307\.js|rank-lenses-v308\.js|trade-desk-v310\.js|trade-guidance-v311\.js|market-intel-v311\.js|radar-extras-v311\.js|institutional-amount-v312\.js|maintrend_strategy_v320\.js|sector-stage-v325\.js|tomorrow-radar-v100\.js|tomorrow-radar-v110\.js|battle-six-v138\.js|portfolio-manager-v140\.js|market-regime-v100\.js|investor-desk-v100\.js|manifest\.webmanifest)$/.test(url.pathname);
  if (!isShell) return;

  // Ask the server whether the app code changed; fall back to last working
  // shell only when offline. URL query strings alone cannot evade an old SW.
  event.respondWith((async () => {
    try {
      const response = await fetch(request, {cache: 'reload'});
      if (response.ok) {
        try {
          const cache = await caches.open(STATIC);
          await cache.put(request.mode==='navigate'?'./index.html':request, response.clone());
        } catch (err) { /* Non-fatal cache failure. */ }
      }
      return response;
    } catch (err) {
      try {
        const cache = await caches.open(STATIC);
        const response = await cache.match(request) ||
          (request.mode === 'navigate' ? await cache.match('./index.html') : null);
        if (response) {
          const requested = url.searchParams.get('v');
          if (request.mode === 'navigate' && requested && /^r\d+$/i.test(requested)) {
            const html = await response.clone().text();
            if (!html.includes('RADAR '+requested.toLowerCase()+' ·')) throw err;
          }
          return response;
        }
      } catch (cacheError) { /* No offline copy. */ }
      throw err;
    }
  })());
});

// R375: actual push service (runs even when no page is open).
self.addEventListener('push',event=>{
  let msg;try{msg=event.data?.json();}catch(_){msg=null;}
  if(!msg||msg.kind!=='chaopan-index-alert'||typeof msg.title!=='string'||typeof msg.body!=='string')return;
  const tag=typeof msg.tag==='string'?msg.tag.slice(0,80):'chaopan-index';
  event.waitUntil((async()=>{
    await self.registration.showNotification(msg.title.slice(0,100),{body:msg.body.slice(0,700),tag,icon:'./assets/icon-192.png',data:{kind:'chaopan-index-alert'},renotify:false});
    // Do not record local permission tests as server delivery. No secret is stored here.
    try{const cache=await caches.open('chaopan-push-receipt-r376');await cache.put(new URL('./__push_receipt__',self.registration.scope).href,new Response(JSON.stringify({at:new Date().toISOString(),tag,title:msg.title.slice(0,100)}),{headers:{'Content-Type':'application/json'}}));}catch(_){}
    try{const clients=await self.clients.matchAll({type:'window',includeUncontrolled:true});for(const c of clients)c.postMessage({kind:'chaopan-push-received'});}catch(_){}
  })());
});
self.addEventListener('notificationclick',event=>{
  if(event.notification.data?.kind!=='chaopan-index-alert')return;
  event.notification.close();
  event.waitUntil((async()=>{const url=new URL('./',self.registration.scope).href;
    const clients=await self.clients.matchAll({type:'window',includeUncontrolled:true});
    const existing=clients.find(c=>c.url.startsWith(url));if(existing){await existing.focus();existing.postMessage?.({kind:'chaopan-push-refresh'});return;}await self.clients.openWindow(url);
  })());
});
