from pathlib import Path
from playwright.sync_api import sync_playwright
import datetime as dt,json,os,re,shutil
root=Path(__file__).resolve().parents[1]
archive=Path(os.environ.get('R271_ARCHIVE','/mnt/data/r263work'))
sidecar=Path(os.environ.get('R271_SIDECAR','/mnt/data/r271_history_replay/data/stock-history/twse-2454.json'))
actual=next(x for x in json.loads((archive/'data/universe.json').read_text())['rows'] if x['code']=='2454')
actual_days=[x[0] for x in json.loads((archive/'data/taiex-daily.json').read_text())['bars']]
actual_p=json.loads(sidecar.read_text());days=[];d=dt.date(2024,1,1)
while len(days)<600:
 if d.weekday()<5:days.append(d.isoformat())
 d+=dt.timedelta(days=1)
bars=[[d,100,101,99,100,1000] for d in days]
c={'code':'2454','market':'上市','name':'合成測試','date':days[-1],'close':100,'lots':1000,'changeAmount':0,'changePct':0,'bars':bars[-260:]}
p={'schema':'chaopan-stock-history-r271','market':'上市','code':'2454','asOf':days[-1],'volumeUnit':'lots','priceBasis':'raw','bars':bars}
setup='''(arg)=>{chaopanEodFreshness=()=>({stale:false});r214Sessions={dates:arg.ds};state.mode='live';state.payload={asOf:arg.c.date};state.detail=arg.c;state.etfDetail=null;window.requests=[];window.fetch=async(url)=>{requests.push(url);return await new Promise(resolve=>{window.completeHistory=()=>resolve({ok:true,json:async()=>arg.p});});};const root=document.querySelector('#modalContent');root.innerHTML='<div class="detail-title"></div><div class="chart-area"><div id="chartSvg">'+makeChart(arg.c.bars,null,60,[],[],null,arg.c.date)+'</div></div>';arrangeR41Detail(arg.c);const e=document.querySelector('#modalOverlay');e.hidden=false;e.classList.add('open');e.style.display='block';e.style.position='static';root.style.display='block';root.parentElement.style.position='static';root.parentElement.style.maxHeight='none';root.parentElement.style.overflow='visible';root.style.overflow='visible';}'''
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium') or pw.chromium.executable_path,args=['--no-sandbox'])
 html=re.sub(r'<script\b[^>]*>.*?</script>','',(root/'index.html').read_text(),flags=re.S|re.I);js=(root/'app-detail-swipe-v222.js').read_text()
 for width in [320,360,390,430]:
  page=b.new_page(viewport={'width':width,'height':900},is_mobile=True,has_touch=True,device_scale_factor=1);page.set_content(html);page.evaluate("Object.defineProperty(window,'localStorage',{value:{data:{},getItem(k){return this.data[k]??null},setItem(k,v){this.data[k]=String(v)},removeItem(k){delete this.data[k]}}})");page.add_script_tag(content=js)
  page.evaluate(setup,{'ds':days,'c':c,'p':p});assert page.evaluate('requests.length')==1
  cost=page.locator('.r82-cost-input').first;qty=page.locator('.r91-qty-input').first;cost.fill('110');qty.fill('200');ratio=page.locator('.r251-ratio').first;ratio.evaluate('(el)=>{el.value="1.3";el.dispatchEvent(new Event("change"));}')
  prices=page.locator('.r253-price-select');has_price=prices.locator('option').count()>1
  assert has_price, page.locator('.r252-rows').inner_text()
  prices.evaluate('(e)=>{e.selectedIndex=0;e.dispatchEvent(new Event("change"));}');chosen=prices.input_value()
  page.locator('[data-r264-period="week"]').click();out=page.locator('.r264-output');assert '52 根' in out.inner_text(),out.inner_text()
  page.evaluate('completeHistory()');page.wait_for_selector('.r271-history-note');assert '600 根' in page.locator('.r271-history-note').inner_text();assert '120 根' in out.inner_text(),out.inner_text();assert cost.input_value()=='110' and qty.input_value()=='200' and ratio.input_value()=='1.3' and prices.input_value()==chosen;assert page.evaluate('state.detail.bars.length')==260
  assert page.locator('.r252-card').evaluate('(el)=>el.scrollWidth<=el.clientWidth+2');assert page.locator('.r265-context').evaluate('(el)=>el.scrollWidth<=el.clientWidth+2');print('PASS synthetic delayed history + selected price/cost/qty + chart',width,flush=True)
  if width==390:
   page.evaluate(setup,{'ds':actual_days,'c':actual,'p':actual_p});page.locator('[data-r264-period="week"]').click();panel=page.locator('.r264-periods');panel.screenshot(path='/mnt/data/R271_個股週K_修正前.png');before=out.inner_text();page.evaluate('completeHistory()');page.wait_for_selector('.r271-history-note');after=out.inner_text();assert before!=after;assert page.evaluate('state.detail.bars.length')==260;panel.screenshot(path='/mnt/data/R271_個股週K_修正後.png');page.locator('.r256-pattern-panel').screenshot(path='/mnt/data/R271_多週期研究_實際畫面.png');print('PASS actual archive',before.splitlines()[0],'=>',after.splitlines()[0],flush=True)
   page.evaluate(setup,{'ds':days,'c':{**c,'code':'2330'},'p':{**p,'code':'2330'}});page.evaluate('state.detail=null;completeHistory()');page.wait_for_timeout(100);assert page.locator('.r271-history-note').count()==0;print('PASS closed modal cannot refresh',flush=True)
  page.close()
 b.close()
