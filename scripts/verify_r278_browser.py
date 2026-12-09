from pathlib import Path
from playwright.sync_api import sync_playwright
import re,json,os,shutil
root=Path(__file__).resolve().parents[1]
feed=json.loads((root/'data/etf-daily.json').read_text()); sessions=[x[0] for x in json.loads((root/'data/taiex-daily.json').read_text())['bars']]
r=next(x for x in feed['rows'] if x['code']=='00406A');r={**r,'date':r['latestDate']}
stock=next(x for x in json.loads((root/'data/stock-lookup/2.json').read_text())['rows'] if x['code']=='2454')
html=re.sub(r'<script\b[^>]*>.*?</script>','',(root/'index.html').read_text(),flags=re.S|re.I);js=(root/'app-detail-swipe-v222.js').read_text()
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium') or pw.chromium.executable_path,args=['--no-sandbox'])
 for width in [320,360,390,430]:
  page=b.new_page(viewport={'width':width,'height':900},is_mobile=True,has_touch=True,device_scale_factor=1);page.set_content(html)
  page.evaluate("Object.defineProperty(window,'localStorage',{value:{data:{},getItem(k){return this.data[k]??null},setItem(k,v){this.data[k]=String(v)},removeItem(k){delete this.data[k]}}})")
  page.add_script_tag(content=js)
  page.evaluate('''(arg)=>{r214Sessions={dates:arg.ds};state.mode='live';state.payload={asOf:arg.r.date};r189EtfFresh=()=>true;renderR177EtfDetail(arg.r);const e=document.querySelector('#modalOverlay');e.hidden=false;e.classList.add('open');e.style.display='block';e.style.position='static';const c=document.querySelector('#modalContent');c.style.display='block';c.parentElement.style.position='static';c.parentElement.style.maxHeight='none';c.parentElement.style.overflow='visible';c.style.overflow='visible';}''',{'ds':sessions,'r':r})
  out=page.locator('.r264-output');panel=page.locator('.r176-full-chart');assert page.locator('.r182-chart svg').count()>0
  for period,num in [('week',25),('month',6),('quarter',3),('year',1)]:
   page.locator(f'[data-r264-period={period}]').evaluate('(e)=>e.click()');assert out.locator('svg').count()==1;assert '根（圖最多60根）' in out.inner_text(),out.inner_text();assert not page.locator('.r182-chart').is_visible();assert '截至資料日' in out.inner_text() or '起始區間未完整' in out.inner_text()
   assert page.evaluate('document.querySelector(".r264-periods").scrollWidth<=document.querySelector(".r264-periods").clientWidth+2')
  page.locator('[data-r264-period=month]').evaluate('(e)=>e.click()')
  if width==390 and os.environ.get('R264_PREVIEW_DIR'):panel.screenshot(path=str(Path(os.environ['R264_PREVIEW_DIR'])/'R264_ETF_月K.png'))
  page.locator('.r264-adjust').evaluate('(e)=>{e.checked=true;e.dispatchEvent(new Event("change"))}');assert out.locator('svg').count()==1 or '核對' in out.inner_text() or '缺' in out.inner_text(),out.inner_text();print('ETF adjustment',width,out.inner_text()[:100],flush=True)
  page.locator('.r264-adjust').evaluate('(e)=>{e.checked=false;e.dispatchEvent(new Event("change"))}');page.locator('[data-r264-period=day]').evaluate('(e)=>e.click()');assert page.locator('.r182-chart').is_visible();assert not out.is_visible()
  # Stock integration through the actual detail renderer with dependencies available in the backup.
  page.evaluate('''(c)=>{state.detail=c;state.payload={asOf:c.date};const root=document.querySelector('#modalContent');root.innerHTML='<div class="detail-title"></div><div class="chart-area"><div id="chartSvg">'+makeChart(c.bars,null,60,[],[],null,c.date)+'</div></div>';arrangeR41Detail(c)}''',stock)
  assert page.locator('.r264-adjust').is_disabled();out=page.locator('.r264-output');panel=page.locator('.r176-full-chart');assert page.locator('#chartSvg svg').count()==1
  for period,num in [('week',56),('month',14),('quarter',5),('year',2)]:
   page.locator(f'[data-r264-period={period}]').evaluate('(e)=>e.click()');assert out.locator('svg').count()==1;assert '根（圖最多60根）' in out.inner_text(),out.inner_text();assert not page.locator('#chartSvg').is_visible();assert page.evaluate('document.querySelector(".r264-periods").scrollWidth<=document.querySelector(".r264-periods").clientWidth+2')
  page.locator('[data-r264-period=week]').evaluate('(e)=>e.click()')
  if width==390 and os.environ.get('R264_PREVIEW_DIR'):panel.screenshot(path=str(Path(os.environ['R264_PREVIEW_DIR'])/'R264_個股_週K.png'))
  page.locator('[data-r264-period=day]').evaluate('(e)=>e.click()');assert page.locator('#chartSvg').is_visible();assert not out.is_visible()
  print('PASS stock and ETF',width,flush=True)
  page.evaluate("""(raw)=>{window.__RADAR_PREVIEW__=true;R166IndexDaily.install(raw);globalThis.ChaopanHomeIndexR168.open()}""",json.loads((root/'data/taiex-daily.json').read_text()))
  host=page.locator('.r278-index-period-host');assert host.count()==1
  for period in ['week','month','quarter','year']:
   host.locator(f'[data-r264-period={period}]').evaluate('(e)=>e.click()');assert host.locator('.r264-output svg').count()==1;assert not host.locator('.r278-index-daily').is_visible()
  host.locator('[data-r264-period=week]').evaluate('(e)=>e.click()')
  if width==390 and os.environ.get('R264_PREVIEW_DIR'):host.screenshot(path=str(Path(os.environ['R264_PREVIEW_DIR'])/'R278_index_week.png'))
  host.locator('[data-r264-period=day]').evaluate('(e)=>e.click()');assert host.locator('.r278-index-daily').is_visible()
  print('PASS index',width,flush=True);page.close()
 b.close()
