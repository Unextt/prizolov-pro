import assert from 'node:assert/strict'
import {
  catalog,
  backup,
  duplicate,
  tasks,
  today,
  shift,
  canonical,
  record,
  fresh,
  states,
  statistics,
  quickReceipt,
  shoppingPlan,
} from '../core.js'
import { ics } from '../calendar.js'
import feed from '../catalog.json' with { type: 'json' }
const clock = new Date('2026-12-15T21:00:00Z')
assert.equal(today('Europe/Moscow', clock), '2026-12-16')
assert.equal(today('Europe/Moscow', new Date(+clock - 1)), '2026-12-15')
assert.equal(today('Asia/Vladivostok', new Date(+clock - 1)), '2026-12-16')
assert.equal(shift('2026-12-31', 1), '2027-01-01')
const a = record(catalog(feed).items[0]),
  d = fresh()
d.items.push(a)
a.since = '2026-12-16'
assert.equal(backup(d).items.length, 1)
assert.equal(tasks(d, clock).length, 13)
assert.equal(tasks(d, clock).filter(e => e.title.includes('(напоминание)')).length, 6)
a.receipts.push(quickReceipt(a), quickReceipt(a))
assert.equal(backup(d).items[0].receipts.length, 2)
assert.notEqual(a.receipts[0].id, a.receipts[1].id)
assert.equal(a.receipts[0].state, 'На проверке')
a.receipts = []
assert.equal(tasks(d, clock).filter((e) => e.attention).length, 1)
assert(!tasks(d, clock).some((e) => e.day === a.end))
for (const days of [7, 6, 3, 2, 1, 0, -1]) {
  a.regEnd = shift('2026-12-16', days)
  assert.equal(
    tasks(d, clock).find((e) => e.kind === 'reg').attention,
    ![2, 6].includes(days),
  )
}
a.regEnd = ''
a.stages = []
assert.equal(tasks(d, clock).length, 0)
a.stages.push({ id: 's0', name: 'Этап', draw: '', result: '2026-12-16' })
const [e] = tasks(d, clock)
assert(e.attention)
assert.equal(a.status, states[2])
const calendar = ics([e])
assert(
  calendar.includes('DTSTART;VALUE=DATE:20261216\r\nDTEND;VALUE=DATE:20261217'),
)
assert(calendar.split('\r\n').every((l) => Buffer.byteLength(l) <= 75))
assert.equal(
  canonical('https://example.org/a/?utm_source=test'),
  canonical('https://example.org/a'),
)
for (const url of [
  'javascript:alert(1)',
  'file:///x',
  'data:text/html,test',
  'https://a:b@example.org/',
])
  assert.throws(() => canonical(url))
for (const bad of [
  { ...d, version: 2 },
  { ...d, items: [a, a] },
  { ...d, items: [{ ...a, source: 'javascript:1' }] },
  { ...d, items: [{ ...a, checked: '2026-02-29' }] },
])
  assert.throws(() => backup(bad))
assert(
  duplicate({ id: '1', date: '2026-12-16', amount: '20', store: 'Тест' }, [
    { id: '2', date: '2026-12-16', amount: '20.00', store: 'тест' },
  ]),
)
a.prizes = [{ state: 'В пути', estimate: '300', actual: '200' }]
assert.equal(statistics(d).actual, 0)
a.prizes[0].state = 'Получен'
assert.equal(statistics(d).actual, 200)
console.log(
  'OK: dates, zones, events, reminders, URLs, schema, duplicates, prizes, ICS',
)

const shopBase = {title:'Акция',kind:'Чек',brand:'Добрый',store:'Пятёрочка',buyEnd:'2026-12-20',regEnd:'2026-12-22'}
const plan = shoppingPlan([
  {...shopBase,id:'a'},
  {...shopBase,id:'b',store:'Любой магазин'},
  {...shopBase,id:'c',store:'Магнит'},
  {...shopBase,id:'expired',buyEnd:'2026-12-15'},
  {...shopBase,id:'future',buyStart:'2026-12-17'},
  {...shopBase,id:'closed',status:'Архив'},
  {...shopBase,id:'unknown',store:''},
  {...shopBase,id:'other',brand:'Другой бренд'},
],clock)
assert.equal(plan.groups.flatMap(g=>g.items).length,5)
assert.equal(plan.overlaps.length,2)
assert(plan.overlaps.every(p=>p.a.id==='b'||p.b.id==='b'))
assert(plan.groups.some(g=>g.store==='Магазин уточнить'))
console.log('OK: shopping plan, active purchase windows, conservative overlap hints')

assert.equal(plan.overlapGroups.length,1)
assert.equal(plan.overlapGroups[0].brand,'Добрый')
assert.deepEqual(new Set(plan.overlapGroups[0].items.map(a=>a.id)),new Set(['a','b','c']))

