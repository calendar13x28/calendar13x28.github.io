# Test synchronizace s Google Kalendářem proti napodobenému Googlu (žádný skutečný účet ani síť).
# Spuštění: python3 tests/google-sync.py [cesta k index.html]
import json, os, sys, re, mimetypes
from urllib.parse import urlparse, parse_qs, unquote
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

# napodobený Google Calendar API
srv = {'refresh': 0, 'dead': False}
state = {'cals': {'primary@x': {'summary': 'Roman', 'primary': True, 'backgroundColor': '#9fe1e7'}, 'prace@x': {'summary': 'Práce', 'backgroundColor': '#f83a22'}},
         'events': {'primary@x': {}, 'prace@x': {}}, 'log': [], 'bad_rule': False}
state['events']['primary@x']['abc'] = {'id': 'abc', 'status': 'confirmed', 'summary': 'Zubař z Googlu', 'htmlLink': 'https://www.google.com/calendar/event?eid=abc',
    'start': {'dateTime': '2027-01-05T10:00:00+01:00'}, 'end': {'dateTime': '2027-01-05T11:00:00+01:00'}}
state['events']['primary@x']['ad1'] = {'id': 'ad1', 'status': 'confirmed', 'summary': 'Hory', 'start': {'date': '2027-01-08'}, 'end': {'date': '2027-01-11'}}
state['events']['prace@x']['w1'] = {'id': 'w1', 'status': 'confirmed', 'summary': 'Porada v práci', 'start': {'dateTime': '2027-01-06T09:00:00+01:00'}, 'end': {'dateTime': '2027-01-06T10:00:00+01:00'}}

def api(route):
    req = route.request; u = urlparse(req.url); path = unquote(u.path[len('/calendar/v3'):]); m = req.method
    if req.headers.get('authorization') != 'Bearer tok-test':
        return route.fulfill(status=401, json={'error': {'message': 'no auth'}})
    body = json.loads(req.post_data) if req.post_data else None
    state['log'].append((m, path, body))
    if path == '/users/me/calendarList':
        return route.fulfill(json={'items': [{'id': k, 'summary': v['summary'], 'primary': v.get('primary', False), 'backgroundColor': v.get('backgroundColor')} for k, v in state['cals'].items()]})
    if path == '/calendars' and m == 'POST':
        state['cals']['own@x'] = {'summary': body['summary']}; state['events']['own@x'] = {}
        return route.fulfill(json={'id': 'own@x', 'summary': body['summary']})
    mm = re.match(r'^/calendars/([^/]+)(?:/events(?:/([^/]+))?)?$', path)
    if not mm: return route.fulfill(status=404, json={'error': {'message': 'nf'}})
    cal, eid = mm.group(1), mm.group(2)
    if cal not in state['cals']: return route.fulfill(status=404, json={'error': {'message': 'nf'}})
    evs = state['events'][cal]
    if '/events' not in path: return route.fulfill(json={'id': cal})
    if m == 'GET' and not eid: return route.fulfill(json={'items': list(evs.values())})
    if body and state['bad_rule'] and any('BYYEARDAY' in r for r in body.get('recurrence') or []):
        return route.fulfill(status=400, json={'error': {'message': 'Invalid recurrence rule.'}})
    if m == 'PUT':
        if eid not in evs: return route.fulfill(status=404, json={'error': {'message': 'nf'}})
        evs[eid] = {**body, 'id': eid}; return route.fulfill(json=evs[eid])
    if m == 'POST':
        evs[body['id']] = body; return route.fulfill(json=body)
    if m == 'DELETE':
        evs.pop(eid, None); return route.fulfill(status=204, body='')
    route.fulfill(status=400, json={'error': {'message': 'x'}})

