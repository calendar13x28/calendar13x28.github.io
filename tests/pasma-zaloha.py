# Časová pásma, obnova z Google Kalendáře a převzetí změn z Google (napodobený Google, žádný skutečný účet ani síť).
# Spuštění: python3 tests/pasma-zaloha.py [cesta k index.html]
import json, os, sys, re, mimetypes
from urllib.parse import urlparse, unquote
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'index.html'))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
CHROME = os.environ.get('CHROME', '/usr/bin/google-chrome')
SITE = 'https://calendar13x28.github.io/'
results = []
check = lambda n, ok, d='': results.append((n, bool(ok), d))

FAKE_GIS = """window.__popups = 0; window.google = { accounts: { oauth2: {
  initTokenClient: o => ({ requestAccessToken: () => { window.__popups++; setTimeout(() => o.callback({ access_token: 'tok-test', expires_in: 3600, scope: o.scope }), 30); } }),
  initCodeClient: o => ({ requestCode: () => { window.__popups++; setTimeout(() => o.callback({ code: 'code-1' }), 30); } }),
  hasGrantedAllScopes: () => true, revoke: (t, cb) => cb && cb() } } };"""

st = {'cals': {'primary@x': {'summary': 'Roman', 'primary': True, 'accessRole': 'owner'}}, 'events': {'primary@x': {}}, 'log': [], 'n': 0}
def stamp():
    st['n'] += 1; return f'2026-12-30T12:00:{st["n"] % 60:02d}.{st["n"]:03d}Z'

def api(route):
    req = route.request; u = urlparse(req.url); path = unquote(u.path[len('/calendar/v3'):]); m = req.method
    if req.headers.get('authorization') != 'Bearer tok-test': return route.fulfill(status=401, json={'error': {'message': 'no auth'}})
    body = json.loads(req.post_data) if req.post_data else None
    st['log'].append((m, path, u.query))
    if path == '/users/me/calendarList':
        return route.fulfill(json={'items': [{'id': k, 'summary': v['summary'], 'description': v.get('description', ''), 'primary': v.get('primary', False), 'accessRole': v.get('accessRole', 'owner')} for k, v in st['cals'].items()]})
    if path == '/calendars' and m == 'POST':
        cid = f'own{len(st["cals"])}@x'; st['cals'][cid] = {'summary': body['summary'], 'description': body.get('description', '')}; st['events'][cid] = {}
        return route.fulfill(json={'id': cid, 'summary': body['summary']})
    mm = re.match(r'^/calendars/([^/]+)(?:/events(?:/([^/]+))?)?$', path)
    if not mm or mm.group(1) not in st['cals']: return route.fulfill(status=404, json={'error': {'message': 'nf'}})
    cal, eid = mm.group(1), mm.group(2); evs = st['events'][cal]
    if '/events' not in path: return route.fulfill(json={'id': cal})
    if m == 'GET' and not eid:
        items = list(evs.values())
        if 'showDeleted=true' not in u.query: items = [e for e in items if e.get('status') != 'cancelled']
        return route.fulfill(json={'items': items})
    if m == 'PUT':
        if eid not in evs: return route.fulfill(status=404, json={'error': {'message': 'nf'}})
        evs[eid] = {**body, 'id': eid, 'updated': stamp()}; return route.fulfill(json=evs[eid])
    if m == 'POST':
        evs[body['id']] = {**body, 'updated': stamp()}; return route.fulfill(json=evs[body['id']])
    if m == 'DELETE':
        if eid not in evs or evs[eid].get('status') == 'cancelled': return route.fulfill(status=410, json={'error': {'message': 'gone'}})
        evs[eid] = {'id': eid, 'status': 'cancelled', 'updated': stamp()}; return route.fulfill(status=204, body='')
    route.fulfill(status=400, json={'error': {'message': 'x'}})

def server(route):
    req = route.request
    if req.method == 'OPTIONS': return route.fulfill(status=204, headers={'Access-Control-Allow-Origin': SITE[:-1], 'Access-Control-Allow-Headers': 'Content-Type', 'Access-Control-Allow-Methods': 'POST'})
    b = json.loads(req.post_data or '{}'); h = {'Access-Control-Allow-Origin': SITE[:-1]}
    scope = 'https://www.googleapis.com/auth/calendar.readonly https://www.googleapis.com/auth/calendar.app.created'
    if b.get('action') in ('exchange', 'refresh'): return route.fulfill(json={'access_token': 'tok-test', 'expires_in': 3600, 'scope': scope, 'blob': 'sealed-1'}, headers=h)
    route.fulfill(json={'ok': True}, headers=h)

