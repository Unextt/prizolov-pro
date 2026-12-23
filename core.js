export const states = [
  'Интересно',
  'Планирую покупку',
  'Участвую',
  'Ожидаю итоги',
  'Выиграла',
  'Не выиграла',
  'Приз получен',
  'Архив',
]
export const receiptStates = [
  'Не отправлен',
  'На проверке',
  'Принят',
  'Отклонён',
]
export const prizeStates = ['Жду оформления', 'Оформлен', 'В пути', 'Получен']
export const checks = [
  'Результат неизвестен',
  'Проверка недоступна',
  'Обнаружено изменение',
  'Итоги опубликованы (подтверждено)',
  'Проверено',
]
export const links = {
  source: 'Источник',
  site: 'Официальный сайт',
  rules: 'Правила',
  results: 'Результаты',
  registration: 'Регистрация',
}
export const terms = {
  brand: 'Бренд',
  store: 'Магазины',
  region: 'Территория',
  kind: 'Вид участия',
  product: 'Товары',
  loyalty: 'Карта лояльности',
  limit: 'Ограничения',
  category: 'Категория призов',
  awards: 'Призы и количество',
  summary: 'Как участвовать',
  point: 'Пункт или страница правил',
}
export const dates = {
  start: 'Начало акции',
  end: 'Конец акции',
  buyStart: 'Начало покупок',
  buyEnd: 'Конец покупок',
  regStart: 'Начало регистрации',
  regEnd: 'Конец регистрации',
  docs: 'Подать документы',
  claim: 'Получить приз',
}
export const uid = () => crypto.randomUUID()
export function today(zone = 'Europe/Moscow', now = new Date()) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: zone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(now)
  const m = Object.fromEntries(parts.map((x) => [x.type, x.value]))
  return [m.year, m.month, m.day].join('-')
}
export const gap = (a, b) => (Date.parse(a) - Date.parse(b)) / 86400000
export const shift = (d, n) =>
  new Date(Date.parse(d) + 86400000 * n).toISOString().slice(0, 10)
export const fresh = () => ({ version: 1, items: [], intervals: [7, 3, 1] })
export const record = (a, status = states[2]) => ({
  ...a,
  id: a.id || uid(),
  since: today(a.zone),
  status,
  fav: status === states[0],
  receipts: [],
  prizes: [],
  actions: [],
  history: [],
})
export function canonical(s) {
  if (!s) return ''
  const u = new URL(s)
  if (
    !/^https?:$/.test(u.protocol) ||
    !u.hostname ||
    u.password ||
    u.username ||
    !/^https?:\/\//i.test(s) ||
    /[\s\\]/.test(s)
  )
    throw Error(
      'Нужна полная ссылка http:// или https:// без пароля и пробелов',
    )
  for (const k of [...u.searchParams.keys()])
    if (/^(utm_|yclid|gclid|fbclid)/i.test(k)) u.searchParams.delete(k)
  u.searchParams.sort()
  return u.host + u.pathname.replace(/\/+$/, '') + u.search + u.hash
}
export const same = (a, b) =>
  a.id === b.id ||
  !!(a.source && b.source && canonical(a.source) === canonical(b.source))
// Quick local entry: a submitted receipt is not assumed to be accepted.
export function quickReceipt(a) {
  return { id: uid(), date: today(a.zone), store: '', amount: '', extra: '', number: '', note: '', stage: '', state: receiptStates[1] }
}
export function validFiscal(x) {
  return !!x && typeof x === 'object' && !Array.isArray(x) &&
    Object.keys(x).length === 3 && ['fn', 'i', 'fp'].every(k => Object.hasOwn(x,k) && typeof x[k] === 'string') &&
    /^\d{16}$/.test(x.fn) && /^\d{1,10}$/.test(x.i) && /^\d{1,10}$/.test(x.fp)
}
export function fiscalDuplicate(r, list) {
  const numeric = x => x.replace(/^0+(?=\d)/, '')
  return validFiscal(r.fiscal) && list.some(x => x.id !== r.id && validFiscal(x.fiscal) &&
    x.fiscal.fn === r.fiscal.fn && numeric(x.fiscal.i) === numeric(r.fiscal.i) && numeric(x.fiscal.fp) === numeric(r.fiscal.fp))
}
export function duplicate(r, list) {
  return list.some(
    (x) =>
      x.id !== r.id &&
      ((r.number && x.number === r.number) ||
        (r.amount !== '' &&
          x.amount !== '' &&
          +r.amount === +x.amount &&
          r.date === x.date &&
          r.store.toLowerCase() === x.store.toLowerCase())),
  )
}
const assert = (ok, msg = 'Неверный формат данных') => {
  if (!ok) throw Error(msg)
}
const isDate = (v) =>
  typeof v === 'string' &&
  /^20\d\d-\d\d-\d\d$/.test(v) &&
  Number.isFinite(Date.parse(v)) &&
  shift(v, 0) === v
