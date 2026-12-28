// Spuštění: node --test tests/*.test.cjs
process.env.TZ = 'Europe/Prague';
const { test } = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, '../index.html'), 'utf8');
const cut = (a, b) => { const i = html.indexOf(a); return html.slice(i, html.indexOf(b, i)); };
const src = "const DAY = 86400000;\n" + cut('const isLeap =', 'const NAMEDAYS').split('// ====')[0] + '\n' + cut('const mins = ', '// ====').split('\n').filter(x => /^const (mins|hhmm)/.test(x)).join('\n') + '\n' + cut('function occursStart(', 'const isDone') + '\n' + cut('// ICS-START', '// ICS-END');
const { buildIcs, parseIcs } = new Function(src + '\nreturn { buildIcs, parseIcs };')();
const D = s => Date.parse(s + 'T00:00:00Z'), today = D('2026-12-28'), stamp = '20261228T120000Z';
const cal = (...x) => 'BEGIN:VCALENDAR\r\nVERSION:2.0\r\n' + x.map(b => 'BEGIN:VEVENT\r\n' + b.join('\r\n') + '\r\nEND:VEVENT\r\n').join('') + 'END:VCALENDAR';
const E = (o = {}) => ({ id: 'a1', title: 'Schůzka', kind: 'event', date: '2026-12-30', time: '', repeat: 'none', days: 1, remind: '', ...o });
const imp = (...x) => parseIcs(cal(...x), today);

