from pathlib import Path
from playwright.sync_api import sync_playwright
import json,re,shutil,os
root=Path(__file__).resolve().parents[1]
fixture=Path(os.environ.get('R268_FIXTURE','/tmp/r268fixture.json'))
# Generate the same deterministic, explicitly synthetic weekly failed breakout used in the unit test.
import subprocess
subprocess.run(['node',str(root/'scripts/test_r268_period_risk.js')],env={**os.environ,'R268_FIXTURE':str(fixture)},check=True,capture_output=True)
a=json.loads(fixture.read_text());out=Path(os.environ.get('R268_PREVIEW_DIR','/mnt/data'));out.mkdir(exist_ok=True)
base=Path(os.environ.get('R268_BASELINE','/mnt/data/r267work'))
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=shutil.which('chromium') or pw.chromium.executable_path,args=['--no-sandbox'])
 for source in [base,root]:
  old=source==base;html=re.sub(r'<script\b[^>]*>.*?</script>','',(source/'index.html').read_text(),flags=re.S|re.I);js=(source/'app-detail-swipe-v222.js').read_text()
  for width in ([390] if old else [320,360,390,430]):
   page=b.new_page(viewport={'width':width,'height':900},is_mobile=True,has_touch=True,device_scale_factor=1)
   page.set_content(html);page.evaluate("Object.defineProperty(window,'localStorage',{value:{getItem(){return null},setItem(){},removeItem(){}}})");page.add_script_tag(content=js)
   for kind in ['個股','ETF']:
    page.evaluate('''(a)=>{const c={...a.c,assetType:a.kind==='ETF'?'ETF':'STOCK'};const context=r265Context(c,{bars:c.bars},a.ds);document.body.innerHTML='<main style="background:#081e2b;color:#dbeaf0;padding:10px;max-width:100%;box-sizing:border-box"><div style="font-size:13px;color:#dbeaf0;margin-bottom:5px">'+a.kind+'｜合成測試行情（非實際股價）</div><section class="r164-panel r256-pattern-panel" style="display:block">'+r265ContextMarkup(context)+'</section></main>';document.body.style.margin='0';document.body.style.display='block';}''',{**a,'kind':kind})
    panel=page.locator('main');assert panel.evaluate('(el)=>el.scrollWidth<=el.clientWidth+2')
    if not old:
     assert panel.locator('.r268-risk').count()>0;assert '假突破警戒' in panel.inner_text();assert '日均量 2.00倍' in panel.inner_text();assert ('疑似賣壓' in panel.inner_text()) == (kind=='個股');assert '背離需55根' in panel.inner_text()
    if width==390:panel.screenshot(path=str(out/f'R268_{kind}_{"修正前" if old else "修正後"}.png'))
    print('PASS', 'baseline' if old else 'new',kind,width,flush=True)
   page.close()
 b.close()
