# Regresní testy k opravám z auditu (ukládání a obnova, rychlé zadání, opakování, bezpečné
# vykreslování, dvě okna, připomínky, popisky data, tlačítko Zpět, převod 13 × 28).
# Spuštění: python3 tests/regrese-audit.py [cesta k index.html]
# Každý test běží v čistém profilu prohlížeče se smyšlenými daty z tests/testovaci-data.json,
# skutečná data uživatele se nepoužívají.
import json, os, sys, mimetypes
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'index.html'))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
FIX = json.load(open(os.path.join(HERE, 'testovaci-data.json'), encoding='utf-8'))
CHROME = os.environ.get('CHROME', '/usr/bin/google-chrome')
SITE = 'https://calendar13x28.github.io/'
results = []

def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))

def serve(route):
    path = route.request.url[len(SITE):].split('?')[0].split('#')[0] or 'index.html'
    f = HTML if path == 'index.html' else os.path.join(ROOT, path)
    if not os.path.isfile(f):
        return route.fulfill(status=404, body='not found')
    route.fulfill(status=200, body=open(f, 'rb').read(), headers={'content-type': mimetypes.guess_type(f)[0] or 'application/octet-stream'})

def newctx(b, **kw):
    return b.new_context(viewport={'width': 390, 'height': 800}, locale='cs-CZ', has_touch=True, is_mobile=True, **kw)

def fresh(b, events=None, mode='greg', extra=None, ctx=None, site=False, clock=None):
    ctx = ctx or newctx(b)
    if site:
        ctx.route(SITE + '**', serve)
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('dialog', lambda d: (errs.append('DIALOG ' + d.message), d.dismiss()))
    if clock:
        pg.clock.install(time=clock)
    pg.goto(SITE if site else 'file://' + HTML)
    seed = {'onboarded': 'true', 'toured': 'true', 'xOffered': 'true', 'swipeHinted': 'true', 'mode2': json.dumps(mode)}
    if events is not None:
        seed['events'] = json.dumps(events)
    seed.update(extra or {})
    pg.evaluate("s => { localStorage.clear(); for (const [k, v] of Object.entries(s)) localStorage.setItem('k13.' + k, v); }", seed)
    pg.reload(); pg.wait_for_timeout(500)
    return ctx, pg, errs

def stored(pg, key='events'):
    raw = pg.evaluate("k => localStorage.getItem('k13.' + k)", key)
    return json.loads(raw) if raw else None

