from pathlib import Path
from playwright.sync_api import sync_playwright
import re,json,os,shutil
root=Path(__file__).resolve().parents[1]
feed=json.loads((root/'data/etf-daily.json').read_text()); sessions=[x[0] for x in json.loads((root/'data/taiex-daily.json').read_text())['bars']]
r=next(x for x in feed['rows'] if x['code']=='00406A');r={**r,'date':r['latestDate']}
shares=r['bars'][-1][5]; early=(shares+9999)//10000; target=(sum(x[5] for x in r['bars'][-20:])*13+199999)//200000
# Historical replay of archived official EOD data, not a current session certification.
roots=[root]
if os.environ.get('R263_BASELINE'): roots.insert(0,Path(os.environ['R263_BASELINE']))
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium') or pw.chromium.executable_path,args=['--no-sandbox'])
 for source in roots:
  before=source!=root
  html=re.sub(r'<script\b[^>]*>.*?</script>','',(source/'index.html').read_text(),flags=re.S|re.I);js=(source/'app-detail-swipe-v222.js').read_text()
  for width in ([390] if before else [320,360,390,430]):
   page=b.new_page(viewport={'width':width,'height':900},is_mobile=True,has_touch=True,device_scale_factor=1);page.set_content(html)
   page.evaluate("Object.defineProperty(window,'localStorage',{value:{data:{},getItem(k){return this.data[k]??null},setItem(k,v){this.data[k]=String(v)},removeItem(k){delete this.data[k]}}})")
   page.add_script_tag(content=js)
   page.evaluate('''(arg)=>{r214Sessions={dates:arg.ds};state.mode='live';state.payload={asOf:arg.r.date};r189EtfFresh=()=>true;renderR177EtfDetail(arg.r);const e=document.querySelector('#modalOverlay');e.hidden=false;e.classList.add('open');e.style.display='block';e.style.position='static';const c=document.querySelector('#modalContent');c.style.display='block';c.parentElement.style.position='static';c.parentElement.style.maxHeight='none';c.parentElement.style.overflow='visible';c.style.overflow='visible';}''',{'ds':sessions,'r':r})
   assert page.locator('.r252-row').count()>2
   assert page.locator('.r256-pattern-panel svg').count()>0
   assert page.locator('.r182-chart svg').count()>0
   vol=page.locator('.r252-volume').inner_text(); print('before' if before else 'after',width,vol,flush=True)
   if not before:
    assert f'{early:,}' in vol and f'{target:,}' in vol,vol
    scenario_shares=round(sum(x[5] for x in r['bars'][-20:])/20); expected=f'{scenario_shares/1000:,.3f}'.rstrip('0').rstrip('.')
    assert f'假設量 {expected} 張' in page.locator('.r252-result').inner_text()
    page.locator('.r254-assumptions summary').click();page.locator('.r251-ratio').select_option('1.5'); scenario_shares=round(sum(x[5] for x in r['bars'][-20:])/20*1.5); expected=f'{scenario_shares/1000:,.3f}'.rstrip('0').rstrip('.')
    assert f'假設量 {expected} 張' in page.locator('.r252-result').inner_text()
    page.locator('.r251-ratio').select_option('1');page.locator('.r254-assumptions summary').click()
    assert page.evaluate('document.querySelector(".r252-card").scrollWidth<=document.querySelector(".r252-card").clientWidth+2')
    page.locator('.r82-cost-input').fill('7.24');page.locator('.r91-qty-input').fill('1');page.locator('.r258-unit').select_option('lots');assert page.locator('.r252-pnl').inner_text()!='—'
    page.locator('.r82-cost-input').fill('');page.locator('.r91-qty-input').fill('')
   if width==390 and os.environ.get('R263_PREVIEW_DIR'):
    page.locator('#modalContent').screenshot(path=str(Path(os.environ['R263_PREVIEW_DIR'])/('R263_修正前.png' if before else 'R263_修正後.png')))
   page.close()
 b.close()
