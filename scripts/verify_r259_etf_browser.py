from pathlib import Path
from playwright.sync_api import sync_playwright
import re,datetime,json,math,os,shutil
root=Path(__file__).resolve().parents[1]; html=(root/'index.html').read_text(); html=re.sub(r'<script\b[^>]*>.*?</script>','',html,flags=re.S|re.I)
# Actual renderer, local offline fixture (all required JS from update pack). No network.
js=(root/'app-detail-swipe-v222.js').read_text(); ds=[];d=datetime.date(2026,12,4)
while len(ds)<120:
 if d.weekday()<5: ds.insert(0,d.isoformat())
 d-=datetime.timedelta(days=1)
vals=[round(6.4+i*.004+math.sin(i/5)*.18,2) for i in range(120)];vals[-1]=6.99
bars=[[d,round(p-.02,2),round(p+.05,2),round(p-.06,2),p,20000+i*20] for i,(d,p) in enumerate(zip(ds,vals))];r={'code':'00406A','name':'主動中信台灣收益（測試）','assetType':'ETF','market':'上市','latestDate':ds[-1],'date':ds[-1],'close':vals[-1],'bars':bars,'changeAmount':round(vals[-1]-vals[-2],2),'changePct':(vals[-1]/vals[-2]-1)*100}
r['distributionDetail']={'nextExPending':'2026-12-02'}
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium') or pw.chromium.executable_path,args=['--no-sandbox']);
 for width in [320,360,390,430]:
  page=b.new_page(viewport={'width':width,'height':900},is_mobile=True,has_touch=True,device_scale_factor=1);page.set_content(html);page.evaluate("Object.defineProperty(window,'localStorage',{value:{data:{},getItem(k){return this.data[k]??null},setItem(k,v){this.data[k]=String(v)},removeItem(k){delete this.data[k]}}})");page.add_script_tag(content=js)
  page.evaluate('''(arg)=>{r214Sessions={dates:arg.ds};state.mode='live';state.payload={asOf:arg.r.date};r189EtfFresh=()=>true;localStorage.setItem('chaopan-etf-00406A-cost','7.23');localStorage.setItem('chaopan-etf-00406A-shares','375');localStorage.setItem('chaopan-etf-00406A-unit','lots');renderR177EtfDetail(arg.r);const e=document.querySelector('#modalOverlay');if(e){e.classList.add('open');e.style.display='block';e.style.position='static';}const c=document.querySelector('#modalContent');c.style.display='block';c.parentElement.style.position='static';c.parentElement.style.maxHeight='none';c.parentElement.style.overflow='visible';c.style.overflow='visible';}''',{'ds':ds,'r':r})
  print(width,page.locator('.r252-rows').inner_text()[:100],flush=True)
  assert page.locator('.r252-card').count()==1
  assert page.locator('.r252-row').count()>2
  assert '待核對' not in page.locator('.r252-metrics').inner_text()
  assert re.search(r'R\d+',js).group() in page.locator('#modalTitle').inner_text()
  assert page.locator('.r256-pattern-panel svg').count()>0
  assert page.locator('.r182-chart svg').count()>0
  assert page.locator('.r252-pnl').inner_text().strip()
  assert page.evaluate('document.querySelector(".r252-card").scrollWidth<=document.querySelector(".r252-card").clientWidth+2')
  row=page.locator('.r252-row').first; row.evaluate('(e)=>e.click()'); p= row.get_attribute('data-price'); assert page.locator('.r253-price-select').input_value()==p
  before=page.locator('.r252-result').inner_text();page.locator('.r258-unit').select_option('shares');after=page.locator('.r252-result').inner_text();assert before!=after
  page.locator('.r258-unit').select_option('lots');
  if width==390 and os.environ.get('R259_PREVIEW_DIR'): page.locator('#modalContent').screenshot(path=str(Path(os.environ['R259_PREVIEW_DIR'])/'R259_ETF_實際程式預覽.png'))
  page.evaluate('''(r)=>{r.distributionDetail={nextExPending:r.date};renderR177EtfDetail(r)}''',r)
  assert page.locator('.r252-row').count()==0;assert '已知除息日缺少確認金額' in page.locator('.r258-blocked').inner_text();assert page.locator('.r256-pattern-panel svg').count()>0;assert '停止型態判斷' in page.locator('.r256-pattern-panel').inner_text();assert page.locator('.r258-manual-price').count()==1
  assert '倍' in page.locator('.r252-metrics').inner_text()
  assert '—' not in page.locator('.r252-volume').inner_text()
  before=page.locator('.r252-result').inner_text();page.locator('.r258-manual-price').fill('7.50');assert before!=page.locator('.r252-result').inner_text()
  if width==390 and os.environ.get('R259_PREVIEW_DIR'):page.locator('#modalContent').screenshot(path=str(Path(os.environ['R259_PREVIEW_DIR'])/'R259_ETF_除息待核對預覽.png'))
  print('PASS',width,flush=True);page.close()
 b.close()