def open_event(pg, pick):
    """Otevře formulář existující události; pick je JS výraz vybírající prvek podle id nebo textu."""
    for sel in ('[data-mev]', '[data-ev]'):
        pg.evaluate("([sel, pick]) => { const c = [...document.querySelectorAll(sel)].find(c => (" + pick + ")(c)); c && c.click(); }", [sel, pick])
        pg.wait_for_timeout(500)
        if pg.query_selector('#evForm'):
            return True
    return False

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME)

    # ---------- 1. Rychlé zadání, dnešek pevně 21. 12. 2026 (pondělí) ----------
    ctx, pg, errs = fresh(b)
    Q = lambda text, now=9 * 60 + 39: pg.evaluate(
        "([t, n]) => { const r = quickParse(t, Date.UTC(2026, 11, 21), 'greg', { nowMin: n }); r.iso = new Date(r.date).toISOString().slice(0, 10); return r; }", [text, now])
    cases = [
        ('Zítra budík v 06:30', dict(iso='2026-12-22', time='06:30')),
        ('Schůzka zítra od 8 do 10 ráno', dict(time='08:00', end='10:00')),
        ('Odlet zítra ve 23:30 na 2 hodiny', dict(iso='2026-12-22', time='23:30', end='01:30', overnight=True)),
        ('Dovolená od 24. 12. do 27. 12.', dict(iso='2026-12-24', days=4, time='')),
        ('V pondělí v 16:00 zubař', dict(iso='2026-12-21', time='16:00')),
        ('Kafe ve 3', dict(time='15:00', end='16:00')),
        ('Porada od 3 do 5', dict(time='15:00', end='17:00')),
        ('Zubař ve 3:30 odpoledne', dict(time='15:30')),
        ('Směna od 22 do 2', dict(time='22:00', end='02:00', overnight=True)),
        ('Školení od 10 do 12 dopoledne', dict(time='10:00', end='12:00')),
        ('Hory od 24. do 27. prosince', dict(iso='2026-12-24', days=4)),
        ('Silvestr od 30. 12. do 2. 1.', dict(iso='2026-12-30', days=4)),
        ('Trénink příští pondělí', dict(iso='2026-12-28')),
        ('Tenis každé pondělí v 18:00', dict(iso='2026-12-21', repeat='weekly', time='18:00')),
    ]
    for text, exp in cases:
        r = Q(text)
        bad = {k: (r.get(k), v) for k, v in exp.items() if r.get(k) != v}
        check(f'rychlé zadání: {text}', not bad, '' if not bad else f'rozdíl {bad}')
    r = Q('Oslava 10. XIII')
    check('rychlé zadání: platné datum 13 × 28 projde', not r.get('bad'), str(r.get('bad')))
    r = Q('V pondělí v 16:00 zubař', now=17 * 60)
    check('rychlé zadání: pondělí 16:00, když už je 17:00 → příští týden', r['iso'] == '2026-12-28', r['iso'])
    for text in ['Zubař 31. 2. 2027 v 15:00', 'Porada 31. dubna', 'Sraz 29. XIII']:
        r = Q(text)
        check(f'neplatné datum se hlásí: {text}', r.get('bad'), f"bad={r.get('bad')!r} iso={r['iso']}")
    r = Q('Sraz od 24. 12. do 27. 12. v 10:00')
    check('více dní s časem vyžaduje potvrzení', r.get('issue') == 'rangeTime', str(r.get('issue')))
    pg.evaluate("openQuick('Zubař 31. 2. 2027 v 15:00')"); pg.wait_for_timeout(400)
    pg.click('#qForm button[type=submit]'); pg.wait_for_timeout(300)
    check('neplatné datum se neuloží', pg.query_selector('#qForm') is not None and not stored(pg), str(stored(pg)))
    check('hláška o neplatném datu je vidět', '31. 2. 2027' in pg.inner_text('#qPrev'))
    ctx.close()

    # ---------- 2. Opakování se při úpravě v jiném režimu nemění ----------
    occurs = lambda pg, e, d: pg.evaluate("([e, d]) => occursStart(e, Date.parse(d + 'T00:00:00Z'))", [e, d])
    for basis, viewmode, on, off in [('greg', 'ideal', '2027-01-04', '2027-01-05'), ('ideal', 'greg', '2027-01-05', '2027-01-04')]:
        series = dict(FIX['series'], weekBasis=basis, id='serie-' + basis)
        ctx, pg, errs = fresh(b, [series], mode=viewmode)
        ok = open_event(pg, f"c => c.dataset.mev === '{series['id']}' || c.dataset.ev === '{series['id']}'")
        if ok:
            pg.fill('[name=evtitle]', 'Plavání (upraveno)'); pg.click('#evForm button[type=submit]'); pg.wait_for_timeout(400)
        e = next(x for x in stored(pg) if x['id'] == series['id'])
        check(f'série ({basis}) upravená v režimu {viewmode}: formulář se otevřel a uložil', ok and e['title'] == 'Plavání (upraveno)')
        check(f'  … typ opakování zůstal ({basis})', e['repeat'] == 'weekly' and e.get('weekBasis') == basis, f"{e['repeat']} / {e.get('weekBasis')}")
        check(f'  … výskyt {on} zůstal, {off} nepřibyl', occurs(pg, e, on) and not occurs(pg, e, off))
        check('  … žádná chyba skriptu', not errs, str(errs)); ctx.close()
    ctx, pg, errs = fresh(b, [], mode='ideal')
    pg.evaluate("openQuick('Tenis každé pondělí v 18:00')"); pg.wait_for_timeout(400)
    pg.click('#qForm button[type=submit]'); pg.wait_for_timeout(400)
    e = (stored(pg) or [{}])[0]
    check('„každé pondělí“ zadané v Ideálním = skutečné pondělí', e.get('weekBasis') == 'greg' and occurs(pg, e, '2027-01-04'), str(e.get('weekBasis')))
    ctx.close()

    # ---------- 3. Ukládání a obnova ----------
    ctx, pg, errs = fresh(b, FIX['events'])
    before = stored(pg)
    pg.evaluate("""() => { const orig = Storage.prototype.setItem;
      Storage.prototype.setItem = function (k, v) { if (k === 'k13.events') throw new DOMException('full', 'QuotaExceededError'); return orig.call(this, k, v); }; }""")
    pg.click('#fab'); pg.wait_for_timeout(500); pg.fill('[name=evtitle]', 'Neuložitelná'); pg.click('#evForm button[type=submit]'); pg.wait_for_timeout(400)
    check('selhání zápisu: formulář zůstal otevřený s chybou', pg.query_selector('#evForm') is not None and 'nepovedlo' in pg.inner_text('#err'), pg.inner_text('#err') if pg.query_selector('#err') else '')
    check('selhání zápisu: uložená data beze změny', stored(pg) == before)
    check('selhání zápisu: v aplikaci se nic neobjevilo', not pg.evaluate("[...document.querySelectorAll('[data-mev], [data-ev]')].some(c => c.textContent.includes('Neuložitelná'))"))
    ctx.close()

    ctx, pg, errs = fresh(b, extra={'events': '[{"title": "Rozbitý'})
    keys = pg.evaluate("Object.keys(localStorage).filter(k => k.startsWith('k13.events.corrupt.'))")
    raw = pg.evaluate("k => localStorage.getItem(k)", keys[0]) if keys else None
    check('poškozená data se odložila stranou', raw == '[{"title": "Rozbitý', str(keys))
    pg.wait_for_timeout(900)
    check('uživatel dostal upozornění na poškozená data', 'nepodařilo přečíst' in pg.inner_text('body'))
    ctx.close()

    ctx, pg, errs = fresh(b, FIX['events'])
    before = stored(pg)
    pg.evaluate("openBackup()"); pg.wait_for_timeout(400)
    pg.fill('#bkIn', json.dumps(FIX['badBackup'])); pg.click('#bkRestore'); pg.wait_for_timeout(200)
    check('obnova: záloha s neexistujícím datem se odmítne celá', stored(pg) == before and 'nepodařilo' in pg.inner_text('#bkMsg2'), pg.inner_text('#bkMsg2'))
    pg.fill('#bkIn', json.dumps(FIX['backup'])); pg.click('#bkRestore'); pg.wait_for_timeout(200)
    msg = pg.inner_text('#bkMsg2')
    check('obnova: nejdřív náhled, nic se nepřepsalo', stored(pg) == before and 'Položek v záloze: 2' in msg, msg)
    pg.click('#bkRestore'); pg.wait_for_timeout(400)
    now = stored(pg) or []
    check('obnova: nahrazeno daty ze zálohy', [x['title'] for x in now] == ['Z obnovy 1', 'Z obnovy 2'], str([x['title'] for x in now]))
    check('obnova: nebezpečná barva a id se zahodily', now and now[0].get('color') == '' and '"' not in now[0]['id'], str(now[:1]))
    check('obnova: obnovily se i narozeniny', [x['name'] for x in stored(pg, 'bdays') or []] == ['Testovací osoba'])
    check('obnova: současný stav je odložený', bool(stored(pg, 'beforeRestore')))
    if pg.query_selector('#bkUndo:not([hidden])'):
        pg.click('#bkUndo'); pg.wait_for_timeout(1800)
    check('obnova: jde vrátit zpět', [x['title'] for x in stored(pg) or []] == [x['title'] for x in before])
    check('obnova: žádná chyba skriptu', not errs, str(errs)); ctx.close()

    # ---------- 4. Bezpečné vykreslování ----------
    evil = [{'id': 'x" onmouseover="alert(1)', 'title': '<img src=x onerror=alert(2)>', 'kind': 'event', 'date': '2026-12-22',
             'time': '10:00"><img src=x onerror=alert(3)>', 'end': '11:00', 'repeat': 'none', 'color': 'red" onclick="alert(4)'},
            {'id': 'ok1', 'title': 'Běžná událost', 'kind': 'event', 'date': '2026-12-23', 'time': '09:00', 'end': '10:00', 'repeat': 'none', 'color': '#3b6fd8', 'note': 'poznámka'}]
    ctx, pg, errs = fresh(b, evil)
    pg.evaluate("() => document.querySelectorAll('[data-mev]').forEach(c => c.dispatchEvent(new MouseEvent('mouseover', { bubbles: true })))"); pg.wait_for_timeout(300)
    injected = pg.evaluate("() => document.querySelectorAll('[onmouseover], [onclick], [onerror], img').length")
    check('podstrčená data: do stránky se nevložil žádný cizí prvek ani skript', injected == 0 and not any('DIALOG' in e for e in errs), f'{injected} {errs}')
    s = stored(pg)
    check('podstrčená data: nebezpečné id, barva a čas se opravily, nic se nesmazalo', len(s) == 2 and '"' not in s[0]['id'] and s[0]['color'] == '' and s[0]['time'] == '' and s[0]['title'] == evil[0]['title'], str(s[0]))
    check('běžná událost zůstala beze změny', s[1] == evil[1], str(s[1]))
    ctx.close()
    ctx, pg, errs = fresh(b, evil[1:], site=True)
    csp = pg.evaluate("() => document.querySelector('meta[http-equiv=\"Content-Security-Policy\"]')?.content || ''")
    check('na github.io platí bezpečnostní pravidla prohlížeče (CSP)', "object-src 'none'" in csp, csp[:60])
    check('s CSP aplikace funguje a ukáže události', pg.evaluate("() => !!document.querySelector('[data-mev=\"ok1\"]')") and not errs, str(errs))
    ctx.close()

    # ---------- 5. Dvě okna ----------
    base = [dict(FIX['events'][0], id='a1')]
    ctx, pa, errs = fresh(b, base)
    pb = ctx.new_page(); pb.goto('file://' + HTML); pb.wait_for_timeout(500)
    open_event(pa, "c => c.dataset.mev === 'a1' || c.dataset.ev === 'a1'")
    pb.evaluate("openQuick('Oběd zítra ve 12:00')"); pb.wait_for_timeout(300); pb.click('#qForm button[type=submit]'); pb.wait_for_timeout(400)
    pa.fill('[name=evtitle]', 'Porada (okno A)'); pa.click('#evForm button[type=submit]'); pa.wait_for_timeout(400)
    titles = sorted(x['title'] for x in stored(pa))
    check('dvě okna: úprava v A nesmaže, co přidalo B', titles == ['Oběd', 'Porada (okno A)'], str(titles))
    open_event(pa, "c => c.textContent.includes('Porada')")
    pb.evaluate("() => localStorage.setItem('k13.events', JSON.stringify(JSON.parse(localStorage.getItem('k13.events')).filter(e => e.id !== 'a1')))"); pa.wait_for_timeout(300)
    pa.evaluate("() => document.getElementById('del')?.click()"); pa.wait_for_timeout(300)
    check('dvě okna: smazání už smazané události nesmaže nic jiného', [x['title'] for x in stored(pa)] == ['Oběd'], str(stored(pa)))
    check('dvě okna: žádná chyba skriptu', not errs, str(errs)); ctx.close()

    # ---------- 6. Připomenutí mnoho týdnů předem ----------
    far = dict(FIX['events'][0], id='r1', title='Vízum', date='2027-03-01', remind=8 * 10080)
    ctx, pg, errs = fresh(b, [far], ctx=newctx(b, timezone_id='Europe/Prague'), clock='2027-01-04T10:01:00+01:00')
    pg.evaluate("checkReminders()"); pg.wait_for_timeout(200)
    check('připomenutí 8 týdnů předem se ukáže', 'Vízum' in pg.inner_text('#toast'), pg.inner_text('#toast')[:80])
    ctx.close()

    # ---------- 7. Popisky data, menu, Zpět ----------
    ctx, pg, errs = fresh(b, mode='ideal')
    pg.evaluate("openQuick('Schůzka 21. 12. 2026 v 10:00')"); pg.wait_for_timeout(400)
    prev = pg.inner_text('#qPrev')
    check('Ideální, rychlé zadání: vidět režim i plný běžný den', 'Ideální:' in prev and 'běžně pondělí 21. prosince 2026' in prev, prev.replace('\n', ' | ')[:160])
    pg.click('#qMore'); pg.wait_for_timeout(500)
    check('Ideální, formulář: vidět režim i plný běžný den', 'běžně pondělí 21. prosince 2026' in pg.inner_text('#when'), pg.inner_text('#when'))
    ctx.close()
    ctx, pg, errs = fresh(b)
    pg.evaluate("() => document.querySelector('[data-act=\"menu\"]').click()"); pg.wait_for_timeout(500)
    check('menu: místo „Nepřihlášeno“ je vidět, kde data jsou', 'jen v tomto zařízení' in pg.inner_text('.profile'), pg.inner_text('.profile'))
    pg.click('.profile'); pg.wait_for_timeout(500)
    check('menu: ťuknutí otevře zálohu', pg.query_selector('#bkOut') is not None)
    ctx.close()
    ctx, pg, errs = fresh(b)
    pg.click('#fab'); pg.wait_for_timeout(500); pg.fill('[name=evtitle]', 'Rozepsaná')
    pg.go_back(); pg.wait_for_timeout(500)
    check('Zpět: rozepsaný formulář se napoprvé nezavře a upozorní', pg.query_selector('#sheet.open #evForm') is not None and 'otevřenou' in pg.inner_text('#toast'))
    pg.go_back(); pg.wait_for_timeout(500)
    check('Zpět podruhé formulář zavře', pg.query_selector('#sheet.open') is None)
    pg.click('#fab'); pg.wait_for_timeout(500); pg.go_back(); pg.wait_for_timeout(500)
    check('Zpět: prázdný formulář se zavře hned', pg.query_selector('#sheet.open') is None)
    check('Zpět: žádná chyba skriptu', not errs, str(errs)); ctx.close()

    # ---------- 8. Převod 13 × 28 tam a zpět, roky 1900–2299 ----------
    ctx, pg, errs = fresh(b)
    src = open(HTML, encoding='utf-8').read()
    core = src[src.index('const DAY = 86400000;'):src.index('// =============== Texty')]
    bad = pg.evaluate("core => new Function(core + `; let bad = 0; for (let t = Date.UTC(1900, 0, 1); t < Date.UTC(2300, 0, 1); t += 864e5) { const a = to13(t); const back = a.out ? from13(a.year, 0, 0, a.out) : from13(a.year, a.month, a.day); if (back !== t) bad++; } return bad;`)()", core)
    check('převod 13 × 28 tam a zpět bez odchylky (146 097 dní)', bad == 0, f'odchylek {bad}')
    ctx.close()
    b.close()

ok = sum(1 for r in results if r[1])
for name, passed, detail in results:
    print(('PROŠLO  ' if passed else 'SELHALO ') + name + ('' if passed or not detail else f'  →  {detail}'))
print(f'\n{ok}/{len(results)} prošlo')
sys.exit(0 if ok == len(results) else 1)