def serve(route):
    path = route.request.url[len(SITE):].split('?')[0].split('#')[0] or 'index.html'
    f = HTML if path == 'index.html' else os.path.join(ROOT, path)
    if not os.path.isfile(f): return route.fulfill(status=404, body='nf')
    route.fulfill(status=200, body=open(f, 'rb').read(), headers={'content-type': mimetypes.guess_type(f)[0] or 'application/octet-stream'})

BASE = {'onboarded': 'true', 'toured': 'true', 'xOffered': 'true', 'swipeHinted': 'true', 'mode2': '"greg"'}
def ev(id, title, date, time='', end='', **kw):
    return {'id': id, 'title': title, 'kind': 'event', 'date': date, 'time': time, 'end': end, 'repeat': 'none', 'days': 1, 'remind': '', 'color': '', 'note': '', 'done': False, 'doneDates': [], **kw}

def page(b, tz, clock, ls=None, keep=False):
    ctx = b.new_context(viewport={'width': 390, 'height': 800}, locale='cs-CZ', timezone_id=tz, has_touch=True, is_mobile=True)
    ctx.route(SITE + '**', serve)
    ctx.route('https://accounts.google.com/gsi/client', lambda r: r.fulfill(body=FAKE_GIS, content_type='text/javascript'))
    ctx.route('https://www.googleapis.com/calendar/v3/**', api)
    ctx.route('https://kalendar13x28-sync.vercel.app/**', server)
    pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e))); pg.errs = errs
    pg.clock.install(time=clock); pg.goto(SITE)
    pg.evaluate("d => { localStorage.clear(); for (const [k, v] of Object.entries(d)) localStorage.setItem('k13.' + k, v); }", {**BASE, **(ls or {})})
    pg.reload(); pg.wait_for_timeout(600)
    return pg

def day_items(pg, d):  # časy událostí v denním zobrazení dne d
    pg.evaluate("d => { localStorage.setItem('k13.view', JSON.stringify('day')); localStorage.setItem('k13.pos', JSON.stringify({ at: Date.now(), selected: Date.parse(d + 'T00:00:00Z') })); }", d)
    pg.reload(); pg.wait_for_timeout(500)
    return pg.evaluate("() => [...document.querySelectorAll('#hours .ev')].map(e => e.querySelector('.tt').textContent + ' ' + e.querySelector('small').textContent)")

def stored(pg): return {e['id']: e for e in json.loads(pg.evaluate("localStorage.getItem('k13.events')"))}
def sync_now(pg, wait=2500):
    pg.evaluate("openGoogle()"); pg.wait_for_timeout(300); pg.click('#gSyncB'); pg.wait_for_timeout(wait)