const choices = shoppingPlan([
  {...shopBase,id:'multi',store:'Магнит, Перекрёсток, Ozon Fresh'},
  {...shopBase,id:'one',store:'перекресток'},
  {...shopBase,id:'custom',store:'Павильон, у вокзала'},
  {...shopBase,id:'unknown',store:''},
  {...shopBase,id:'any',store:'Любой магазин'},
  {...shopBase,id:'register-only',buyEnd:'2026-12-15',regEnd:'2026-12-22'},
],clock)
assert.equal(choices.count,5)
assert.equal(choices.groups.flatMap(g=>g.items).length,7)
assert.deepEqual(choices.groups.find(g=>g.store==='Перекрёсток').items.map(a=>a.id),['multi','one'])
assert.equal(choices.groups.find(g=>g.store==='Ozon Fresh').receiptStore,'Ozon Fresh')
assert.equal(choices.groups.find(g=>g.store==='Павильон, у вокзала').receiptStore,'')
assert.equal(choices.groups.find(g=>g.store==='Магазин уточнить').receiptStore,'')
assert.equal(choices.groups.find(g=>g.store==='Любой магазин').receiptStore,'')
assert(!choices.groups.some(g=>g.items.some(a=>a.id==='register-only')))
console.log('OK: named multi-retailer groups, unique total, uncertain labels and purchase-date gate')

// An already-favorited Bristol campaign has the pre-update product description.
const {shoppingSnapshot,signature}=await import('../storage.js')
const latest=feed.items.find(a=>a.id==='bristol-milka-26')
const before={...latest,product:'Отдельные товары участников',summary:'Условия предыдущей редакции'}
const saved=record(before,states[0]); saved.revision=signature(before)
const jsonBefore=JSON.stringify(saved)
const onShelf=shoppingSnapshot(saved,latest)
assert.match(onShelf.product,/Грецкий орех.*52 г/)
assert.equal(onShelf.status,saved.status)
assert.equal(JSON.stringify(saved),jsonBefore)
assert.match(onShelf.shopNotice,/Ваша запись не изменена/)
const edited={...saved,product:'Моя заметка о товаре'}
assert.equal(shoppingSnapshot(edited,latest).product,edited.product)
assert.match(shoppingSnapshot(edited,latest).shopNotice,/ваши условия/)
assert.equal(shoppingSnapshot({...saved,store:'Мой магазин'},latest).store,'Мой магазин')
assert.equal(shoppingSnapshot(saved,{...latest,buyEnd:'2026-12-01'}).buyEnd,'2026-12-01')

const oldPartnerSite='https://dobrycola-promo.ru/#:~:text=test'
const oldPartner = record({
  id:'auto-abc0123456789def0123',title:'Тест приложения',brand:'Добрый',store:'Бристоль',
  product:'Акционные напитки Добрый',kind:'Покупка или заказ',site:oldPartnerSite,source:oldPartnerSite,
  summary:'Активируйте участие в приложении «Бристоль» и купите акционный напиток.',
  point:'Источник: раздел «Бристоль» на карте партнёров «Доброго». Полные правила смотрите в приложении сети.',
  start:'2026-12-13',buyEnd:'2026-12-31',end:'2026-12-31',zone:'Europe/Moscow'
})
oldPartner.revision=signature(oldPartner)
const oldPartnerBefore=JSON.stringify(oldPartner)
const appPartner=shoppingSnapshot(oldPartner)
assert.equal(appPartner.kind,'Приложение')
assert.equal(shoppingPlan([appPartner],clock).groups[0].store,'Бристоль')
assert.equal(JSON.stringify(oldPartner),oldPartnerBefore)
assert.equal(shoppingSnapshot({...oldPartner,summary:'Личные условия'}).kind,'Покупка или заказ')
assert.equal(shoppingSnapshot({...oldPartner,source:'https://example.org/fixture'}).kind,'Покупка или заказ')
assert.equal(shoppingSnapshot(oldPartner,{...oldPartner,kind:'Код с упаковки'}).kind,'Покупка или заказ')
assert.equal(shoppingSnapshot(oldPartner,{...oldPartner,kind:'Приложение',buyEnd:'2026-12-29'}).buyEnd,'2026-12-29')

console.log('OK: latest shelf facts on unchanged personal snapshots, custom terms and local records preserved')

const {shelfFacts}=await import('../storage.js')
const fixture={source:latest.rules,status:'ok',checkedAt:'2026-12-19T13:00:00Z',facts:{
  buyStart:latest.buyStart,buyEnd:latest.buyEnd,minimumUnits:1,products:[{name:'Picnic 55',size:'55 г'}]
}}
const parsedShelf=shelfFacts({[latest.id]:fixture,['__proto__']:fixture,
  unrelated:{...fixture,source:'https://mirror.invalid/rules.pdf'}, x:{...fixture,facts:{...fixture.facts,minimumUnits:0}}})
assert.deepEqual(Object.keys(parsedShelf),[latest.id])
assert.equal(Object.getPrototypeOf(parsedShelf),null)
assert.equal(parsedShelf[latest.id].products[0].size,'55 г')
assert(!shelfFacts({x:{...fixture,status:'review'}}).x.products)
console.log('OK: shelf feed boundaries, source allowlist, and review rows never become verified')

const {x5ShelfSource}=await import('../storage.js')
const x5Payload={...fixture,source:x5ShelfSource,facts:{scope:'x5-brand',brand:'Даниссимо',
  minimumUnits:2,buyStart:'2026-11-23',buyEnd:'2026-12-27'}}