const obj = (x) => x && typeof x === 'object' && !Array.isArray(x)
const list = (x) => Array.isArray(x) && x.length <= 10000
const str = (x) =>
  typeof x === 'string' &&
  x.length <= 3000 &&
  !/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(x)
const nonempty = (x) => str(x) && !!x.trim()
const id = (x) => str(x) && /^[a-zA-Z0-9_-]{1,70}$/.test(x)
const cost = (x) => x === '' || (str(x) && /^\d{1,9}([.]\d{1,2})?$/.test(x))
function shape(x, required, optional = {}) {
  assert(obj(x))
  for (const k of Object.keys(x))
    assert(Object.hasOwn(required, k) || Object.hasOwn(optional, k))
  for (const [k, f] of Object.entries(required))
    assert(f(x[k]), 'Проверьте обязательные поля, даты и суммы (' + k + ')')
  for (const [k, f] of Object.entries(optional))
    if (Object.hasOwn(x, k)) assert(f(x[k]), 'Проверьте поле ' + k)
  return true
}
function arrayOf(f, key = 'id') {
  return (arr) => {
    assert(list(arr))
    const seen = new Set()
    for (const v of arr) {
      assert(f(v))
      if (key) {
        assert(!seen.has(v[key]), 'Повторяющийся идентификатор')
        seen.add(v[key])
      }
    }
    return true
  }
}
const date = (v) => v === '' || isDate(v)
const row = (fields, optional) => (x) => shape(x, fields, optional)
const values = (keys, f) =>
  Object.fromEntries(Object.keys(keys).map((k) => [k, f]))