def server(route):  # napodobený server na Vercelu
    req = route.request
    if req.method == 'OPTIONS': return route.fulfill(status=204, headers={'Access-Control-Allow-Origin': SITE[:-1], 'Access-Control-Allow-Headers': 'Content-Type', 'Access-Control-Allow-Methods': 'POST'})
    b = json.loads(req.post_data or '{}'); h = {'Access-Control-Allow-Origin': SITE[:-1]}
    scope = 'https://www.googleapis.com/auth/calendar.readonly https://www.googleapis.com/auth/calendar.app.created'
    if b.get('action') == 'exchange': return route.fulfill(json={'access_token': 'tok-test', 'expires_in': 3600, 'scope': scope, 'blob': 'sealed-1'}, headers=h)
    if b.get('action') == 'refresh':
        if srv['dead'] or b.get('blob') != 'sealed-1': return route.fulfill(status=401, json={'error': 'invalid_grant'}, headers=h)
        srv['refresh'] += 1; return route.fulfill(json={'access_token': 'tok-test', 'expires_in': 3600, 'scope': scope}, headers=h)
    route.fulfill(json={'ok': True}, headers=h)

def serve(route):
    path = route.request.url[len(SITE):].split('?')[0].split('#')[0] or 'index.html'
    f = HTML if path == 'index.html' else os.path.join(ROOT, path)
    if not os.path.isfile(f): return route.fulfill(status=404, body='nf')
    route.fulfill(status=200, body=open(f, 'rb').read(), headers={'content-type': mimetypes.guess_type(f)[0] or 'application/octet-stream'})

def sync_now(pg):
    pg.evaluate("openGoogle()"); pg.wait_for_timeout(300); pg.click('#gSyncB')

