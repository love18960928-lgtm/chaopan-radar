"""Regression: delayed official trading calendar must refresh the currently open ETF.
Uses synthetic completed EOD bars and a deferred mocked index response; no internet.
"""
from pathlib import Path
from playwright.sync_api import sync_playwright
import re,datetime,math,shutil
root=Path(__file__).resolve().parents[1]
html=re.sub(r'<script\b[^>]*>.*?</script>','',(root/'index.html').read_text(),flags=re.S|re.I)
js=(root/'app-detail-swipe-v222.js').read_text()
ds=[]; d=datetime.date(2026,12,4)
while len(ds)<120:
 if d.weekday()<5: ds.insert(0,d.isoformat())
 d-=datetime.timedelta(days=1)
vals=[round(6.4+i*.004+math.sin(i/5)*.18,2) for i in range(120)]
bars=[[d,round(p-.02,2),round(p+.05,2),round(p-.06,2),p,20000+i*20] for i,(d,p) in enumerate(zip(ds,vals))]
r={'code':'00406A','name':'測試ETF','assetType':'ETF','market':'上市','latestDate':ds[-1],'date':ds[-1],'close':vals[-1],'bars':bars,'distributionDetail':{'nextExPending':'2026-12-02'}}
idx={'schema':'chaopan-taiex-daily-v1','source':'TWSE/TAIEX/MI_5MINS_HIST','asOf':ds[-1],'missingMonths':[],'bars':[[d,40000+i,40020+i,39980+i,40010+i,123456] for i,d in enumerate(ds)]}
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium') or pw.chromium.executable_path,args=['--no-sandbox'])
 for case in ['late calendar','focused input','switch ETF','closed dialog','incomplete primary calendar']:
  page=b.new_page(viewport={'width':390,'height':900},is_mobile=True,has_touch=True)
  page.set_content(html)
  page.evaluate('''()=>{Object.defineProperty(window,'localStorage',{value:{data:{},getItem(k){return this.data[k]??null},setItem(k,v){this.data[k]=String(v)},removeItem(k){delete this.data[k]}}});window.fetch=()=>new Promise(resolve=>{window.releaseCalendar=(data)=>resolve({ok:true,json:async()=>data})});}''')
  page.add_script_tag(content=js)
  page.evaluate('''r=>{state.mode='live';state.payload={asOf:r.date};r189EtfFresh=()=>true;r214Sessions=null;document.querySelector('#modalOverlay').hidden=false;renderR177EtfDetail(r)}''',r)
  assert page.locator('.r258-blocked').count()==1
  assert page.locator('.r252-row').count()==0
  page.wait_for_function('typeof window.releaseCalendar==="function"')
  if case=='focused input':
   page.locator('.r82-cost-input').fill('7.23')
   page.locator('.r82-cost-input').focus()
  if case=='switch ETF':
   page.evaluate('r=>renderR177EtfDetail({...r,code:"0050",distributionDetail:undefined})',r)
  if case=='closed dialog': page.evaluate('document.querySelector("#modalOverlay").hidden=true')
  if case=='incomplete primary calendar':
   page.evaluate('x=>{const release=window.releaseCalendar;delete window.releaseCalendar;release({...x,missingMonths:["2026-08"]})}',idx)
   page.wait_for_function('typeof window.releaseCalendar==="function"')
   assert page.locator('.r258-blocked').count()==1
  page.evaluate('x=>window.releaseCalendar(x)',idx)
  page.wait_for_function('r214SessionRevision>0')
  if case=='focused input':
   assert page.locator('.r258-blocked').count()==1
   page.locator('.r82-cost-input').evaluate('e=>e.blur()')
  if case=='closed dialog':
   page.wait_for_timeout(100);assert page.locator('.r258-blocked').count()==1
  else:
   page.wait_for_function('document.querySelectorAll(".r252-row").length>2',timeout=5000)
   assert page.locator('.r258-blocked').count()==0
   assert page.locator('.r256-pattern-panel svg').count()>0
   if case=='focused input': assert page.locator('.r82-cost-input').input_value()=='7.23'
   if case=='switch ETF': assert '0050' in page.locator('#modalTitle').inner_text()
  print('PASS',case,flush=True);page.close()
 b.close()
