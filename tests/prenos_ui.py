# Přenos ze starého artefaktu Kalendář 13 × 28 do aplikace.
import os, json, sys
from playwright.sync_api import sync_playwright
H=os.path.dirname(os.path.abspath(__file__)); NEW=open(os.path.join(H,'..','index.html'),encoding='utf8').read(); OLD=open(sys.argv[1] if len(sys.argv)>1 else os.path.join(H,'fixtures','artefakt-kalendar.html'),encoding='utf8').read(); F=[]
EV=[{'id':'a1','title':'Narozeniny tety','date':'2027-01-05','kind':'event'},{'id':'a2','title':'Podat daňové přiznání','date':'2027-03-31','kind':'task'}]
NM=[{'name':'Roman','who':'já','star':True}]
with sync_playwright() as p:
    b=p.chromium.launch(); ctx=b.new_context(viewport={'width':390,'height':844})
    for o in ['https://calendar13x28.github.io','https://artefakt.test']: ctx.grant_permissions(['clipboard-read','clipboard-write'],origin=o)
    ctx.route('https://calendar13x28.github.io/**',lambda r:r.fulfill(body=NEW,content_type='text/html') if r.request.resource_type=='document' else r.fulfill(status=404,body=''))
    ctx.route('https://artefakt.test/**',lambda r:r.fulfill(body=OLD,content_type='text/html'))
    errs=[]; pg=ctx.new_page(); pg.on('pageerror',lambda e:errs.append('old '+str(e)))
    pg.goto('https://artefakt.test/'); pg.evaluate("([e,n])=>{localStorage.setItem('k13.events',JSON.stringify(e));localStorage.setItem('k13.names',JSON.stringify(n));localStorage.setItem('k13.onboarded','true')}",[EV,NM]); pg.reload(); pg.wait_for_timeout(1200)
    with pg.expect_popup() as pi: pg.click('#mvbar')
    ap=pi.value; ap.on('pageerror',lambda e:errs.append('new '+str(e))); ap.wait_for_timeout(2500)
    t=ap.inner_text('#bkMsg2')
    if 'vložená' not in t and 'filled in' not in t: F.append('zpráva: '+t)
    ap.screenshot(path='/tmp/kal-dotaz.png')
    ap.click('#bkRestore'); ap.wait_for_timeout(300); ap.click('#bkRestore'); ap.wait_for_timeout(2500)
    ev=json.loads(ap.evaluate("localStorage.getItem('k13.events')") or '[]')
    if sorted(e['title'] for e in ev)!=sorted(e['title'] for e in EV): F.append('události: '+str([e['title'] for e in ev]))
    if json.loads(ap.evaluate("localStorage.getItem('k13.names')") or '[]')[0]['name']!='Roman': F.append('jmeniny')
    # schránka bez openera
    c=ctx.new_page(); c.goto('https://calendar13x28.github.io/'); c.evaluate("localStorage.clear()"); c.evaluate("t=>navigator.clipboard.writeText(t)",json.dumps({'app':'kalendar13x28','version':2,'events':EV}))
    c.goto('https://calendar13x28.github.io/#z-artefaktu'); c.reload(); c.wait_for_timeout(1500); c.click('#bkPaste'); c.wait_for_timeout(400); c.click('#bkRestore'); c.click('#bkRestore'); c.wait_for_timeout(2000)
    if len(json.loads(c.evaluate("localStorage.getItem('k13.events')") or '[]'))!=2: F.append('schránka')
    if errs: F.append(str(errs[:3]))
    b.close()
print('PRENOS OK' if not F else 'FAIL '+' | '.join(F))