def toast_text(pg): return pg.evaluate("() => document.getElementById('toast').classList.contains('open') ? document.getElementById('toast').textContent : ''")

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME)

    # ---------- A) časová pásma ----------
    bali = page(b, 'Asia/Makassar', '2026-12-30T20:00:00+08:00', {'events': json.dumps([ev('old', 'Stará bez pásma', '2026-12-31', '07:00', '08:00')])})
    bali.evaluate("openEvent({ date: '2026-12-31', time: '07:00', end: '08:00' })"); bali.wait_for_timeout(400)
    sel = bali.evaluate("() => document.querySelector('[name=tz]').value")
    check('nová událost dostane pásmo, kde jsi (Bali)', sel == 'Asia/Makassar', sel)
    vis = bali.evaluate("() => !document.getElementById('tzRow').hidden && document.getElementById('tzHere').hidden")
    check('řádek s pásmem je vidět, přepočet „u tebe“ ne (stejné pásmo)', vis)
    bali.fill('[name=evtitle]', 'Vstávání a loď'); bali.click('#evForm button[type=submit]'); bali.wait_for_timeout(500)
    s1 = stored(bali); new = [e for e in s1.values() if e['title'] == 'Vstávání a loď'][0]
    check('událost se uložila s pásmem Asia/Makassar', new.get('tz') == 'Asia/Makassar' and new['time'] == '07:00', str(new))
    bali.evaluate("openEvent({ date: '2026-12-31', time: '09:00', end: '10:00' })"); bali.wait_for_timeout(400)
    bali.fill('[name=evtitle]', 'Schůzka v Praze'); bali.select_option('[name=tz]', 'Europe/Prague'); bali.wait_for_timeout(200)
    here = bali.inner_text('#tzHere')
    check('při volbě jiného pásma ukáže, kolik to bude u tebe', 'U tebe (Bali): 16:00–17:00' in here, here)
    bali.click('#evForm button[type=submit]'); bali.wait_for_timeout(500)
    bali.evaluate("openEvent({ date: '2027-01-01', time: '03:00', end: '04:00' })"); bali.wait_for_timeout(400)
    bali.fill('[name=evtitle]', 'Ranní let'); bali.click('#evForm button[type=submit]'); bali.wait_for_timeout(500)
    items = day_items(bali, '2026-12-31')
    check('na Bali: vlastní i stará událost v 7:00, pražská schůzka v 16:00', sorted(items) == sorted(['Vstávání a loď 07:00–08:00', 'Stará bez pásma 07:00–08:00', 'Schůzka v Praze 16:00–17:00']), str(items))
    data = bali.evaluate("() => Object.fromEntries(Object.keys(localStorage).filter(k => k.startsWith('k13.')).map(k => [k.slice(4), localStorage.getItem(k)]))")
    errsA = list(bali.errs); bali.context.close()

    praha = page(b, 'Europe/Prague', '2026-12-30T21:00:00+01:00', {k: v for k, v in data.items() if k not in ('view', 'pos')})
    praha.wait_for_timeout(1200); t = toast_text(praha)
    check('po přesunu do jiného pásma upozorní jako Google', 'jiném časovém pásmu (Praha)' in t, t)
    items = day_items(praha, '2026-12-31')
    check('v Praze: bali událost ve 0:00, stará pořád v 7:00, schůzka v 9:00', sorted(items) == sorted(['Vstávání a loď 00:00–01:00', 'Stará bez pásma 07:00–08:00', 'Schůzka v Praze 09:00–10:00', 'Ranní let 20:00–21:00']), str(items))
    items1 = day_items(praha, '2027-01-01')
    check('událost, která se posune na jiný den, se neukáže dvakrát', not any('Ranní let' in x for x in items1), str(items1))
    rid = [k for k, e in stored(praha).items() if e['title'] == 'Ranní let'][0]
    praha.evaluate("id => { const el = [...document.querySelectorAll('[data-ev]')].find(x => x.dataset.ev === id); }", rid)
    praha.evaluate("openEvent(null, JSON.parse(localStorage.getItem('k13.events')).find(e => e.title === 'Ranní let'))"); praha.wait_for_timeout(400)
    f = praha.evaluate("() => [document.querySelector('[name=time]').value, document.querySelector('[name=tz]').value, document.getElementById('tzHere').textContent]")
    check('formulář ukáže čas v pásmu události a přepočet u tebe i s datem', f[0] == '03:00' and f[1] == 'Asia/Makassar' and '20:00–21:00' in f[2] and '31.' in f[2], str(f))
    praha.evaluate("closeSheet()"); praha.wait_for_timeout(300)
    praha.evaluate("() => { localStorage.setItem('k13.tzPref', JSON.stringify('Asia/Makassar')); }"); items = day_items(praha, '2026-12-31')
    check('pevné pásmo kalendáře (Bali) ukáže časy podle Bali', 'Vstávání a loď 07:00–08:00' in items and 'Schůzka v Praze 16:00–17:00' in items, str(items))
    praha.evaluate("() => localStorage.removeItem('k13.tzPref')")
    ics = praha.evaluate("() => buildIcs(JSON.parse(localStorage.getItem('k13.events')).filter(e => e.title === 'Vstávání a loď'), [], Date.UTC(2026, 11, 30), '20261230T000000Z').text")
    check('export .ics posílá událost s pásmem v UTC', 'DTSTART:20261230T230000Z' in ics, ics[:400])
    pa = praha.evaluate("() => [...document.querySelectorAll('#drawer')].length")
    praha.evaluate("openEvent({ date: '2027-01-05', time: '10:00', end: '11:00', kind: 'task' })"); praha.wait_for_timeout(300)
    check('u úkolu se pásmo nenabízí', praha.evaluate("() => document.getElementById('tzRow').hidden"))
    praha.evaluate("closeSheet()"); praha.wait_for_timeout(300)

    # připomínka podle skutečného okamžiku: bali 7:00 s připomenutím 10 min = 23:50 v Praze
    praha.evaluate("() => { const ev = JSON.parse(localStorage.getItem('k13.events')); ev.find(e => e.title === 'Vstávání a loď').remind = 10; localStorage.setItem('k13.events', JSON.stringify(ev)); }")
    praha.reload(); praha.wait_for_timeout(500)
    praha.clock.fast_forward('02:51:00'); praha.wait_for_timeout(1500)
    praha.evaluate("checkReminders()"); praha.wait_for_timeout(200)
    t = toast_text(praha)
    check('připomínka přijde ve správný okamžik (23:50 v Praze) s místním časem', 'Vstávání a loď' in t and '00:00' in t, t)
    errsA += praha.errs; praha.context.close()

    # ---------- B) obnova z Google na novém telefonu ----------
    mine = [ev('m1', 'Plavání (ideální týden)', '2027-01-04', '18:00', '19:00', repeat='weekly', weekBasis='ideal', remind=30, note='bazén', tz='Europe/Prague'),
            ev('m2', 'Odlet', '2027-01-07', '23:30', '01:30', color='#3b6fd8'),
            ev('m3', 'Výplata (13 × 28)', '2027-01-16', repeat='monthly'),
            ev('m4', 'Úkol', '2027-01-04', kind='task')]
    a = page(b, 'Europe/Prague', '2027-01-03T10:00:00+01:00', {'events': json.dumps(mine)})
    a.evaluate("openGoogle()"); a.wait_for_timeout(300); a.click('#gOnB'); a.wait_for_timeout(2500)
    own_id = [k for k, v in st['cals'].items() if v['summary'] == 'Kalendář 13 × 28']
    check('telefon A založil kalendář Kalendář 13 × 28', len(own_id) == 1, str(st['cals']))
    own_id = own_id[0]; own = st['events'][own_id]
    sw = next(e for e in own.values() if e['summary'].startswith('Plavání'))
    priv = sw['extendedProperties']['private']
    check('událost v Google nese úplnou kopii dat aplikace', priv.get('k13') == 'm1' and int(priv.get('k13n', 0)) >= 1 and '"weekBasis":"ideal"' in ''.join(priv.get(f'k13d{i}', '') for i in range(int(priv['k13n']))), str(priv)[:200])
    check('pásmo události jde do Googlu', sw['start'].get('timeZone') == 'Europe/Prague')
    errsB = list(a.errs)

    n_cals = len(st['cals']); posts = sum(1 for x in st['log'] if x[0] == 'POST' and x[1] == '/calendars')
    nb = page(b, 'Europe/Prague', '2027-01-03T11:00:00+01:00', {})
    nb.evaluate("openGoogle()"); nb.wait_for_timeout(300); nb.click('#gOnB'); nb.wait_for_timeout(3000)
    check('nový telefon nezaložil druhý kalendář, našel ten stávající', len(st['cals']) == n_cals and sum(1 for x in st['log'] if x[0] == 'POST' and x[1] == '/calendars') == posts, str(st['cals'].keys()))
    s2 = stored(nb)
    check('nový telefon obnovil 3 události z Google (úkol se neposílá)', sorted(s2) == ['m1', 'm2', 'm3'], str(sorted(s2)))
    check('obnovená data jsou úplná (opakování 13 × 28, pásmo, poznámka, barva)', s2.get('m1', {}).get('weekBasis') == 'ideal' and s2['m1'].get('tz') == 'Europe/Prague' and s2['m1'].get('note') == 'bazén' and s2['m1'].get('remind') == 30 and s2.get('m2', {}).get('color') == '#3b6fd8' and s2.get('m3', {}).get('repeat') == 'monthly', json.dumps(s2.get('m1')))
    nb.evaluate("closeSheet()"); nb.wait_for_timeout(200)
    t = toast_text(nb)
    check('oznámí, kolik se obnovilo', 'obnovily 3 události' in t, t)
    errsB += nb.errs; nb.context.close()

    # ---------- C) změny a smazání v Google se promítnou do aplikace ----------
    a.evaluate("closeSheet()"); a.wait_for_timeout(200)
    sync_now(a)  # po obnově na druhém telefonu se nic nemá rozbít
    gid2 = next(k for k, e in own.items() if e.get('summary') == 'Odlet')
    own[gid2] = {**own[gid2], 'summary': 'Odlet z Prahy', 'start': {'dateTime': '2027-01-08T06:15:00+01:00', 'timeZone': 'Europe/Prague'}, 'end': {'dateTime': '2027-01-08T08:00:00+01:00', 'timeZone': 'Europe/Prague'}, 'updated': stamp()}
    sync_now(a)
    e2 = stored(a)['m2']
    check('změna názvu, dne a času v Google se převzala do aplikace', e2['title'] == 'Odlet z Prahy' and e2['date'] == '2027-01-08' and e2['time'] == '06:15' and e2['end'] == '08:00', json.dumps(e2))
    check('převzatá událost zůstala bez pásma („stejný čas všude“), barva zůstala', 'tz' not in e2 and e2.get('color') == '#3b6fd8', json.dumps(e2))
    a.evaluate("closeSheet()"); a.wait_for_timeout(200); t = toast_text(a)
    check('aplikace oznámí převzetí změn', 'převzaté' in t, t)
    n0 = len(st['log']); sync_now(a)
    w = [x for x in st['log'][n0:] if x[0] in ('PUT', 'POST', 'DELETE')]
    check('po převzetí se nic dalšího zbytečně nepřepisuje', not w, str(w[:3]))

    # konflikt: změněno v Google i v aplikaci → platí aplikace
    own[gid2] = {**own[gid2], 'summary': 'Z Googlu', 'updated': stamp()}
    pb = a.context.new_page(); pb.goto(SITE); pb.wait_for_timeout(600)
    pb.evaluate("() => { const ev = JSON.parse(localStorage.getItem('k13.events')); ev.find(x => x.id === 'm2').title = 'Z aplikace'; localStorage.setItem('k13.events', JSON.stringify(ev)); }"); pb.close()
    a.wait_for_timeout(400); sync_now(a)
    check('při souběžné změně vyhraje aplikace a Google se srovná', stored(a)['m2']['title'] == 'Z aplikace' and own[gid2]['summary'] == 'Z aplikace', own[gid2]['summary'])

    # smazání v Google → zmizí i v aplikaci, jde vrátit
    gid3 = next(k for k, e in own.items() if e.get('summary') == 'Výplata (13 × 28)')
    own[gid3] = {'id': gid3, 'status': 'cancelled', 'updated': stamp()}
    sync_now(a); a.evaluate("closeSheet()"); a.wait_for_timeout(200)
    t = toast_text(a)
    check('událost smazaná v Google zmizela i v aplikaci', 'm3' not in stored(a), str(sorted(stored(a))))
    check('aplikace to oznámí a nabídne Vrátit', 'smazaná v Google' in t and 'Vrátit' in t, t)
    a.click('#toastAct'); a.wait_for_timeout(6000)
    check('Vrátit událost obnoví v aplikaci i v Google', 'm3' in stored(a) and own[gid3].get('status') == 'confirmed', json.dumps(own[gid3])[:150])

    # smazání v aplikaci → neobnoví se zpět z Google
    pb = a.context.new_page(); pb.goto(SITE); pb.wait_for_timeout(600)
    pb.evaluate("() => { const ev = JSON.parse(localStorage.getItem('k13.events')); localStorage.setItem('k13.events', JSON.stringify(ev.filter(x => x.id !== 'm1'))); }"); pb.close()
    a.wait_for_timeout(400); sync_now(a)
    gid1 = 'k13' + 'm1'.encode().hex()
    check('smazání v aplikaci se neobnoví z Google a smaže se i tam', 'm1' not in stored(a) and own[gid1].get('status') == 'cancelled', own[gid1].get('status'))
    errsB += a.errs
    check('žádná chyba skriptu', not errsA and not errsB, str(errsA + errsB))
    b.close()

ok = sum(1 for r in results if r[1])
for name, passed, detail in results:
    print(('PROŠLO  ' if passed else 'SELHALO ') + name + ('' if passed or not detail else f'  →  {detail}'))
print(f'\n{ok}/{len(results)} prošlo')
sys.exit(0 if ok == len(results) else 1)
