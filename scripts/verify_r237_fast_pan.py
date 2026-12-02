"""Browser-level fast-pan regression; synthetic burst, not physical phone FPS."""
from pathlib import Path
import re, shutil
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
js=(root/'app-detail-swipe-v222.js').read_text(); js=js[js.index('const R235_W=920'):]
css=re.search(r'<style id="r235-single-card">(.*?)</style>',(root/'index.html').read_text(),re.S).group(1)
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium') or pw.chromium.executable_path,args=['--no-sandbox'])
    for etf in (False,True):
        page=browser.new_page(viewport={'width':384,'height':832},has_touch=True,is_mobile=True)
        page.set_content('<meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0}'+css+'</style><div id="modalOverlay"><div class="sheet"><div id="modalContent"><div class="r176-one-page '+('r182-etf' if etf else '')+'"><div style="height:1500px;background:#123">測試</div></div></div></div></div>')
        page.evaluate(js);page.wait_for_timeout(100)
        for _ in range(4):page.get_by_role('button',name='放大',exact=True).click()
        page.wait_for_timeout(100)
        result=page.evaluate('''async()=>{
          const stage=document.querySelector('.r235-viewport'),c=document.querySelector('.r235-canvas');
          const pos=()=>{const m=new DOMMatrix(getComputedStyle(c).transform);return [m.e,m.f,m.a]};
          const r=stage.getBoundingClientRect(),cx=r.left+r.width/2,cy=r.top+r.height/2;
          const send=(type,x,y)=>stage.dispatchEvent(new PointerEvent(type,{pointerId:1,pointerType:'touch',clientX:x,clientY:y,bubbles:true,cancelable:true}));
          const before=pos();let reads=0,writes=0;const old=stage.getBoundingClientRect.bind(stage);stage.getBoundingClientRect=()=>{reads++;return old()};
          const mo=new MutationObserver(rs=>{writes+=rs.length});mo.observe(c,{attributes:true,attributeFilter:['style']});
          send('pointerdown',cx,cy);reads=0;
          for(let i=1;i<=120;i++)send('pointermove',cx+i*.5,cy+i*.5);
          send('pointerup',cx+60,cy+60);
          await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
          const after=pos();mo.disconnect();return {reads,writes,dx:after[0]-before[0],dy:after[1]-before[1],scale:after[2]};
        }''')
        assert result['reads']==0,result
        assert result['writes']==1,result
        assert abs(result['dx']-60)<.01 and abs(result['dy']-60)<.01,result
        print(('ETF' if etf else 'Stock')+' PASS: 120 pointer moves, '+str(result))
        page.close()
    browser.close()