mine = [
    {'id': 'm1', 'title': 'Plavání (ideální týden)', 'kind': 'event', 'date': '2027-01-04', 'time': '18:00', 'end': '19:00', 'repeat': 'weekly', 'weekBasis': 'ideal', 'days': 1, 'remind': 30, 'color': '', 'note': '', 'done': False, 'doneDates': []},
    {'id': 'm2', 'title': 'Odlet', 'kind': 'event', 'date': '2027-01-07', 'time': '23:30', 'end': '01:30', 'repeat': 'none', 'days': 1, 'remind': '', 'color': '', 'note': 'gate B', 'done': False, 'doneDates': []},
    {'id': 'm3', 'title': 'Výplata (13 × 28 měsíc)', 'kind': 'event', 'date': '2027-01-16', 'time': '', 'end': '', 'repeat': 'monthly', 'days': 1, 'remind': '', 'color': '', 'note': '', 'done': False, 'doneDates': []},
    {'id': 'm4', 'title': 'Úkol se neposílá', 'kind': 'task', 'date': '2027-01-04', 'time': '', 'end': '', 'repeat': 'none', 'days': 1, 'remind': '', 'color': '', 'note': '', 'done': False, 'doneDates': []},
]

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME)
    ctx = b.new_context(viewport={'width': 390, 'height': 800}, locale='cs-CZ', timezone_id='Europe/Prague', has_touch=True, is_mobile=True)
    ctx.route(SITE + '**', serve)
    ctx.route('https://accounts.google.com/gsi/client', lambda r: r.fulfill(body=FAKE_GIS, content_type='text/javascript'))
    ctx.route('https://www.googleapis.com/calendar/v3/**', api)
    ctx.route('https://kalendar13x28-sync.vercel.app/**', server)
    pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.clock.install(time='2027-01-03T10:00:00+01:00')
    pg.goto(SITE)
    pg.evaluate("e => { localStorage.clear(); for (const [k, v] of Object.entries({ onboarded: 'true', toured: 'true', xOffered: 'true', swipeHinted: 'true', mode2: '\"greg\"', events: JSON.stringify(e) })) localStorage.setItem('k13.' + k, v); }", mine)
    pg.reload(); pg.wait_for_timeout(500)

    # 1) převod opakování 13 × 28 na BYYEARDAY odpovídá výpočtu aplikace (3 roky, každý den)
    bad = pg.evaluate("""() => { let bad = 0; const reps = [['weekly','ideal'], ['monthly'], ['yearly']];
      for (const [rep, wb] of reps) for (const d0 of ['2027-01-04', '2027-03-17', '2027-12-30', '2028-06-01']) {
        const e = { date: d0, repeat: rep, weekBasis: wb, kind: 'event' }; const r = gRule(e); if (!r || !r[0]) continue;
        const days = r[0].split('BYYEARDAY=')[1].split(',').map(Number), s = Date.parse(d0 + 'T00:00:00Z'), DAY = 864e5;
        for (let t = s; t < s + 3 * 366 * DAY; t += DAY) { const y = new Date(t).getUTCFullYear(), yd = Math.round((t - Date.UTC(y, 0, 1)) / DAY) + 1;
          if (occursStart(e, t) !== days.includes(yd)) bad++; } }
      return bad; }""")
    check('opakování 13 × 28 převedené pro Google sedí den po dni (3 roky)', bad == 0, f'odchylek {bad}')

    # 2) připojení a první synchronizace
    pg.evaluate("openGoogle()"); pg.wait_for_timeout(300)
    pg.click('#gOnB'); pg.wait_for_timeout(2500)
    st = pg.inner_text('#gStat') if pg.query_selector('#gStat') else ''
    check('po připojení proběhla synchronizace', 'Naposledy' in st, st)
    shown = pg.evaluate("() => events.filter(e => e.g).map(e => [e.title, e.date, e.time, e.end, e.days])") if False else pg.evaluate("() => JSON.parse(localStorage.getItem('k13.gcache')).items.map(e => [e.title, e.date, e.time, e.end, e.days])")
    check('z Googlu se načetl jen hlavní kalendář (výchozí)', sorted(x[0] for x in shown) == ['Hory', 'Zubař z Googlu'], str(shown))
    check('čas z Googlu převedený na místní čas', ['Zubař z Googlu', '2027-01-05', '10:00', '11:00', 1] in shown, str(shown))
    check('celodenní událost přes víc dní', ['Hory', '2027-01-08', '', '', 3] in shown, str(shown))
    stored_ev = json.loads(pg.evaluate("localStorage.getItem('k13.events')"))
    check('události z Googlu se neukládají mezi vlastní data', all(not e.get('g') for e in stored_ev) and len(stored_ev) == 4)
    own = state['events'].get('own@x', {})
    check('vytvořil se samostatný kalendář „Kalendář 13 × 28“', state['cals'].get('own@x', {}).get('summary') == 'Kalendář 13 × 28')
    check('do Googlu odešly 3 události, úkol ne', len(own) == 3, str(list(own)))
    by = {e['summary']: e for e in own.values()}
    sw = by.get('Plavání (ideální týden)', {})
    check('ideální týden jako pravidlo BYYEARDAY, 18:00 Europe/Prague, připomínka 30 min', sw.get('recurrence', [''])[0].startswith('RRULE:FREQ=YEARLY;BYYEARDAY=4,11,') and sw['start'] == {'dateTime': '2027-01-04T18:00:00', 'timeZone': 'Europe/Prague'} and sw['reminders']['overrides'][0]['minutes'] == 30, json.dumps(sw)[:300])
    od = by.get('Odlet', {})
    check('odlet přes půlnoc končí další den 01:30', od.get('end', {}).get('dateTime') == '2027-01-08T01:30:00' and od.get('description') == 'gate B', json.dumps(od)[:200])
    vy = by.get('Výplata (13 × 28 měsíc)', {})
    check('13 × 28 měsíc jako 13 dnů v roce, celodenní', vy.get('recurrence', [''])[0] == 'RRULE:FREQ=YEARLY;BYYEARDAY=16,44,72,100,128,156,184,212,240,268,296,324,352' and vy.get('start') == {'date': '2027-01-16'}, json.dumps(vy)[:200])
    pg.evaluate("closeSheet()"); pg.wait_for_timeout(300)

    # 3) událost z Googlu je jen ke čtení
    for sel in ('[data-mev]', '[data-ev]'):
        pg.evaluate("sel => { const c = [...document.querySelectorAll(sel)].find(c => c.textContent.includes('Zubař z Googlu')); c && c.click(); }", sel); pg.wait_for_timeout(500)
        if pg.query_selector('#sheet.open'): break
    check('událost z Googlu se otevře jen ke čtení s odkazem do Googlu', pg.query_selector('#evForm') is None and 'Otevřít v Google' in pg.inner_text('#sheet'))
    pg.evaluate("closeSheet()"); pg.wait_for_timeout(300)

    # 4) úprava a smazání v aplikaci se propíše, beze změny se nic neposílá znovu
    n0 = len(state['log'])
    sync_now(pg); pg.wait_for_timeout(1500)
    writes = [x for x in state['log'][n0:] if x[0] in ('PUT', 'POST', 'DELETE') and '/own@x/' in x[1]]
    check('druhá synchronizace beze změn nic nepřepisuje', not writes, str(writes[:2]))
    pb = ctx.new_page(); pb.goto(SITE); pb.wait_for_timeout(600)  # změna z druhého okna, první okno ji převezme a odešle
    pb.evaluate("() => { const ev = JSON.parse(localStorage.getItem('k13.events')); const e = ev.find(x => x.id === 'm2'); e.title = 'Odlet (posunutý)'; e.time = '22:00'; e.end = '23:00'; localStorage.setItem('k13.events', JSON.stringify(ev.filter(x => x.id !== 'm3'))); }")
    pb.close(); pg.wait_for_timeout(400); sync_now(pg); pg.wait_for_timeout(2500)
    own = state['events'].get('own@x', {}); by = {e['summary']: e for e in own.values()}
    check('úprava v aplikaci se automaticky propsala do Googlu', by.get('Odlet (posunutý)', {}).get('start', {}).get('dateTime') == '2027-01-07T22:00:00', str(list(by)))
    check('smazání v aplikaci smazalo událost i v Googlu', 'Výplata (13 × 28 měsíc)' not in by and len(own) == 2, str(list(by)))

    # 5) druhý kalendář, záloha a export bez cizích událostí
    pg.evaluate("openGoogle()"); pg.wait_for_timeout(300)
    pg.evaluate("() => { const cb = [...document.querySelectorAll('[data-gcal]')].find(c => c.closest('label').textContent.includes('Práce')); cb.click(); }"); pg.wait_for_timeout(1800)
    titles = [e['title'] for e in json.loads(pg.evaluate("localStorage.getItem('k13.gcache')"))['items']]
    check('zapnutý kalendář Práce se přidal', 'Porada v práci' in titles, str(titles))
    check('vlastní kalendář 13 × 28 se nezobrazí podruhé', not any('Plavání' in t for t in titles))
    pg.evaluate("closeSheet()"); pg.wait_for_timeout(300); pg.evaluate("openBackup()"); pg.wait_for_timeout(300)
    bk = [e['title'] for e in json.loads(pg.input_value('#bkOut'))['events']]; pg.evaluate("closeSheet()"); pg.wait_for_timeout(300)
    check('záloha neobsahuje události z Googlu', all(not t.endswith('z Googlu') and t != 'Porada v práci' for t in bk) and len(bk) == 3, str(bk))

    # 6) Google odmítne pravidlo → jednotlivé dny na rok dopředu
    state['bad_rule'] = True
    pb = ctx.new_page(); pb.goto(SITE); pb.wait_for_timeout(600)
    pb.evaluate("() => { const ev = JSON.parse(localStorage.getItem('k13.events')); ev.find(x => x.id === 'm1').title = 'Plavání B'; localStorage.setItem('k13.events', JSON.stringify(ev)); }")
    pb.close(); pg.wait_for_timeout(400); sync_now(pg); pg.wait_for_timeout(5000)
    own = state['events'].get('own@x', {})
    inst = [e for e in own.values() if e['summary'] == 'Plavání B']
    check('když Google pravidlo nevezme, pošlou se jednotlivé dny (52 týdnů)', 50 <= len(inst) <= 54 and all(not e.get('recurrence') for e in inst), str(len(inst)))


    # 6b) přihlášení vypršelo (po hodině): uložení události ťuknutím přihlášení obnoví a událost odešle
    pg.evaluate("closeSheet()"); pg.wait_for_timeout(400); pg.clock.fast_forward(3700 * 1000); pg.wait_for_timeout(300)
    pg.click('#fab'); pg.wait_for_timeout(500); pg.fill('[name=evtitle]', 'Po hodině'); pg.click('#evForm button[type=submit]'); pg.wait_for_timeout(8000)
    own = state['events'].get('own@x', {})
    check('po vypršení přihlášení se nová událost po uložení odeslala', any(e['summary'] == 'Po hodině' for e in own.values()), str([e['summary'] for e in own.values()][:5]))
    check('token je uložený i po zavření aplikace, ne v záloze', pg.evaluate("() => !!localStorage.getItem('k13.gtok')"))

    # 6c) se serverem: po hodině se přístup obnoví sám, bez okna Googlu a bez ťuknutí
    check('připojení přes server uložilo dlouhodobé přihlášení', pg.evaluate("() => localStorage.getItem('k13.grt')") == 'sealed-1')
    pop0 = pg.evaluate("window.__popups"); pg.clock.fast_forward(3700 * 1000); pg.wait_for_timeout(300)
    pb = ctx.new_page(); pb.goto(SITE); pb.wait_for_timeout(600)
    pb.evaluate("() => { const ev = JSON.parse(localStorage.getItem('k13.events')); ev.push({ id: 'm9', title: 'Bez ťuknutí', kind: 'event', date: '2027-01-09', time: '08:00', end: '09:00', repeat: 'none', days: 1, remind: '', color: '', note: '', done: false, doneDates: [] }); localStorage.setItem('k13.events', JSON.stringify(ev)); }")
    pb.close(); pg.wait_for_timeout(300); pg.clock.fast_forward(6 * 60 * 1000); pg.wait_for_timeout(3000)  # průběžná synchronizace po 5 minutách
    own = state['events'].get('own@x', {})
    check('po hodině se synchronizace obnovila sama přes server', srv['refresh'] >= 1 and any(e['summary'] == 'Bez ťuknutí' for e in own.values()), f"refresh={srv['refresh']}")
    check('obnova proběhla bez okna Googlu', pg.evaluate("window.__popups") == pop0)
    srv['dead'] = True; pg.clock.fast_forward(3700 * 1000); pg.wait_for_timeout(300); pg.clock.fast_forward(6 * 60 * 1000); pg.wait_for_timeout(2000)
    pg.evaluate("openGoogle()"); pg.wait_for_timeout(300)
    check('po 7 dnech (Google přihlášení zruší) aplikace řekne, co udělat', '7 dní' in pg.inner_text('#gStat'), pg.inner_text('#gStat'))
    srv['dead'] = False; pg.click('#gSyncB'); pg.wait_for_timeout(2500)
    check('jedno ťuknutí přihlášení obnoví', pg.evaluate("() => localStorage.getItem('k13.grt')") == 'sealed-1' and 'Naposledy' in pg.inner_text('#gStat'), pg.inner_text('#gStat'))
    pg.evaluate("closeSheet()"); pg.wait_for_timeout(300)
    # 7) odpojení
    pg.evaluate("openGoogle()"); pg.wait_for_timeout(300); pg.click('#gOffB'); pg.wait_for_timeout(400)
    pg.evaluate("closeSheet()"); pg.wait_for_timeout(300)
    gone = not pg.evaluate("() => [...document.querySelectorAll('[data-mev], [data-ev]')].some(c => /Googlu|Porada v práci|Hory/.test(c.textContent))")
    check('po odpojení zmizí události z Googlu, vlastní zůstanou', gone and len(json.loads(pg.evaluate("localStorage.getItem('k13.events')"))) == 5)
    check('žádná chyba skriptu', not errs, str(errs))
    b.close()

ok = sum(1 for r in results if r[1])
for name, passed, detail in results:
    print(('PROŠLO  ' if passed else 'SELHALO ') + name + ('' if passed or not detail else f'  →  {detail}'))
print(f'\n{ok}/{len(results)} prošlo')
sys.exit(0 if ok == len(results) else 1)