assert.equal(shelfFacts({x:x5Payload}).x.brand,'Даниссимо')
assert(!shelfFacts({x:x5Payload}).x.products)
assert(!shelfFacts({x:{...x5Payload,facts:{...x5Payload.facts,brand:'<img>'}}}).x)
const {galamartCouponPhase}=await import('../core.js')
const gala={kind:'Чек',site:'https://galamart.ru/offers/2026_12_01_novogodnij_rozygrysh_prizov_v_galamart/',buyEnd:'2026-12-31',regEnd:'2027-01-31'}
for(const [date,phase] of [['2026-12-31','regular'],['2027-01-01','conditional'],['2027-01-15','conditional'],['2027-01-16','registration'],['2027-01-31','registration'],['2027-02-01','']])
  assert.equal(galamartCouponPhase(gala,date),phase)
assert.equal(galamartCouponPhase({...gala,site:gala.site.replace('galamart.ru','example.org')},'2027-01-14'),'')

// Exact SEVEN cutoff uses existing feed fields, preserves date-only behaviour
// for unrelated cards and leaves saved records untouched.
const {sevenDeadline,sevenClosed,sevenCutoffLabel}=await import('../core.js')
const seven = {id:'auto-323d32807a00285b458b',title:'Гонка за чеками!',brand:'SEVEN',kind:'Чек',zone:'Europe/Moscow',
  source:'https://promo-seven.ru/',site:'https://promo-seven.ru/',rules:'https://promo-seven.ru/rules',results:'https://promo-seven.ru/results',
  start:'2026-11-01',end:'2026-12-30',buyStart:'2026-11-01',buyEnd:'2026-12-30',regStart:'2026-11-12',regEnd:'2026-12-30',
  min:'500',store:'Ozon, Wildberries, Яндекс Маркет, GMA',checked:'2026-12-23',stages:[],
  limit:'Отдельные чеки и заказы не складываются. Покупка и загрузка чека до 30.12.2026 19:00 МСК.'}
const justBefore=new Date('2026-12-30T15:59:59Z'), cutoff=new Date('2026-12-30T16:00:00Z')
assert(catalog({version:1,updated:'2026-12-23',items:[seven]}))
assert.equal(sevenDeadline(seven),'2026-12-30T16:00:00Z')
assert.equal(sevenCutoffLabel(seven),'30.12.2026, 19:00 МСК')
assert.equal(sevenClosed(seven,justBefore),false)
assert.equal(sevenClosed(seven,cutoff),true)
assert.equal(shoppingPlan([seven],justBefore).count,1)
assert.equal(shoppingPlan([seven],cutoff).count,0)
for (const other of [{...seven,id:'auto-other'},{...seven,rules:'https://example.org/rules'},
    {...seven,limit:'Финальный розыгрыш 30.12.2026 19:00 МСК.'},{...seven,regEnd:'2026-12-31'}]) {
  assert.equal(sevenDeadline(other),'')
  assert.equal(sevenClosed(other,cutoff),false)
}
const {regStart:rs,regEnd:re,limit:li,results:res,...oldSeven}=seven
const oldSevenRecord=record(oldSeven); oldSevenRecord.receipts.push(quickReceipt(oldSevenRecord)); oldSevenRecord.revision=signature(oldSeven)
const oldJSON=JSON.stringify(oldSevenRecord)
assert.equal(sevenClosed(oldSevenRecord,cutoff,seven),true)
assert.equal(JSON.stringify(oldSevenRecord),oldJSON)
assert.equal(backup({...fresh(),items:[oldSevenRecord]}).items[0].receipts.length,1)
assert.equal(sevenDeadline(oldSevenRecord,{...seven,limit:'Нет подтверждения'}),'')
console.log('OK: exact SEVEN Moscow cutoff, old saved participation preserved, no generic draw-time inference')

const {correctOldSeven}=await import('../core.js')
const legacySeven=(await import('./fixtures/seven/old-row.json',{with:{type:'json'}})).default
const legacyBefore=JSON.stringify(legacySeven)
const correctedSeven=correctOldSeven(legacySeven)
assert.equal(correctedSeven.checked,legacySeven.checked)
assert.equal(correctedSeven.id,legacySeven.id)
assert.equal(JSON.stringify(legacySeven),legacyBefore)
assert.equal(correctedSeven.min,'500')
assert.equal(correctedSeven.regEnd,'2026-12-30')
assert.equal(sevenClosed(correctedSeven,cutoff),true)
assert(catalog({version:1,updated:'2026-12-23',items:[correctedSeven]}))
for(const custom of [{...legacySeven,min:'700'},{...legacySeven,summary:'Мои условия'},record(legacySeven),{...legacySeven,checked:'2026-12-24'},{...legacySeven,checked:'2026-11-99'},{...legacySeven,rules:'https://example.org/rules'},correctedSeven]) assert.equal(correctOldSeven(custom),custom)
console.log('OK: exact old SEVEN cache only, no personal or fresh overwrite, checked/ID retained')