const one = (xs) => (s) => xs.includes(s)
const basic = {
  id,
  title: nonempty,
  zone: (v) => {
    assert(nonempty(v))
    today(v)
    return true
  },
  stages: arrayOf((s) =>
    shape(
      s,
      { id, name: str, draw: date, result: date },
      { personal: (v) => v === true },
    ),
  ),
}
const extra = {
  ...values(terms, str),
  ...values(dates, date),
  ...values(links, (s) => str(s) && (!s || !!canonical(s))),
  checked: date,
  min: cost,
}
const local = {
  status: one(states),
  fav: (v) => typeof v === 'boolean',
  since: isDate,
  receipts: arrayOf(
    row({
      id,
      date: isDate,
      store: str,
      amount: cost,
      extra: cost,
      number: str,
      note: str,
      stage: str,
      state: one(receiptStates),
    }, {fiscal:validFiscal}),
  ),
  prizes: arrayOf(
    row({
      id,
      date: isDate,
      description: nonempty,
      estimate: cost,
      actual: cost,
      due: date,
      state: one(prizeStates),
      stage: str,
    }),
  ),
  history: arrayOf(row({ at: nonempty, text: nonempty }), null),
  actions: arrayOf(
    row({
      key: nonempty,
      until: date,
      done: (v) => typeof v === 'boolean',
      label: one(checks),
    }),
    'key',
  ),
}
// A store may keep issuing coupons after the ordinary purchase period.
// Never promote this conditional window into the standard shopping plan.
export function galamartCouponPhase(card,day) {
  const match=[card?.site,card?.source,card?.rules].some(value=>{
    try {
      const u=new URL(value)
      return u.origin==='https://galamart.ru' && [
        '/offers/2026_12_01_novogodnij_rozygrysh_prizov_v_galamart/',
        '/pravila-provedeniia-aktsii-v-novyi-god-s-novym-avtomobilem/',
      ].includes(u.pathname.replace(/\/?$/,'/'))
    } catch { return false }
  })
  if (!match || card.kind!=='Чек' || card.buyEnd!=='2026-12-31' || card.regEnd!=='2027-01-31' || day<'2026-12-01' || day>card.regEnd) return ''
  return day<=card.buyEnd?'regular':day<='2027-01-15'?'conditional':'registration'
}
// The SEVEN organizer gives an exact receipt-upload cutoff on its landing
// page and ties purchase eligibility to that cutoff in §3.4. Store proof in
// existing text/date fields so older offline clients still accept the feed.
const sevenMarker = 'Покупка и загрузка чека до 30.12.2026 19:00 МСК.'
function sameSeven(card) {
  return card?.id==='auto-323d32807a00285b458b' && card.site==='https://promo-seven.ru/' &&
    card.source===card.site && card.rules==='https://promo-seven.ru/rules' &&
    card.brand==='SEVEN' && card.kind==='Чек' && card.zone==='Europe/Moscow' &&
    card.buyStart==='2026-11-01' && card.buyEnd==='2026-12-30' && card.end==='2026-12-30'
}
// Exactly the previously published r18 row (public cache only). Do not apply
// this to newly discovered, edited, or personal records. Checked is retained.
const oldSeven = {
  id:'auto-323d32807a00285b458b', title:'ГОНКА ЗА ЧЕКАМИ!', store:'Ozon, Wildberries, Яндекс Маркет, GMA',
  region:'', kind:'Чек', zone:'Europe/Moscow', site:'https://promo-seven.ru/', source:'https://promo-seven.ru/',
  start:'2026-11-01', end:'2026-12-30', buyStart:'2026-11-01', buyEnd:'2026-12-30',
  summary:'Период участия по данным организатора. Проверьте точное время и условия на сайте.',
  point:'Автоматическое обнаружение; не проверено редактором.', stages:[], brand:'SEVEN',
  rules:'https://promo-seven.ru/rules', registration:'https://promo-seven.ru/',
}
export function correctOldSeven(a) {
  if (!a || !isDate(a.checked) || a.checked<'2026-11-12' || a.checked>'2026-12-23' ||
    Object.keys(a).length!==Object.keys(oldSeven).length+1 ||
    !Object.entries(oldSeven).every(([k,v])=>k==='stages'?Array.isArray(a[k]) && !a[k].length:a[k]===v)) return a
  return {...a,region:'Россия',regStart:'2026-11-12',regEnd:'2026-12-30',min:'500',results:'https://promo-seven.ru/results',
    product:'Продукция SEVEN из магазинов-участников',
    summary:'Купите товары SEVEN у продавцов из списка на официальном сайте. Загрузите оплаченный чек или заказ: каждые полные 500 ₽ в одном чеке дают один купон. Покупки и загрузка чеков до 30.12.2026 19:00 МСК.',
    limit:'Отдельные чеки и заказы не складываются. '+sevenMarker,
    point:'Правила, пункты 3.4, 5.2–5.5; срок регистрации и ссылки на магазины указаны на сайте организатора. Сверено 23.12.2026; свежесть уточните на сайте.',
    stages:[['Первый','2026-11-29'],['Второй','2026-12-13'],['Третий','2026-12-27'],['Финальный','2026-12-30']].map(([name,draw],i)=>({id:`auto-draw-${i+1}`,name:name+' розыгрыш',draw,result:''})),
  }
}
export function sevenDeadline(card, live) {
  const proven = a => sameSeven(a) && a.regStart==='2026-11-12' && a.regEnd==='2026-12-30' &&
    a.results==='https://promo-seven.ru/results' && a.limit?.includes(sevenMarker)
  // Old saved campaign snapshots are not modified; current official evidence
  // can still prevent advertising expired participation on the same campaign.
  return sameSeven(card) && (proven(live) || (!live && proven(card))) ? '2026-12-30T16:00:00Z' : ''
}
export function sevenClosed(card, now = new Date(), live) {
  const at = sevenDeadline(card, live)
  return Boolean(at && +now >= Date.parse(at))
}
export function sevenCutoffLabel(card, live) {
  return sevenDeadline(card, live) ? '30.12.2026, 19:00 МСК' : ''
}
export function validateCard(x, privateData = false) {
  shape(
    x,
    privateData ? { ...basic, ...local } : basic,
    privateData
      ? {
          ...extra,
          revision: (v) => typeof v === 'string' && v.length <= 1500000,
        }
      : extra,
  )
  for (const [a, b] of [
    ['start', 'end'],
    ['regStart', 'regEnd'],
    ['buyStart', 'buyEnd'],
  ])
    assert(!x[a] || !x[b] || x[a] <= x[b], dates[b] + ' раньше начала')
  for (const s of x.stages)
    assert(!s.draw || !s.result || s.draw <= s.result, 'Итоги раньше розыгрыша')
  return true
}
function collection(arr, priv) {
  arrayOf((x) => validateCard(x, priv))(arr)
  const urls = arr.map((a) => canonical(a.source)).filter(Boolean)
  assert(new Set(urls).size === urls.length, 'Повтор ссылки на акцию')
  return true
}
export function backup(x) {
  shape(x, {
    version: (v) => v === 1,
    items: (a) => collection(a, true),
    intervals: (a) =>
      list(a) &&
      a.length <= 10 &&
      a.every((n) => Number.isInteger(n) && n > 0 && n <= 365) &&
      new Set(a).size === a.length,
  })
  return x
}
export function catalog(x) {
  shape(x, {
    version: (v) => v === 1,
    updated: isDate,
    items: (a) => collection(a, false) && a.length > 0,
  })
  for (const a of x.items)
    assert(
      !a.stages.some((s) => s.personal) &&
        a.source &&
        a.checked &&
        a.site &&
        a.source.startsWith('https://') &&
        a.checked <= x.updated,
    )
  return x
}
export function log(a, text) {
  a.history.unshift({ at: new Date().toISOString(), text })
}
export function status(a, next) {
  if (next !== a.status) {
    log(a, a.status + ' → ' + next)
    a.status = next
  }
}
export function tasks(data, now = new Date()) {
  const out = []
  for (const a of data.items) {
    if (a.status === 'Архив') continue
    const t = today(a.zone, now)
    function add(tag, day, title, kind = 'normal', stage = '') {
      if (!day) return
      const key = tag + '_' + day
      const act = a.actions.find((x) => x.key === key)
      const when = act?.until || day
      const delta = gap(when, t)
      const attention =
        !act?.done &&
        (delta <= 0 ||
          (kind === 'reg'
            ? data.intervals.includes(delta)
            : kind === 'result'
              ? false
              : delta <= 3))
      out.push({
        a,
        key,
        day,
        when,
        delta,
        title,
        kind,
        stage,
        act,
        attention,
        done: !!act?.done,
      })
    }
    for (const act of a.actions)
      if (/^rules_20\d\d-\d\d-\d\d$/.test(act.key) && isDate(act.key.slice(6)))
        add('rules', act.key.slice(6), 'Сверить правила', 'rules')
    if (states.slice(0, 3).includes(a.status)) {
      if (a.buyEnd !== a.regEnd && a.status !== states[2])
        add('buy', a.buyEnd, 'Закончить покупки')
      add('reg', a.regEnd, 'Завершается регистрация', 'reg')
    }
    if (
      ![states[0], states[1], states[5]].includes(a.status) ||
      a.stages.some((s) => s.personal)
    ) {
      for (const [i, s] of a.stages.entries()) {
        if (!s.personal && [states[0], states[1], states[5]].includes(a.status))
          continue
        const stage = s.name || 'Этап ' + (i + 1)
        if (
          s.draw >= a.since ||
          a.receipts.some((r) => r.stage === s.id) ||
          a.actions.some((ac) => ac.key.startsWith('draw' + s.id + '_'))
        )
          add('draw' + s.id, s.draw, 'Розыгрыш', 'draw', stage)
        if (s.result) add('result' + s.id, s.result, 'Проверить итоги', 'result', stage)
        else if (s.draw && (s.draw >= a.since || a.receipts.some(r => r.stage === s.id) || a.actions.some(ac => ac.key.startsWith('draw' + s.id + '_'))))
          add('result' + s.id, shift(s.draw, 1), 'Проверить итоги (напоминание)', 'result', stage)
      }
    }
    const followUp = a.regEnd || (a.id.startsWith('auto-') && a.end)
    if ([states[2], states[3]].includes(a.status) && followUp && !a.stages.some(s => s.draw || s.result))
      add('resultFallback', shift(followUp, 1), 'Уточнить дату итогов (напоминание)', 'result')
    if (a.status === states[4] || a.prizes.some((p) => p.state !== 'Получен')) {
      add('docs', a.docs, dates.docs)
      add('claim', a.claim, dates.claim)
    }
    for (const p of a.prizes)
      if (p.state !== 'Получен')
        add('prize' + p.id, p.due, 'Оформить приз', 'normal', p.description)
  }
  return out.sort(
    (a, b) =>
      a.done - b.done || a.delta - b.delta || a.when.localeCompare(b.when),
  )
}
export function statistics(data) {
  const all = data.items,
    rs = all.flatMap((a) => a.receipts),
    ps = all.flatMap((a) => a.prizes),
    got = ps.filter((p) => p.state === 'Получен')
  const total = (arr, k) =>
    arr.reduce((s, v) => s + Math.round(Number(v[k]) * 100), 0) / 100
  return {
    joined: all.filter(
      (a) =>
        a.receipts.length ||
        a.prizes.length ||
        states.slice(2, 7).includes(a.status) ||
        a.history.some((h) =>
          /Участвую|Ожидаю итоги|Выиграла|Не выиграла|Приз получен/.test(
            h.text,
          ),
        ),
    ).length,
    rs: rs.length,
    ps: ps.length,
    got: got.length,
    bought: total(rs, 'amount'),
    extra: total(rs, 'extra'),
    actual: total(got, 'actual'),
    missing: got.filter((p) => !p.actual).length,
    unknown: rs.filter((p) => !p.amount).length,
  }
}


