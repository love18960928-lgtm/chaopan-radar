from pathlib import Path
import re, shutil
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
js=(root/'app-detail-swipe-v222.js').read_text(); js=js[js.index('const R235_W=920'):]
css=re.search(r'<style id="r235-single-card">(.*?)</style>',(root/'index.html').read_text(),re.S).group(1)
if __name__ == '__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which('chromium') or pw.chromium.executable_path,args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':384,'height':832},has_touch=True,is_mobile=True)
        for etf in (False,True):
            page.set_content('<meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0}'+css+'</style><div id="modalOverlay"><div class="sheet"><div id="modalContent"><div class="r176-one-page '+('r182-etf' if etf else '')+'"><div style="height:1500px;background:#123">測試<button>明細</button></div></div></div></div></div>')
            page.evaluate(js);page.wait_for_timeout(150)
            stage=page.locator('.r235-viewport'); r=stage.bounding_box(); cx=r['x']+r['width']/2;cy=r['y']+r['height']/2
            cdp=page.context.new_cdp_session(page)
            def touch(t,pts):
                cdp.send('Input.dispatchTouchEvent',{'type':t,'touchPoints':[{'x':x,'y':y,'id':i} for i,x,y in pts]})
            def pos():
                page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
                return page.locator('.r235-canvas').evaluate('(el)=>{const m=new DOMMatrix(getComputedStyle(el).transform);return [m.e,m.f,m.a]}')
            orig=pos();touch('touchStart',[(1,cx-35,cy),(2,cx+35,cy)]);touch('touchMove',[(1,cx-120,cy),(2,cx+120,cy)]);z=pos();assert z[2]>orig[2]*2,(orig,z)
            touch('touchMove',[(1,cx-120,cy)]);p=pos();touch('touchMove',[(1,cx-80,cy+40)]);q=pos();assert q[0]>p[0]+10 and q[1]>p[1]+10,(p,q)
            touch('touchMove',[(1,cx-115,cy-10)]);v=pos();assert v[0]<q[0]-10 and v[1]<q[1]-10,(q,v);touch('touchEnd',[])
            # Fresh one-finger drag after releasing both fingers.
            a=pos();touch('touchStart',[(3,cx,cy)]);touch('touchMove',[(3,cx+50,cy+55)]);b=pos();assert b[0]>a[0]+10 and b[1]>a[1]+10,(a,b);touch('touchEnd',[])
            page.get_by_role('button',name='全圖').click();assert abs(pos()[2]-orig[2])<.001
            # At fit, drag must not change the card position or scroll.
            a=pos();touch('touchStart',[(4,cx,cy)]);touch('touchMove',[(4,cx+50,cy+55)]);touch('touchEnd',[]);assert pos()==a,(a,pos())
            print(('ETF' if etf else 'Stock')+' PASS: pinch, remaining finger right/down and left/up, fresh drag, reset, fit locked')
        browser.close()
