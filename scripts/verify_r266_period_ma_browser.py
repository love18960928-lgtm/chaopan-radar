from pathlib import Path
from playwright.sync_api import sync_playwright
import re,json,os,shutil
root=Path(__file__).resolve().parents[1]
feed=json.loads((root/'data/etf-daily.json').read_text()); sessions=[x[0] for x in json.loads((root/'data/taiex-daily.json').read_text())['bars']]
etf=next(x for x in feed['rows'] if x['code']=='00406A');etf={**etf,'date':etf['latestDate']}
stock=next(x for x in json.loads((root/'data/stock-lookup/2.json').read_text())['rows'] if x['code']=='2454')
roots=[root];baseline=os.environ.get('R266_BASELINE');dest=os.environ.get('R266_PREVIEW_DIR')
if baseline:roots.insert(0,Path(baseline))
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium') or pw.chromium.executable_path,args=['--no-sandbox'])
 for source in roots:
  before=source!=root
  html=re.sub(r'<script\b[^>]*>.*?</script>','',(source/'index.html').read_text(),flags=re.S|re.I);js=(source/'app-detail-swipe-v222.js').read_text()
  for width in ([390] if before else [320,360,390,430]):
   page=b.new_page(viewport={'width':width,'height':900},is_mobile=True,has_touch=True,device_scale_factor=1);page.set_content(html)
   page.evaluate("Object.defineProperty(window,'localStorage',{value:{data:{},getItem(k){return this.data[k]??null},setItem(k,v){this.data[k]=String(v)},removeItem(k){delete this.data[k]}}})")
   page.add_script_tag(content=js)
   page.evaluate('''(arg)=>{r214Sessions={dates:arg.ds};state.mode='live';state.payload={asOf:arg.r.date};r189EtfFresh=()=>true;renderR177EtfDetail(arg.r);const e=document.querySelector('#modalOverlay');e.hidden=false;e.classList.add('open');e.style.display='block';e.style.position='static';const c=document.querySelector('#modalContent');c.style.display='block';c.parentElement.style.position='static';c.parentElement.style.maxHeight='none';c.parentElement.style.overflow='visible';c.style.overflow='visible';}''',{'ds':sessions,'r':etf})
   for asset,r in [('ETF',etf),('個股',stock)]:
    if asset=='個股':
     render_stock='''(c)=>{chaopanEodFreshness=()=>({stale:false});state.detail=c;state.payload={asOf:c.date};const root=document.querySelector('#modalContent');root.innerHTML='<div class="detail-title"></div><div class="chart-area"><div id="chartSvg">'+makeChart(c.bars,null,60,[],[],null,c.date)+'</div></div>';arrangeR41Detail(c)}'''
     page.evaluate(render_stock,stock)
     if not before:
      assert page.locator('.r252-row').count()==0,'full archive should retain calendar guard';print('PASS original stock history blocked',width,flush=True)
     # Historical replay using the exact contiguous calendar-covered suffix, not changing production validation.
     replay=page.evaluate('''(c)=>{for(let i=0;i<c.bars.length-36;i++){const bars=c.bars.slice(i);if(r222DefenseWindow(bars,bars.length))return {...c,bars};}return null}''',stock)
     assert replay and len(replay['bars'])>=36
     page.evaluate(render_stock,replay)
    panel=page.locator('.r256-pattern-panel');assert panel.locator('svg').count()>0
    if before:assert page.locator('.r265-context').count()==1
    else:
     box=panel.locator('.r265-context');assert box.count()==1;txt=box.inner_text();assert all(x in txt for x in ['週K','月K','季K','年K','未收完不確認']);assert '完整週期不足' in txt
     assert box.evaluate('(el)=>el.scrollWidth<=el.clientWidth+2');assert page.locator('.r252-card').evaluate('(el)=>el.scrollWidth<=el.clientWidth+2')
     prices=page.locator('.r252-row').evaluate_all('(es)=>es.map(e=>e.dataset.price)');assert len(prices)==len(set(prices));assert len(prices)>2,(asset,width,page.locator('.r252-rows').inner_text(), page.evaluate('(c)=>({data:r164Data(c),vol:r234VolumeEvidence(c,r164Data(c)),window:r222DefenseWindow(c.bars,c.bars.length),tech:r201TechnicalInput(c).reason})',r) if asset=='個股' else '')
     tag=page.locator('.r252-row').filter(has_text=re.compile('週K|月K|季K|年K')).first;has_tag=tag.count()>0
     if asset=='個股':assert has_tag,(asset,width)
     if not has_tag:tag=page.locator('.r252-row').first
     tag.evaluate('(e)=>e.click()');assert page.locator('.r253-price-select').input_value()==tag.get_attribute('data-price');print('PASS',asset,width,tag.get_attribute('data-price'),'period tag' if has_tag else 'no reachable crossing',flush=True)
    if width==390 and dest:
     panel.screenshot(path=str(Path(dest)/(f'R266_{asset}_'+('修正前.png' if before else '修正後.png'))))
     page.locator('.r252-rows').screenshot(path=str(Path(dest)/(f'R266_{asset}_隔日價位_'+('修正前.png' if before else '修正後.png'))))
     print(asset,'MA references',page.locator('.r252-row').filter(has_text=re.compile(r'週K MA|月K MA|季K MA|年K MA')).count(),flush=True)
   page.close()
 b.close()