/** Shopping suggestions are derived, never personal records or proof of eligibility. */
export function shoppingPlan(items, now = new Date()) {
  const clean = s => String(s || '').normalize('NFKC').toLowerCase().replace(/ё/g, 'е').trim()
  const brands = a => clean(a.brand).split(/[,;×]/).map(s => s.replace(/\s+и другие$/, '').trim()).filter(s => s.length >= 2 && !['другие', 'любой магазин'].includes(s))
  // Split only explicit lists of recognised retailers. Do not treat arbitrary
  // punctuation in a manual store name or extra conditions as a retailer list.
  const retailers = new Map([
    'Магнит','Магнит у дома','М.Косметик','Магнит Аптека','Пятёрочка','Перекрёсток',
    'Лента','Гипер Лента','Ozon Fresh','ВкусВилл','Fix Price','Победа','Монетка','Бристоль',
  ].map(name => [clean(name), name]))
  const storeGroups = a => {
    const original = String(a.store || '').trim(), key = clean(original)
    if (!key) return [{store:'Магазин уточнить',receiptStore:'',key:''}]
    if (key === 'любой магазин' || key === 'любой розничный магазин или интернет-магазин рф')
      return [{store:key === 'любой магазин' ? 'Любой магазин' : original,receiptStore:'',unrestricted:true,key}]
    const parts = [...new Set(key.split(/[,;]/).map(s => s.trim()).filter(Boolean))]
    if (parts.length && parts.every(k => retailers.has(k)))
      return parts.map(k => ({store:retailers.get(k),receiptStore:retailers.get(k),key:k}))
    return [{store:original,receiptStore:'',key}]
  }
  const sameStore = (a,b) => {
    const aa=storeGroups(a),bb=storeGroups(b)
    return aa.some(x=>x.key && bb.some(y=>y.key && (x.key===y.key || x.key==='любой магазин' || y.key==='любой магазин')))
  }
  const seen = new Set()
  const rows = items.filter(a => {
    if (!a.id || seen.has(a.id) || states.slice(3).includes(a.status)) return false
    const day = today(a.zone, now)
    if (!a.buyEnd && !a.regEnd && !a.end) return false
    if ([a.start,a.buyStart,a.regStart].some(v => v && v > day)) return false
    if ([a.buyEnd,a.regEnd,a.end].some(v => v && v < day) || sevenClosed(a, now)) return false
    if (!['Чек','Карта лояльности','Код с упаковки','Приложение','Промокод'].includes(a.kind)) return false
    if (!a.product && !a.brand && !a.min) return false
    seen.add(a.id)
    return true
  }).sort((a,b) => (a.buyEnd || a.regEnd || a.end).localeCompare(b.buyEnd || b.regEnd || b.end) || a.title.localeCompare(b.title,'ru'))
  const groups = new Map()
  for (const a of rows) for (const {key,store,receiptStore,unrestricted=false} of storeGroups(a)) {
    if (!groups.has(key)) groups.set(key, {store,receiptStore,unrestricted,items:[]})
    groups.get(key).items.push(a)
  }
  const overlaps = []
  for (let i=0;i<rows.length;i++) for (let j=i+1;j<rows.length;j++) {
    const a=rows[i], b=rows[j]
    if (!sameStore(a,b)) continue
    const common = [...new Set(brands(a).filter(s => brands(b).includes(s)))]
    if (common.length) overlaps.push({a,b,brands:common})
  }
  // Group pairwise matches without pretending that all stores accept one receipt.
  const overlapMap = new Map()
  for (const {a,b,brands:common} of overlaps) for (const key of common) {
    if (!overlapMap.has(key)) {
      const original = String(a.brand || '').split(/[,;×]/).map(s=>s.trim().replace(/\s+и другие$/i,'')).find(s=>clean(s)===key) || key
      overlapMap.set(key,{brand:original[0].toLocaleUpperCase('ru')+original.slice(1),items:new Map()})
    }
    const group = overlapMap.get(key)
    for (const row of [a,b]) group.items.set(row.id,row)
  }
  const overlapGroups = [...overlapMap.values()].map(({brand,items})=>({brand,items:[...items.values()]})).sort((a,b)=>b.items.length-a.items.length || a.brand.localeCompare(b.brand,'ru'))
  return {groups:[...groups.values()], count:rows.length, overlaps, overlapGroups}
}