test('export: celodenní, vícedenní, čas a zvláštní znaky', () => {
  assert.match(buildIcs([E({ days: 3 })], [], today, stamp).text, /DTSTART;VALUE=DATE:20261230\r\nDTEND;VALUE=DATE:20270102/);
  const t = buildIcs([E({ time: '23:30', end: '23:59', title: 'A, b; c\\', note: 'x\ny' })], [], today, stamp).text;
  assert.match(t, /DTSTART:20261230T233000\r\nDTEND:20261230T235900/); assert.ok(t.includes('SUMMARY:A\\, b\\; c\\\\')); assert.ok(t.includes('DESCRIPTION:x\\ny'));
  assert.match(buildIcs([E({ time: '23:30', end: '' })], [], today, stamp).text, /DTEND:20261231T003000/);
});
test('export: řádky do 75 bajtů a háčky přežijí', () => {
  const title = 'Příliš žluťoučký kůň '.repeat(12).trim(), t = buildIcs([E({ title })], [], today, stamp).text;
  assert.ok(t.split('\r\n').every(l => Buffer.byteLength(l) <= 75)); assert.ok(t.replace(/\r\n /g, '').includes(title));
});
test('export: opakování 13 × 28 jako jednotlivé dny, běžné jako pravidlo', () => {
  assert.match(buildIcs([E({ repeat: 'gmonthly' })], [], today, stamp).text, /RRULE:FREQ=MONTHLY;BYMONTHDAY=30/);
  const t = buildIcs([E({ repeat: 'monthly', date: '2027-01-05' })], [], today, stamp).text, days = [...t.matchAll(/DTSTART;VALUE=DATE:(\d+)/g)].map(m => m[1]);
  assert.ok(!t.includes('RRULE')); assert.deepEqual(days.slice(0, 3), ['20270105', '20270202', '20270302']); assert.equal(new Set(t.match(/UID:.*/g)).size, days.length);
});
test('export: připomenutí celodenní události se počítá od 9:00', () => {
  assert.match(buildIcs([E({ remind: 1440 })], [], today, stamp).text, /TRIGGER:-PT900M/); assert.match(buildIcs([E({ remind: 0 })], [], today, stamp).text, /TRIGGER:PT540M/);
  assert.match(buildIcs([E({ remind: 30, time: '10:00', end: '11:00' })], [], today, stamp).text, /TRIGGER:-PT30M/);
});
test('export: hotový úkol a úkol bez data se nepřenáší, 29. únor ano', () => {
  const r = buildIcs([E({ kind: 'task', done: true }), E({ date: '' })], [{ uid: 'bd-x', title: 'N', md: '02-29' }], today, stamp);
  assert.equal(r.count, 1); assert.match(r.text, /BYMONTH=2;BYMONTHDAY=-1/);
});
test('import: UTC, pásmo a vícedenní', () => {
  const r = imp(['UID:1', 'SUMMARY:A\\, b', 'DTSTART:20270110T090000Z', 'DTEND:20270110T100000Z'], ['UID:2', 'DTSTART;TZID=America/New_York:20270110T200000', 'DTEND;TZID=America/New_York:20270110T210000'], ['UID:3', 'DTSTART;VALUE=DATE:20270201', 'DTEND;VALUE=DATE:20270204']).list;
  assert.deepEqual([r[0].title, r[0].date, r[0].time, r[0].end], ['A, b', '2027-01-10', '10:00', '11:00']);
  assert.deepEqual([r[1].date, r[1].time, r[1].end], ['2027-01-11', '02:00', '03:00']); assert.deepEqual([r[2].days, r[2].time], [3, '']);
});
test('import: jednoduchá opakování zůstanou opakováním', () => {
  const f = rule => imp(['UID:1', 'DTSTART;VALUE=DATE:20270104', 'RRULE:' + rule]).list.map(x => x.repeat);
  assert.deepEqual(f('FREQ=WEEKLY;BYDAY=MO'), ['every7']); assert.deepEqual(f('FREQ=YEARLY'), ['gyearly']); assert.deepEqual(f('FREQ=MONTHLY;BYMONTHDAY=4'), ['gmonthly']);
});
test('import: počet, konec, výjimka, druhé pondělí a posunutý termín', () => {
  const d = (...x) => imp(...x).list.map(e => e.date);
  assert.deepEqual(d(['UID:1', 'DTSTART;VALUE=DATE:20270104', 'RRULE:FREQ=WEEKLY;INTERVAL=2;COUNT=3']), ['2027-01-04', '2027-01-18', '2027-02-01']);
  assert.deepEqual(d(['UID:1', 'DTSTART;VALUE=DATE:20270104', 'RRULE:FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20270113', 'EXDATE;VALUE=DATE:20270111']), ['2027-01-04', '2027-01-06', '2027-01-13']);
  assert.deepEqual(d(['UID:1', 'DTSTART;VALUE=DATE:20270111', 'RRULE:FREQ=MONTHLY;BYDAY=2MO;COUNT=3']), ['2027-01-11', '2027-02-08', '2027-03-08']);
  assert.deepEqual(d(['UID:1', 'DTSTART;VALUE=DATE:20270104', 'RRULE:FREQ=DAILY;COUNT=3'], ['UID:1', 'RECURRENCE-ID;VALUE=DATE:20270105', 'DTSTART;VALUE=DATE:20270120']), ['2027-01-04', '2027-01-06', '2027-01-20']);
});
test('import: neznámé pravidlo se přizná, zrušené a vlastní položky se přeskočí', () => {
  const r = imp(['UID:1', 'DTSTART;VALUE=DATE:20270104', 'RRULE:FREQ=MONTHLY;BYDAY=MO;BYSETPOS=-1'], ['UID:2', 'STATUS:CANCELLED', 'DTSTART;VALUE=DATE:20270104'], ['UID:x@kalendar13x28', 'DTSTART;VALUE=DATE:20270104'], ['UID:4', 'DTSTART:nesmysl']);
  assert.deepEqual([r.list.length, r.partial, r.own, r.bad], [1, 1, 1, 1]); assert.equal(parseIcs('ahoj', today), null);
});
test('import: název připomínky nepřepíše název události', () => assert.equal(imp(['UID:1', 'SUMMARY:Zubař', 'DTSTART;VALUE=DATE:20270104', 'BEGIN:VALARM', 'SUMMARY:Jiné', 'DESCRIPTION:x', 'END:VALARM']).list[0].note, ''));
