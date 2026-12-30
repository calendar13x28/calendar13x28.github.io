# Test systémového tlačítka Zpět, včetně chování Chromu na Androidu, který přeskakuje záznamy
# historie přidané bez ťuknutí (napodobeno skokem o dva záznamy zpět).
# Spuštění: python3 tests/zpet.py [cesta k index.html]
import os, sys
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'index.html'))
CHROME = os.environ.get('CHROME', '/usr/bin/google-chrome')
results = []
check = lambda n, ok, d='': results.append((n, bool(ok), d))

def fresh(b):
    pg = b.new_context(viewport={'width': 390, 'height': 800}, locale='cs-CZ', has_touch=True, is_mobile=True).new_page()
    pg.goto('https://example.com/')  # stránka „před“ aplikací = domovská obrazovka
    pg.goto('file://' + HTML)
    pg.evaluate("s => { localStorage.clear(); for (const [k, v] of Object.entries(s)) localStorage.setItem('k13.' + k, v); }", {'onboarded': 'true', 'toured': 'true', 'xOffered': 'true', 'swipeHinted': 'true'})
    pg.reload(); pg.wait_for_timeout(600)
    return pg

inapp = lambda pg: pg.url.startswith('file')
day = lambda pg: inapp(pg) and pg.evaluate("!!document.querySelector('#hours')")
toast = lambda pg: inapp(pg) and 'ještě jednou' in pg.inner_text('#toast')
def back(pg, skip=False):
    pg.evaluate("history.go(-2)") if skip else pg.go_back(); pg.wait_for_timeout(600)
def tap_today(pg): pg.evaluate("document.querySelector('#mgrid .cell.today').click()"); pg.wait_for_timeout(500)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME)

    pg = fresh(b); tap_today(pg)
    pg.click('#fab'); pg.wait_for_timeout(400); pg.fill('[name=evtitle]', 'Test'); pg.click('#evForm button[type=submit]'); pg.wait_for_timeout(500)
    back(pg); check('den → Zpět → měsíc', inapp(pg) and not day(pg))
    back(pg); check('měsíc → Zpět → hláška, aplikace zůstane', inapp(pg) and toast(pg))
    back(pg); check('hláška → Zpět → aplikace se zavře', not inapp(pg), pg.url)
    pg.close()

    # Chrome přeskočí záznam přidaný bez ťuknutí: Zpět skočí rovnou o dva záznamy
    pg = fresh(b); tap_today(pg)
    pg.click('#fab'); pg.wait_for_timeout(400); pg.fill('[name=evtitle]', 'Test'); pg.click('#evForm button[type=submit]'); pg.wait_for_timeout(500)
    n = pg.evaluate("history.state.n")
    check('po ťuknutí je připravený ochranný záznam navíc', n >= 2, str(n))
    back(pg, skip=True); check('Chrome přeskočí záznam: den → měsíc, aplikace zůstane', inapp(pg) and not day(pg))
    back(pg); check('Chrome: měsíc → hláška, aplikace zůstane', inapp(pg) and toast(pg))
    back(pg); check('Chrome: hláška → aplikace se zavře', not inapp(pg), pg.url)
    pg.close()

    # otevřený formulář, menu a podstránka menu se zavírají postupně
    pg = fresh(b); tap_today(pg)
    pg.click('#fab'); pg.wait_for_timeout(400)
    back(pg); check('formulář → Zpět → zavře se, zůstane den', inapp(pg) and day(pg) and not pg.evaluate("document.querySelector('#sheet').classList.contains('open')"))
    pg.evaluate("location.hash = 'nabidka'"); pg.wait_for_timeout(500)  # menu ze dne (v denním pohledu je vlevo nahoře zpět)
    pg.click('[data-act="datePage"]'); pg.wait_for_timeout(500)
    back(pg); check('podstránka menu → Zpět → hlavní menu', inapp(pg) and pg.evaluate("document.querySelector('#drawer').classList.contains('open')"))
    back(pg); check('menu → Zpět → zavře se, zůstane den', inapp(pg) and not pg.evaluate("document.querySelector('#drawer').classList.contains('open')") and day(pg))
    back(pg); check('pak den → měsíc', inapp(pg) and not day(pg))
    back(pg); check('pak hláška', inapp(pg) and toast(pg))
    pg.wait_for_timeout(2700); back(pg); check('po vypršení hlášky Zpět znovu jen upozorní', inapp(pg) and toast(pg))
    pg.close()
    b.close()

ok = sum(1 for r in results if r[1])
for name, passed, detail in results:
    print(('PROŠLO  ' if passed else 'SELHALO ') + name + ('' if passed or not detail else f'  →  {detail}'))
print(f'\n{ok}/{len(results)} prošlo')
sys.exit(0 if ok == len(results) else 1)
