import { activeSavings, activeRestaurants, restaurantSchedule, savingsDirectory, vvSavingsDirectory, metroSavingsDirectory, activeDa, daSavingsDirectory, daShopDirectory, activeVvBulk, vvBulkDirectory, vvLocalShop, magnitCouponDirectory, chibbisDirectory, activeChibbis, yakitoriyaNewsletter } from './savings.js'
import { matchReceiptPromos, receiptStores } from './receipt-match.js'
import {
  states,
  galamartCouponPhase,
  sevenClosed,
  correctOldSeven,
  sevenCutoffLabel,
  receiptStates,
  prizeStates,
  checks,
  links,
  terms,
  dates,
  uid,
  today,
  gap,
  shift,
  fresh,
  record,
  same,
  duplicate,
  validFiscal,
  fiscalDuplicate,
  backup,
  log,
  status,
  tasks,
  statistics,
  quickReceipt,
  shoppingPlan,
} from './core.js'
import { scanReceiptImage } from './receipt-qr.js'
import { connect, save, manual, signature, shoppingSnapshot, x5ShelfSource, refresh } from './storage.js'
import { ics } from './calendar.js'
import {
  esc,
  icon,
  btn,
  link,
  fmt,
  amount,
  badge,
  field,
  select,
  stageRow,
  due,
  block,
  head,
  empty,
  dateLocal,
} from './view.js'
const $ = (q) => document.querySelector(q),
  main = $('main'),
  dialog = $('dialog')
const tabs = ['Главная', 'Акции', 'Мои акции', 'Календарь', 'Профиль'],
  symbols = ['home', 'ticket', 'book', 'calendar', 'person']
let data,
  feed,
  tab = 0,
  mode = 'Ближайшие 7 дней',
  filters = {},
  selected = '',
  activeTask,
  events = [],
  toastTimer,
  working = false,
  fetching = false,
  ready = false
const officialPath = url => { try { const u = new URL(url); return u.hostname.toLowerCase().replace(/^www\./,'') + u.pathname.replace(/\/+$/, '') + '?' + new URLSearchParams([...u.searchParams].filter(([k])=>!/^(utm_|yclid|gclid|fbclid|shopcode|erid|ref$)/i.test(k)).sort()).toString() + (u.hostname === "dobrycola-promo.ru" && u.pathname === "/" && u.hash.startsWith("#:~:text=") ? u.hash : "") } catch { return '' } }
const milkaX5Page='https://x5club.ru/milka_newyear'
const milkaX5Rules='https://x5club.ru/api/secure/lk-loyalty/docs/file/milka'
function correctOldMilkaLink(a) {
  // Before the next monitor refresh, correct only the known wrong document
  // on this specific public discovery. No dates, requirements or records change.
  if (!a.id.startsWith('auto-') || a.site!==milkaX5Page ||
      a.rules!=='https://x5club.ru/api/secure/lk-loyalty/docs/file/recommendation_technology.pdf') return a
  return {...a,rules:milkaX5Rules,
    title:['X5 Клуб','Х5 Клуб'].includes(a.title)?'Отмечайте нежность вместе':a.title}
}
function correctOldGurmanCard(a) {
  // The exact December 2026 legacy discovery used the default regional tab.
  // Correct the public cached feed immediately, without modifying personal
  // records, their participation, edited terms, or the source check date.
  if (a.id!=='auto-1ac4854e30efa04a3f8a' ||
      a.site!=='https://shopgurman.ru/iphonezakolbasu/' || a.source!==a.site ||
      a.rules!==a.site+'rules.html' || a.store!=='Мясной Гурман' ||
      a.buyStart!=='2026-12-01' || a.buyEnd!=='2026-12-27' ||
      a.min!=='600' || a.kind!=='Покупка или заказ' || a.region) return a
  return {...a,region:'Москва и Московская область',kind:'Карта лояльности',min:'800',
    product:'Любые товары в фирменных магазинах',
    loyalty:'Бонусная карта или привязанный номер телефона при каждой покупке',
    summary:'Москва и МО: 5 отдельных чеков, каждый от 800 ₽ после скидок (всего от 4 000 ₽). '+
      'Один чек — один шаг. Предъявляйте бонусную карту или называйте привязанный номер телефона. '+
      'Шаги учитываются автоматически. Только фирменные магазины; доставка не участвует. '+
      'Проверьте адрес магазина на сайте.',
    point:'Правила акции, пп. 2.2, 3.1–3.3, 6.1. Минимум покупки указан за один чек в Москве и МО.'}
}
function projectOldGurmanCard(a) {
  // For an untouched saved automatic snapshot, display the corrected terms in
  // derived views. Do not write to IndexedDB or alter the saved fingerprint.
  // An intentional personal edit remains the person's own record.
  return a.status && a.revision!==signature(a) ? a : correctOldGurmanCard(a)
}
const currentSeven = a => correctOldSeven(feed.monitor?.discovery?.items?.find(c => c.id===a.id && c.site===a.site))
const cutoffReached = a => sevenClosed(a,new Date(),currentSeven(a))
const catalog = () => {
  const verified = feed.catalog?.items || []
  const seen = new Set(verified.flatMap(a => [a.source,a.site,a.registration,a.rules]).filter(Boolean).map(officialPath))
  const found = (feed.monitor?.discovery?.items || []).map(correctOldSeven).filter(a => a.end && (!a.start || a.start <= today(a.zone)) && a.end >= today(a.zone) && (!(a.regEnd || a.buyEnd) || (a.regEnd || a.buyEnd) >= today(a.zone)) && a.site && !cutoffReached(a) && !seen.has(officialPath(a.site)))
  return [...verified, ...found.map(correctOldMilkaLink).map(correctOldGurmanCard)]
}
const personal = (id) => data.items.find((x) => x.id === id)
const find = (id) => personal(id) || catalog().find((x) => x.id === id)
const all = () => [
  ...data.items,
  ...catalog().filter((c) => !data.items.some((a) => same(a, c))),
]
const changed = (a) =>
  a.revision &&
  catalog().some((c) => c.id === a.id && a.revision !== signature(c))
const monitorEntries = (a) => ['rules', 'results'].map(kind => {
  const key = a.id + ':' + kind, entry = feed.monitor?.entries?.[key]
  const current = catalog().find(c => c.id === a.id)
  return entry && entry.url === (current || a)[kind] ? {...entry, key} : null
}).filter(Boolean)
const monitorAckKey = e => 'monitor_' + e.kind + '_' + e.changedAt + '_' + e.digest
const monitorChanges = a => monitorEntries(a).filter(e => e.changedAt && e.digest && !a.actions?.some(x => x.key === monitorAckKey(e) && x.done))
const monitoredChanged = a => a.status !== 'Архив' && monitorChanges(a).length > 0
const monitoredTitle = e => e.kind === 'rules' ? 'Изменился документ правил' : 'Изменилась страница с итогами'
const addButton = () => btn('add', icon('plus') + 'Добавить акцию', 'primary')
const detailButton = (a, label) => btn('detail', label, 'text', a.id)
const datesList = (a) =>
  Object.entries(dates)
    .map(([k, l]) => (a[k] ? l + ' — ' + a[k] : ''))
    .filter(Boolean)
    .concat(a.stages.map((s) => [s.name, s.draw, s.result].join(' / ')))
    .join(', ')
function notify(msg) {
  const el = dialog.open ? $('#notice') : $('#toast')
  el.textContent = msg
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => (el.textContent = ''), 4500)
}
function modal(title, body, saveTitle = '') {
  if (dialog.querySelector('[data-receipt-lookup]')) lookupController?.abort()
  if (!dialog.open) dialog.showModal()
  dialog.innerHTML = `<div class="row modalHead"><h2 id="modalTitle">${esc(title)}</h2>${btn('close', icon('close'), 'round', '', 'Закрыть')}</div><div role="alert" id="notice"></div>${saveTitle ? '<form autocomplete="off">' + body + '<button class="primary wide" type="submit">' + saveTitle + '</button></form>' : body}`
  dialog.scrollTop = 0
  dialog.querySelector('button').focus({ preventScroll: true })
}
function message() {
  $('#network').textContent = !navigator.onLine
    ? 'Без сети · учёт доступен на устройстве'
    : ready
      ? ''
      : ''
}
function render() {
  events = tasks(data)
  const alerts =
    events.filter((e) => e.attention).length +
    data.items.filter((a) => (changed(a) && a.status !== 'Архив') || monitoredChanged(a)).length
  $('header').innerHTML =
    btn(
      'home',
      '<span class="logo">' + icon('gift', 23) + '</span>Призолов <b>PRO</b>',
      'brand',
    ) +
    '<div class="inline">' +
    btn(
      'alerts',
      icon('bell', 22) + (alerts ? '<i>' + alerts + '</i>' : ''),
      'round',
      '',
      'Требуют внимания, ' + alerts,
    ) +
    btn('add', icon('plus', 23), 'round primary', '', 'Новая акция') +
    '</div>'
  $('nav').innerHTML = tabs
    .map((s, i) =>
      btn('nav', icon(symbols[i], 23) + s, tab === i ? 'on' : '', i),
    )
    .join('')
  $('nav .on').setAttribute('aria-current', 'page')
  main.innerHTML = [home, browse, browse, calendar, profile][tab]()
  message()
}
function go(n, f = {}) {
  shopOrigin = null
  dialog.close()
  tab = n
  filters = f
  render()
  window.scrollTo(0, 0)
}
function card(a) {
  const pictures = new Map([
    ['winter-combo-26', ['burger', 'orange']],
    ['magnit-ny-26', ['bag', 'pink']],
    ['korkunov-26', ['candy', 'lilac']],
  ])
  const [img, tone] = pictures.get(a.id) || ['ticket', 'mint']
  const text = [...new Set([a.brand, a.store].filter(Boolean))].join(' · ') || a.kind || 'Моя акция'
  const now = today(a.zone)
  const couponPhase = galamartCouponPhase(a,now)
  const registrationOnly = couponPhase!=='conditional' && a.buyEnd && a.buyEnd < now && a.regEnd && now <= a.regEnd
  return `<article class="card"><div class="row">${btn('detail', `<span class="tile ${tone}">${icon(img, 26)}</span><span class="grow"><small>${esc(text)}</small><strong>${esc(a.title)}</strong></span>`, 'cardTitle', a.id)}${btn('fav', icon('book'), a.fav ? 'favorite marked' : 'favorite', a.id, a.fav ? 'Убрать из избранного' : 'В избранное')}</div>
 <div class="row foot">${a.status ? badge(a.status, 'mint') : badge(a.kind || 'Вид не указан', tone)}<small>${icon('clock', 15)} ${due(a,currentSeven(a))}</small></div>
 ${couponPhase==='conditional' ? badge('Сначала уточни, есть ли купоны', 'lilac') : registrationOnly ? badge('Только регистрация чека', 'lilac') : ''}${isUnseen(a) ? badge('Не просмотрена','lilac') : ''}${a.id.startsWith('auto-') ? '<small>Найдена автоматически · условия могут требовать сверки</small>' : ''}${a.summary ? `<p class="muted">${esc(a.summary)}</p>` : ''}${a.awards ? `<p><b>Призы:</b> ${esc(a.awards)}</p>` : ''}${`<div class="actions">${a.status ? (states.slice(0,2).includes(a.status) ? btn('join', 'Участвую', 'soft', a.id) : a.kind==='Чек' && states.slice(2,4).includes(a.status) ? btn('quickReceipt', '+1 отправленный чек · ' + a.receipts.length, 'soft', a.id) : '') : btn('join', 'Участвую', 'soft', a.id)}${detailButton(a, 'Подробнее ' + icon('right', 15))}</div>`}</article>`
}
const cards = (list) => `<div class="cards">${list.map(card).join('')}</div>`
function eventRow(e, choose = false) {
  const label = e.done
    ? e.act.label
    : e.delta < 0
      ? e.kind === 'draw'
        ? 'Дата прошла'
        : e.kind === 'rules'
          ? 'Сверить'
          : e.kind === 'result'
            ? 'Пора проверить'
            : 'Просрочено'
      : e.delta === 0
        ? 'Сегодня'
        : e.delta === 1
          ? 'Завтра'
          : fmt(e.when, false)
  return `<div class="event">${choose ? `<input type="checkbox" name="ics" value="${events.indexOf(e)}" aria-label="Выбрать событие ${esc(e.title)}">` : ''}${btn('event', `<span class="grow">${badge(label, e.done ? 'mint' : e.delta <= 0 ? 'pink' : 'lilac')}<strong>${esc(e.title)}</strong><small>${esc([e.a.title, e.stage].filter(Boolean).join(' · '))}</small><small>${fmt(e.when)} · ${esc(e.a.zone === 'Europe/Moscow' ? 'МСК' : e.a.zone)}</small></span>${icon('right', 17)}`, 'cardTitle', events.indexOf(e))}</div>`
}
function attention() {
  const list = events.filter((e) => e.attention)
  const updates = data.items.filter((a) => (changed(a) && a.status !== 'Архив') || monitoredChanged(a))
  return updates.length + list.length
    ? head(
        'Требуют внимания',
        btn('alerts', 'Все ' + (list.length + updates.length), 'text'),
      ) +
        updates
          .map((a) => detailButton(a, (monitoredChanged(a) ? 'Изменился источник · ' : 'Изменения в каталоге · ') + esc(a.title)))
          .join('') +
        list
          .slice(0, 4)
          .map((e) => eventRow(e))
          .join('')
    : ''
}
// Viewing a public campaign never creates a personal participation record.
const viewedKey = 'prizolov.catalog.viewed.v1'
let viewed = new Set()
try { const ids = JSON.parse(localStorage.getItem(viewedKey) || '[]'); if (Array.isArray(ids)) viewed = new Set(ids.filter(x=>typeof x==='string').slice(-3000)) } catch {}
const isUnseen = a => !a.status && !viewed.has(a.id)
function markViewed(id) {
  viewed.add(id)
  try { localStorage.setItem(viewedKey, JSON.stringify([...viewed].slice(-3000))) } catch {}
}
function prizeCenter() {
  const active = data.items.filter(a=>states.slice(2,4).includes(a.status))
  const ids = new Set(active.map(a=>a.id))
  const pending = events.filter(e=>ids.has(e.a.id) && e.kind==='result' && !e.done)
  const due = pending.filter(e=>e.delta<=0), later = pending.filter(e=>e.delta>0)
  const unknown = active.filter(a=>!a.stages.some(s=>s.result) && !events.some(e=>e.a.id===a.id && e.kind==='result' && !e.done))
  const rows = list => list.map(e=>'<div class="panel">'+eventRow(e)+
    '<div class="actions">'+link(e.a.results || e.a.site || e.a.source,'Открыть источник')+
    (e.delta<=0 ? btn('resultTomorrow','Проверить завтра','soft',events.indexOf(e)) : '')+'</div></div>').join('')
  return head('Пора проверить · '+due.length)+(rows(due)||empty('Нет срочных проверок'))+
    head('Ожидаем · '+later.length)+(rows(later)||empty('Нет запланированных проверок'))+
    head('Дата неизвестна · '+unknown.length)+unknown.map(a=>'<div class="panel">'+detailButton(a,esc(a.title))+link(a.results || a.site || a.source,'Уточнить у организатора')+'</div>').join('')+
    '<p class="muted">Напоминание не означает публикацию победителей. Проверяйте оригинальный источник.</p>'
}
let lookupController
function receiptLookup() {
  lookupController?.abort()
  modal('Проверить чек',`<section class="receipt-lookup" data-receipt-lookup>
    <p>Подберём возможные акции по товарам в чеке. Фото и текст не отправляются и не сохраняются.</p>
    <div class="actions">${btn('pickLookupPhoto','Снять чек','soft','camera')}${btn('pickLookupPhoto','Фото из галереи','soft','gallery')}</div>
    <input type="file" id="lookup-camera" data-lookup-photo accept="image/*" capture="environment" hidden>
    <input type="file" id="lookup-gallery" data-lookup-photo accept="image/*" hidden>
    <p data-lookup-status role="status" aria-live="polite"></p>
    <label>Текст чека<textarea data-lookup-text rows="6" maxlength="16000" placeholder="Вставьте текст или напишите названия, каждый товар с новой строки" autocomplete="off" spellcheck="false"></textarea></label>
    <details><summary>Уточнить магазин или дату покупки</summary>
      ${select('lookupStore','Магазин','', [['','Определить по тексту'],...receiptStores])}
      ${field('lookupDate','Дата покупки','','date')}
    </details>
    ${btn('matchReceipt','Найти акции','primary wide')}
    <div data-lookup-results aria-live="polite"></div>
  </section>`)
}
function compareReceipt() {
  const panel=$('[data-receipt-lookup]')
  if (!panel) return
  const get = selector => panel.querySelector(selector).value
  const value=get('[data-lookup-text]').trim()
  const out=panel.querySelector('[data-lookup-results]')
  if (!value) {
    out.textContent='Добавьте фото или вставьте текст с товарами.'
    return
  }
  const {matches,covered,receiptDate,receiptStore,rejected}=matchReceiptPromos(value,catalog(),{
    date:get('[name=lookupDate]'),store:get('[name=lookupStore]'),
  })
  if (rejected) { out.textContent=rejected; return }
  const info='Проверены товарные признаки для '+covered+' акций. Магазин: '+(receiptStore || 'не определён')+'. Дата покупки: '+(receiptDate || 'не определена')+'.'
  out.innerHTML='<p class="muted">'+esc(info)+'</p>'+(!receiptDate ? '<p class="muted">Для более ранней покупки уточните дату.</p>' : '')+(matches.length
    ? '<h3>Возможные совпадения</h3><p>Это подсказки, не подтверждение участия. Сверьте точный товар, количество, сумму по нужным позициям, сроки и условия в правилах.</p>'+
      matches.map(({campaign:a,evidence})=>'<section class="panel"><h4>'+esc(a.title)+'</h4>'+
        (a.product ? '<p><small>'+esc(a.product)+'</small></p>' : '')+
        (a.min ? '<p><small>Порог из карточки: '+esc(amount(a.min))+'. Сверьте, к каким товарам он относится.</small></p>' : '')+
        '<small>Найдено в строках чека:</small>'+
        evidence.map(line=>'<p class="receipt-evidence">'+esc(line)+'</p>').join('')+
        '<div class="actions">'+link(a.rules || a.site,a.rules ? 'Правила организатора' : 'Сайт организатора','soft')+detailButton(a,'Открыть акцию')+'</div></section>').join('')
    : '<p>По проверенным товарам совпадений нет. Остальные акции пока не проверяются; проверьте текст или откройте каталог.</p>')
}
async function recogniseLookupPhoto(input) {
  const file=input.files?.[0],panel=input.closest('[data-receipt-lookup]')
  if (!file || !panel) return
  input.value=''
  lookupController?.abort()
  const controller=lookupController=new AbortController()
  const report=panel.querySelector('[data-lookup-status]'),area=panel.querySelector('[data-lookup-text]')
  const draft=area.value, active=()=>dialog.open && panel.isConnected && !controller.signal.aborted
  report.textContent='Читаем фото на устройстве…'
  try {
    const {readReceiptText}=await import('./receipt-ocr.js')
    const value=await readReceiptText(file,{signal:controller.signal,onProgress:p=>{
      if(active()) report.textContent='Читаем фото на устройстве… '+Math.round(Math.max(0,Math.min(1,p))*100)+'%'
    }})
    if (!active()) return
    if (area.value!==draft) {
      report.textContent='Ваши изменения оставлены. Чтобы прочитать фото, выберите его ещё раз.'
      return
    }
    const recognised=String(value || '').trim().slice(0,16000)
    if (!recognised) {
      report.textContent='Текст не читается. Попробуйте другое фото или вставьте текст.'
      return
    }
    area.value=recognised
    panel.querySelector('[data-lookup-results]').textContent=''
    report.textContent='Проверьте распознанный текст и нажмите «Найти акции».'
  } catch {
    if (active()) report.textContent='Фото не удалось прочитать. Попробуйте чёткий снимок или вставьте текст. Для первой загрузки распознавания нужен интернет.'
  }
}
// A store visit is a view over the existing catalog and local records.
// Choosing a shop or typing a product must not enroll a user or create a receipt.
let shopVisit = {store:'', query:''}
let shopOrigin = null, shopPlan = null
const shopWords = value => String(value || '').normalize('NFKC').toLocaleLowerCase('ru')
  .replace(/ё/g,'е').replace(/[^\p{L}\p{N}]+/gu,' ').trim()
const shopCount = n => n+' '+(n%10===1 && n%100!==11 ? 'акция' :
  n%10>=2 && n%10<=4 && !(n%100>=12 && n%100<=14) ? 'акции' : 'акций')
const shelfWords = value => shopWords(value).replace(/\bpicnic\b/g,'picnic пикник')
const skuMatches = (p, words) => words.every(w=>shelfWords(p.name+' '+p.size).includes(w))
function automaticShelf(a, words) {
  const r=a.shopEvidence
  if (!r) return ''
  const x5=r.source===x5ShelfSource
  const where=x5?'правилах Х5 Клуба':r.source.includes('probnick.ru')?'открытой копии правил':'правил сети'
  const source=link(r.source,'Источник данных','text shelf-rules')
  if (r.status!=='ok') return '<small class="shelf-source">Автопроверка '+(x5?'правил Х5 Клуба':where)+
    (r.status==='review'?' требует сверки.':' недоступна.')+' Перед покупкой сверьте условия.</small>'
  const old=Date.now()-Date.parse(r.checkedAt)>2*86400000
  if (x5) return '<div class="shelf-automatic"><small>Найдено в правилах Х5 Клуба · '+esc(dateLocal(r.checkedAt))+
    (old?' · перед покупкой сверьте актуальность':'')+'</small>'+
    '<p class="shelf-steps">До покупки войдите через Х5 ID и активируйте участие на сайте акции. Купите от '+r.minimumUnits+
    ' шт. в одном чеке с той же картой Х5 Клуба. Подходят магазин «Перекрёсток» и его доставка.</p>'+
    source+link(a.site,'Открыть страницу акции','text shelf-rules')+'</div>'
  const exact=words.length ? r.products.filter(p=>skuMatches(p,words)) : []
  const list=(exact.length?exact:r.products).map(p=>'<li>'+esc(p.name)+' · <b>'+esc(p.size)+'</b></li>').join('')
  return '<div class="shelf-automatic"><small>Найдено в '+where+' · '+esc(dateLocal(r.checkedAt))+
    (old?' · перед покупкой сверьте актуальность':'')+'</small>'+
    (words.length && !exact.length?'<small>По запросу найдено название акции или общий перечень, не точная позиция.</small>':'')+
    '<p class="shelf-steps">В «Бристоле»: «Конкурсы» → «Участвовать». Купите от '+r.minimumUnits+
    ' шт. из списка и предъявите ту же карту. Чек загружать не нужно.</p>'+
    '<details class="shelf-other"'+(exact.length?' open':'')+'><summary>Точные позиции · '+(exact.length||r.products.length)+
    '</summary><ul>'+list+'</ul></details>'+source+'</div>'
}
function x5MilkaAppendix(a, store) {
  if (a.site!==milkaX5Page || a.rules!==milkaX5Rules) return ''
  // The store-specific appendices differ; do not treat brand-wide or Bristol
  // assortments as proof of a qualifying product.
  const page=store==='Пятёрочка'?17:store==='Перекрёсток'?19:0
  return page ? link(a.rules+'#page='+page,'Список товаров: '+store,'text shelf-rules') : ''
}
function shelfCard(a, store, words, deadline) {
  // Plain catalog product text remains readable by older versions and backups.
  const [name, ...lines]=String(a.product || a.brand || a.title).split('\n')
  const variants=a.shopEvidence?.status==='ok' ? [] : lines.filter(line=>/^• /.test(line))
  const notes=a.shopEvidence?.status==='ok'?'':lines.filter(line=>line && !variants.includes(line)).join(' ')
  const extra=notes ? '<details class="shelf-other"'+(words.length && words.every(w=>shopWords(notes).includes(w))?' open':'')+
    '><summary>Ещё товары этой акции</summary><small>'+esc(notes)+'</small></details>' : ''
  return '<article class="shelf-card"><button type="button" class="shop-row" data-a="shopDetail" data-shop-store="'+esc(store)+'" data-k="'+esc(a.id)+'">'+
    '<span class="shop-copy"><small class="shelf-kind">'+esc(a.kind)+'</small><strong>'+esc(a.shopEvidence?.status==='ok' ? (a.shopEvidence.scope==='x5-brand'? 'Вся продукция «'+a.shopEvidence.brand+'»':'Товары из правил акции') : name)+'</strong>'+
    variants.map(v=>'<span class="shelf-variant">'+esc(v)+'</span>').join('')+'<span>'+esc(a.title)+'</span></span>'+icon('right',18)+'</button>'+
    '<div class="shelf-terms">'+(!a.product ? '<small>Точный перечень проверьте в условиях акции.</small>' : '')+
    (a.shopEvidence?.status==='ok'?'':'<p>'+esc(a.summary || 'Порядок участия уточните в условиях акции.')+'</p>')+
    '<small>'+esc(deadline(a))+'</small>'+(a.shopNotice ? '<small>'+esc(a.shopNotice)+'</small>' : '')+extra+
    x5MilkaAppendix(a,store)+automaticShelf(a, words)+(a.shopEvidence?.status==='ok'?'':link(a.rules || a.site || a.source, a.rules?'Правила акции':'Источник условий','text shelf-rules'))+'</div></article>'
}
function shoppingResults(plan) {
  const {store,query} = shopVisit, words = shopWords(query).split(' ').filter(Boolean)
  const target = plan.groups.find(g=>g.store===store)
  const narrowed = Boolean(target || words.length)
  const shown = plan.groups.filter(g=>!target || g===target || (target.receiptStore && g.unrestricted))
    .map(g=>({...g,items:g.items.filter(a=>{
      const text=shopWords([a.title,a.brand,a.product,a.summary].filter(Boolean).join(' '))
      return words.every(w=>text.includes(w)) || Boolean(a.shopEvidence?.products?.some(p=>skuMatches(p,words)))
    })})).filter(g=>g.items.length)
  const n = new Set(shown.flatMap(g=>g.items.map(a=>a.id))).size
  const deadline = a => [
    a.min ? 'От '+a.min+' ₽' : '',
    a.buyEnd ? 'Купить до '+fmt(a.buyEnd,false) : 'Срок покупки уточнить',
    a.regEnd && !(a.kind==='Карта лояльности' && a.regEnd===a.buyEnd) ? 'Регистрация до '+fmt(a.regEnd,false) : '',
  ].filter(Boolean).join(' · ')
  const rows = shown.map(({store:group,receiptStore,unrestricted,items}) => {
    const actualStore = unrestricted && target?.receiptStore ? target.receiptStore : receiptStore
    return '<details class="shop-group"'+(narrowed || plan.groups.length===1?' open':'')+'><summary><span>'+esc(group)+'</span><small>'+items.length+'</small></summary><div class="shop-rows">'+items.map(a=>shelfCard(a,actualStore,words,deadline)).join('')+'</div></details>'
  }).join('')
  const overlaps = plan.overlapGroups
  const matches = !narrowed && overlaps.length ? '<details class="shop-overlaps"><summary>Возможные пересечения <small>'+overlaps.length+'</small></summary><p class="muted shop-note">Совпадают бренды и допустимые магазины. Сверьте товары и правила каждой акции: один чек не обязательно подходит для всех.</p>'+overlaps.map(({brand,items}) =>
    '<div class="shop-match"><strong>'+esc(brand)+' <small>· '+items.length+' акц.</small></strong>'+items.map(a=>'<button type="button" class="shop-row" data-a="detail" data-k="'+esc(a.id)+'"><span class="shop-copy"><span>'+esc(a.title)+'</span><small>'+esc(a.store || 'Магазин уточнить')+'</small></span>'+icon('right',16)+'</button>').join('')+'</div>'
  ).join('')+'</details>' : ''
  return '<div class="shop-heading"><h3>Что купить сейчас</h3><small role="status">'+shopCount(n)+'</small></div>'+
    (rows || empty(narrowed?'По этим условиям ничего не найдено. Попробуйте другое название или магазин.':'Нет подходящих акций с данными о покупке.'))+matches
}
function buildShopPlan() {
  const current=new Map(catalog().map(a=>[a.id,a]))
  return shoppingPlan(all().filter(a=>!cutoffReached(a)).map(saved=>{
    const gurman=projectOldGurmanCard(saved)
    const a=gurman!==saved ? {...gurman,shopNotice:'Уточнённые условия. Ваша запись не изменена.'} : shoppingSnapshot(saved,current.get(saved.id))
    const r=feed.monitor?.shopping?.[a.id]
    if (!r || r.source!==a.rules || (saved.status && saved.revision!==signature(saved)) ||
      (r.source===x5ShelfSource ? (a.store!=='Перекрёсток' || a.site!=='https://x5club.ru/danissimo_sparkle') : a.store!=='Бристоль') || a.kind!=='Карта лояльности' ||
      (r.status==='ok' && (r.buyStart!==a.buyStart || r.buyEnd!==a.buyEnd))) return a
    return {...a,shopEvidence:r,
      product:r.scope==='x5-brand' ? 'Вся продукция «'+r.brand+'»' : (a.product || (r.status==='ok'?'Товары из правил акции':''))}
  }))
}
function shopping() {
  const plan=shopPlan=buildShopPlan()
  if (!plan.groups.some(g=>g.store===shopVisit.store)) shopVisit.store=''
  const shops=plan.groups.map(g=>g.store).sort((a,b)=>a.localeCompare(b,'ru'))
  return '<div class="shopping-menu">'+select('shopStore','В каком магазине?',shopVisit.store,[['','Все магазины'],...shops])+
    '<label>Товар или бренд<input type="search" name="shopQuery" enterkeyhint="search" placeholder="Например, Picnic" maxlength="120" value="'+esc(shopVisit.query)+'"></label>'+
    '<div class="shop-results">'+shoppingResults(plan)+'</div></div>'
}
function refreshShoppingView() {
  const menu=dialog.querySelector('.shopping-menu')
  if (!menu || !dialog.open) return
  const picker=menu.querySelector('[name="shopStore"]')
  const plan=shopPlan=buildShopPlan()
  const shops=plan.groups.map(g=>g.store).sort((a,b)=>a.localeCompare(b,'ru'))
  if (!shops.includes(shopVisit.store)) shopVisit.store=''
  if (shops.length+1!==picker.options.length || shops.some((x,i)=>x!==picker.options[i+1]?.value)) {
    picker.replaceChildren(new Option('Все магазины',''),...shops.map(x=>new Option(x,x)))
  }
  picker.value=shopVisit.store
  const results=menu.querySelector('.shop-results')
  const open=new Set([...results.querySelectorAll('.shop-group[open] > summary > span')].map(e=>e.textContent))
  results.innerHTML=shoppingResults(plan)
  for (const group of results.querySelectorAll('.shop-group')) {
    if (open.has(group.querySelector('summary > span').textContent)) group.open=true
  }
}
function updateShopResults(el) {
  if (!el.closest('.shopping-menu')) return
  if (el.name==='shopStore') shopVisit.store=el.value
  else if (el.name==='shopQuery') shopVisit.query=el.value
  else return
  if (shopPlan.groups.some(g=>g.items.some(cutoffReached))) return refreshShoppingView()
  dialog.querySelector('.shop-results').innerHTML=shoppingResults(shopPlan)
}
const savingDay = new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'long',timeZone:'Europe/Moscow'})
const savingRubles = n => n.toLocaleString('ru-RU')+' ₽'
function savingCoupon(code, source) {
  return '<div class="saving-coupon"><span>Промокод <code>'+esc(code)+'</code></span>'+
    btn('copyCoupon','Скопировать','soft',source+'|'+code,'Скопировать промокод '+code)+
    '<label class="saving-code-fallback" hidden>Скопируйте выделенный код вручную'+
    '<input type="text" value="'+esc(code)+'" readonly spellcheck="false" autocomplete="off"></label></div>'
}
async function copySavingCoupon(el) {
  const box=el?.closest('.savings-menu .saving-coupon')
  const code=box?.querySelector('code')?.textContent
  if (!code || !box.isConnected || !dialog.open) return
  const fallback=box.querySelector('.saving-code-fallback')
  try {
    await navigator.clipboard.writeText(code)
    if (!box.isConnected || !dialog.open) return
    fallback.hidden=true
    notify('Промокод скопирован')
  } catch {
    // Embedded/insecure browsers may deny the clipboard. Keep the exact code
    // accessible as selectable text, without claiming that copying worked.
    if (!box.isConnected || !dialog.open) return
    fallback.hidden=false
    const input=fallback.querySelector('input')
    input.focus({preventScroll:true})
    input.select()
    input.setSelectionRange(0,input.value.length)
  }
}
let savingsSection='stores', restaurantMode='all', savingsKind='all'
const savingsKinds={all:'Все',products:'Цены на товары',coupons:'Промокоды'}
const restaurantModes={all:'Все',delivery:'Доставка',pickup:'Самовывоз',venue:'В заведении'}
const savingsSwitch=(action, options, current, label)=>'<div class="saving-switches" role="group" aria-label="'+esc(label)+'">'+
  Object.entries(options).map(([key,title])=>'<button class="chip" type="button" data-a="'+action+'" data-k="'+key+
    '" aria-pressed="'+(key===current)+'">'+title+'</button>').join('')+'</div>'
function newsletterSavings() {
  const f=yakitoriyaNewsletter(restaurantMode)
  if (!f) return ''
  return '<article class="saving-card"><div class="row">'+badge('Доставка','mint')+'<small>Якитория · персональный код</small></div>'+
    '<h3>Ролл «Калифорния» за подписку</h3><p>К доставке от <b>'+savingRubles(f.min)+'</b> через сайт или приложение. До 31 декабря включительно (МСК).</p>'+
    '<small>Код пришлют после подтверждения подписки на рассылку. Один раз; с другими скидками не суммируется. Проверьте доставку по своему адресу.</small>'+
    '<div class="saving-foot">'+link(f.rules,'Правила ресторана','soft')+link(f.site,'Форма на сайте','text')+
    '<small>Условия проверены вручную.</small></div></article>'
}
function restaurants() {
  const feedSlice=feed.monitor?.savings?.restaurants
  const offers=activeRestaurants(feedSlice,restaurantMode)
  const rows=offers.map(({url,f,verifiedAt,status})=>{
    const merchant={
      'delivery-gift':'Суши Пати','pati-hours':'Суши Пати','up-birthday':'UP SUSHI',
      'deluxe-second':'Deluxe Pizza','pirogi-bundle':'Пироги родной Осетии','niyama-pickup':'Нияма','niyama-first':'Нияма','sad-delivery':'Белый сад','sad-birthday':'Белый сад',
    }[f.type] || 'СУШИСЕТ'
    const schedule=restaurantSchedule(f)
    const headline={
      'first-gift':'Филадельфия в подарок','pickup-gift':'Калифорния в подарок',
      'delivery-gift':'Пицца «Маргарита» в подарок','happy-hours':'−'+f.percent+'% · счастливые часы',
      'pati-hours':'−'+f.percent+'% · скидка в будни','up-birthday':'−'+f.percent+'% в день рождения',
      'deluxe-second':'−'+f.percent+'% на вторую пиццу '+f.size+' см','pirogi-bundle':'Пирог в подарок','niyama-pickup':'−'+f.percent+'% на самовывоз','niyama-first':'−'+f.percent+'% на первую доставку',
      'sad-delivery':'−'+f.percent+'% на заказ с доставкой','sad-birthday':'−'+f.percent+'% имениннику',
    }[f.type]
    const terms={
      'first-gift':'Только первый заказ в приложении. Один раз на номер телефона. Гарниры не входят; с другими промокодами не суммируется.',
      'pickup-gift':'Заказ на сайте или в приложении. Соус, имбирь и васаби к подарку не входят; с другими промокодами не суммируется.',
      'delivery-gift':'Только доставка через приложение после регистрации. Один раз; с другими предложениями не суммируется.',
      'happy-hours':'Только в приложении: роллы, запечённые роллы и суши. Не действует на предзаказ после окончания этих часов. С другими акциями не суммируется.',
      'pati-hours':'Заказ на сайте, по телефону или в приложении ресторана. Не действует на сеты, роллы, суши, соусы и напитки, а также при заказе через сторонние сервисы. Не суммируется с акциями и подарками.',
      'up-birthday':'Сообщите дату рождения администратору и покажите документ. Дату в программе вводят один раз. Скидка не суммируется с другими акциями и промокодами.',
      'deluxe-second':'Добавьте минимум две пиццы; одна должна быть '+f.size+' см. Скидка только на одну пиццу '+f.size+' см. Без XXL, половинок и совмещения с другими акциями.',
      'sad-delivery':'Скидка на заказ от указанной суммы. Ресторан указывает бесплатную доставку в Котельники; уточните условия и адрес при заказе.',
      'sad-birthday':'В ресторане, на компанию до '+f.maxPeople+' человек. Подтвердите детали у ресторана.',
      'niyama-first':'Только первый заказ в приложении «Нияма». С другими скидками и спецпредложениями не суммируется.',
      'niyama-pickup':'Выберите «Самовывоз» и точку в Люберцах. Проверьте итог в корзине.',
      'pirogi-bundle':'Не суммируется с другими скидками и акциями. Какой пирог в подарок, уточните при заказе.',
    }[f.type]
    const where=f.mode==='unknown'?'Способ получения уточняйте':restaurantModes[f.mode]
    const minimum=f.type==='deluxe-second'?'От <b>'+f.quantity+' пицц</b>':
      f.type==='pirogi-bundle'?'При покупке <b>'+f.quantity+' пирогов</b>':f.min?'Заказ от <b>'+savingRubles(f.min)+'</b>':''
    const dateLine=f.type==='deluxe-second'?'Вс–Чт · часы не указаны':
      (f.type==='pati-hours'?'Пн–Пт, ':'Пн–Чт, ')+esc(f.from||'')+'–'+esc(f.until||'')+' (МСК)'
    const window=schedule?'<small>'+dateLine+'</small>'+
      '<small>'+(schedule.open?(f.type==='deluxe-second'?'Сегодня по графику':'Сейчас по графику'):'Ближайшее по графику'+(schedule.next?': '+esc(schedule.next):''))+'</small>':''
    return '<article class="saving-card"><div class="row">'+badge(where,'mint')+'<small>'+merchant+'</small></div>'+
      '<h3>'+headline+'</h3>'+(minimum?'<p>'+minimum+'</p>':'')+(f.code?savingCoupon(f.code,url):'')+window+
      (f.type==='pati-hours'?'<small>В праздники не действует.</small>':'')+
      (f.type==='deluxe-second'?'<small>Сайт или приложение. Доставка в Котельники есть, способ получения со скидкой уточните.</small>':'')+
      (f.type==='pirogi-bundle'?'<small>Район м. Котельники. Срок не указан.</small>':'')+
      (f.type==='sad-birthday'?'<small>Белая Дача, дом 2.</small>':'')+
      (f.type==='niyama-pickup'?'<small>Люберцы, Новорязанское шоссе, 7 · рядом с м. Котельники. Это самовывоз, не доставка.</small>':'')+
      (f.type==='up-birthday'?'<small>В день рождения, за '+f.before+' дн. до и '+f.after+' дн. после.</small>':'')+
      (f.mode==='delivery'?'<small>Точную зону и итог проверьте по адресу у ресторана.</small>':'')+
      (status==='ok'?'':'<small class="saving-uncertain">Сохранённые правила: источник не ответил.</small>')+
      '<details><summary>Условия</summary><p>'+terms+'</p></details>'+
      '<div class="saving-foot">'+link(url,'Правила ресторана','soft')+
      (f.type==='niyama-pickup'?link('https://niyama.ru/restaurants/lyubertsy/','Точка у метро','text'):'')+'<small>Проверено '+esc(dateLocal(verifiedAt))+'</small></div></article>'
  }).join('')
  const loyalty=chibbisSavings()+newsletterSavings()
  const emptyInfo=restaurantMode==='venue'?'Подтверждённых скидок в заведениях пока нет.':
    restaurantMode==='all'?'Подтверждённых предложений ресторанов пока нет.':'Для этого способа заказа пока нет подтверждённых предложений.'
  const statuses=Object.values(feedSlice?.sources || {})
  const notice=!feedSlice?'Автопоиск ещё не проверил рестораны.':statuses.length && statuses.every(s=>s!=='ok')?
    'Источники не ответили или условия требуют сверки.':statuses.some(s=>s!=='ok')?
    'Не все источники ответили или подтвердили условия.':feedSlice?.entries.some(r=>r.status==='review')?
    'Показываем только предложения с однозначными условиями.':''
  return '<section class="restaurant-savings"><h3>Котельники</h3>'+
    '<small>Местные заведения и доставка в Котельники.</small>'+
    savingsSwitch('restaurantMode',restaurantModes,restaurantMode,'Способ заказа')+
    (!rows && !loyalty && notice?'<div class="info" role="status">'+notice+'</div>':'')+
    (rows+loyalty||'<div class="saving-empty"><strong>'+emptyInfo+'</strong></div>')+
    ((rows || loyalty) && notice?'<small role="status">'+notice+'</small>':'')+
    '<div class="saving-official"><small>Официальные страницы ресторанов</small>'+
    (restaurantMode==='venue'?
      link('https://www.xn----7sbbh4bxaammk1b0e.xn--p1ai/','Меню «Царь Востока»','text')+
      link('https://upsushi.ru/kotelniki/landing/promotions','Акции UP SUSHI','text')+
      link('https://upsushi.ru/kotelniki/landing/rest','Адреса залов UP SUSHI','text'):
      link('https://kotelniki.setsushi.ru/promos','Акции СУШИСЕТ','text')+
      link('https://sushipati.ru/actions','Акции Суши Пати','text')+
      link('https://deluxe.pizza/actions','Акции Deluxe Pizza','text'))+'</div></section>'
}

function chibbisSavings() {
  const data=feed.monitor?.savings?.chibbis, rows=activeChibbis(data)
  if (restaurantMode!=='all' && restaurantMode!=='delivery' || !rows.length) return ''
  return '<article class="saving-card saving-da"><div class="row">'+badge('За баллы','mint')+'<small>Чиббис · доставка</small></div>'+
    '<h3>Блюдо за баллы к заказу</h3><p>Нужны баллы Чиббис. Выбери блюдо в корзине; доступность и сумма заказа зависят от адреса.</p>'+
    '<details><summary>Рестораны и минимальные суммы · '+rows.length+'</summary><ul>'+rows.map(r=>
      '<li class="saving-da-item"><strong>'+esc(r.name)+'</strong> · от '+esc(savingRubles(r.basket))+'</li>').join('')+'</ul></details>'+
    '<div class="saving-foot">'+link(chibbisDirectory,'Рестораны в Котельниках','soft')+
    '<small>Проверено '+esc(dateLocal(data.verifiedAt))+'</small></div></article>'
}
function daSavings(snapshot) {
  const da=snapshot?.da, rows=activeDa(da)
  if (!rows.length) return ''
  const money=k=>(k/100).toLocaleString('ru-RU',{minimumFractionDigits:2,maximumFractionDigits:2})+' ₽'
  const line=o=>'<li class="saving-da-item"><strong>'+esc(o.name)+'</strong><span>'+esc(o.pack)+'</span><br>'+
    '<b>'+esc(money(o.priceKop))+'</b>'+ (o.wasKop? ' <del>'+esc(money(o.wasKop))+'</del>':'')+
    ' · до '+esc(savingDay.format(new Date(o.endAt)))+'</li>'
  const list=a=>'<ul>'+a.map(line).join('')+'</ul>'
  return '<article class="saving-card saving-da"><div class="row">'+badge('Каталог','mint')+'<small>ДА! · Котельники</small></div>'+
    '<h3>Акции «ДА!»</h3><p>Цены из каталога сети, пока товар есть. Уточните наличие и цену в магазине.</p>'+
    (da.status==='ok'?'':'<small class="saving-uncertain">Сохранённый каталог. Повторная проверка не удалась.</small>')+
    list(rows.slice(0,4))+(rows.length>4?'<details><summary>Ещё '+(rows.length-4)+' из каталога</summary>'+list(rows.slice(4))+'</details>':'')+
    '<details><summary>Магазины в Котельниках</summary><ul>'+da.shops.map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul></details>'+
    '<div class="saving-foot">'+link(daSavingsDirectory,'Каталог «ДА!»','soft')+
    link(daShopDirectory,'Адреса магазинов «ДА!»','text')+'<small>Проверено '+esc(dateLocal(da.verifiedAt))+'</small></div></article>'
}
function vvBulkSavings(snapshot) {
  const catalog=snapshot?.vvBulk, rows=activeVvBulk(catalog)
  if (!rows.length) return ''
  const money=k=>(k/100).toLocaleString('ru-RU',{maximumFractionDigits:2})+' ₽'
  const line=o=>'<li class="saving-da-item"><strong>'+link('https://vkusvill.ru'+o.path,o.name,'text')+'</strong>'+
    (o.pack?'<span>'+esc(o.pack)+'</span>':'')+'<br><b>'+esc(money(o.priceKop))+'/'+esc(o.unit)+'</b> <del>'+esc(money(o.wasKop))+'</del>'+
    '<small>От '+esc((o.minimum100/100).toLocaleString('ru-RU'))+' '+esc(o.unit)+' · до '+esc(savingDay.format(new Date(o.endAt)))+(o.onlineOnly?' · только онлайн':'')+'</small></li>'
  const list=a=>'<ul>'+a.map(line).join('')+'</ul>'
  return '<article class="saving-card saving-da"><div class="row">'+badge('Каталог','mint')+'<small>ВкусВилл · Котельники</small></div>'+
    '<h3>Больше — выгодней</h3><p>Цена за штуку или килограмм при покупке указанного количества одного товара. Наличие и итоговую цену проверьте по адресу.</p>'+
    (catalog.status==='ok'?'':'<small class="saving-uncertain">Сохранённый каталог. Повторная проверка не удалась.</small>')+
    list(rows.slice(0,4))+(rows.length>4?'<details><summary>Ещё '+(rows.length-4)+' из каталога</summary>'+list(rows.slice(4))+'</details>':'')+
    '<div class="saving-foot">'+link(vvBulkDirectory,'Условия ВкусВилла','soft')+
    link(vvLocalShop,'Магазин на Кузьминской, 17','text')+'<small>Проверено '+esc(dateLocal(catalog.verifiedAt))+'</small></div></article>'
}
function savings() {
  const tabs=savingsSwitch('savingsSection',{stores:'Магазины',food:'Рестораны'},savingsSection,'Раздел экономии')
  if (savingsSection==='food') return '<div class="savings-menu">'+tabs+restaurants()+'</div>'
  const snapshot=feed.monitor?.savings
  const offers=activeSavings(snapshot)
  const status=snapshot?.status
  const banner=status==='blocked'
    ? 'Источник не разрешил автоматическую проверку.'
    : status==='unavailable' ? 'Источник не ответил. Проверим при следующем обновлении.'
    : !snapshot ? 'Автопоиск ещё не проверил источники.' : ''
  const renderOffer=({url,facts:f,verifiedAt,status:itemStatus})=>{
    const stale=itemStatus==='ok'?'':'<small class="saving-uncertain">Сохранённые правила. Повторная проверка не удалась.</small>'
    if (f.kind==='vv-first') return '<article class="saving-card"><div class="row">'+badge('Промокод','mint')+'<small>ВкусВилл · доставка</small></div>'+
      '<h3>'+savingRubles(f.discount)+' скидки на первую доставку</h3>'+
      '<p>При заказе от <b>'+savingRubles(f.basket)+'</b></p>'+savingCoupon(f.code,url)+
      '<small>Срок не указан. Проверьте применение при оформлении.</small>'+stale+
      '<div class="saving-foot">'+link(url,'Промокоды ВкусВилла','soft')+'<small>Проверено '+esc(dateLocal(verifiedAt))+'</small></div></article>'
    if (f.kind==='metro-first') return '<article class="saving-card"><div class="row">'+badge('Промокод','mint')+'<small>METRO · доставка</small></div>'+
      '<h3>−'+f.percent+'% на первую доставку</h3>'+
      '<p>До <b>'+savingRubles(f.cap)+'</b> скидки</p>'+savingCoupon(f.code,url)+
      '<small>Минимум зависит от адреса. Срок не указан.</small>'+stale+
      '<details><summary>Условия</summary><p>Для новых клиентов на сайте или в приложении METRO. Самовывоз и касса не участвуют. Есть исключения по товарам; с другими скидками код не суммируется.</p></details>'+
      '<div class="saving-foot">'+link(url,'Правила METRO','soft')+'<small>Проверено '+esc(dateLocal(verifiedAt))+'</small></div></article>'
    const dates='<small>С '+savingDay.format(new Date(f.startAt))+' до '+savingDay.format(new Date(f.endAt))+' включительно (МСК)</small>'
    if (f.kind==='magnit-first') {
      const appOnly=f.profile==='app-formats'
      return '<article class="saving-card"><div class="row">'+badge('Промокод','mint')+'<small>Магнит · первый онлайн-заказ</small></div>'+
       '<h3>'+(appOnly?'−'+f.percent+'%, максимум ':'Скидка до ')+savingRubles(f.cap)+'</h3><p>На первый заказ от <b>'+savingRubles(f.basket)+'</b>'+
       (appOnly?' в приложении.':' на сайте или в приложении.')+'</p>'+savingCoupon(f.code,url)+dates+stale+
       '<small>'+(appOnly?'Один раз. Только «Экспресс», «Мигом» и «Косметик».':'Гипермаркеты не участвуют.')+
       ' Проверьте применение к своему адресу.</small>'+
       '<div class="saving-foot">'+link(url,'Правила Магнита','soft')+'<small>Проверено '+esc(dateLocal(verifiedAt))+'</small></div></article>'
    }
    if (f.kind==='discount') return '<article class="saving-card"><div class="row">'+badge('Скидка','mint')+'<small>Магнит</small></div>'+
      '<h3>−'+f.percent+'% · '+esc(f.category)+'</h3>'+dates+stale+
      '<p>С картой Магнит Плюс в магазинах «Семейный» и «Экстра». Проверьте свой адрес на сайте сети.</p>'+
      '<details><summary>Условия скидки</summary><p>Не суммируется с другими скидками на кассе. Не действует поверх «1+1», «2+1» и некоторых наборов. Цена и наличие зависят от магазина.</p></details>'+
      '<div class="saving-foot">'+link(url,'Официальные условия','soft')+'<small>Правила сверены '+savingDay.format(new Date(verifiedAt))+'</small></div></article>'
    return '<article class="saving-card"><div class="row">'+badge('Промокод','mint')+'<small>Fix Price · онлайн</small></div>'+
    '<h3>'+savingRubles(f.discount)+' скидки</h3>'+
    '<p>При заказе от <b>'+savingRubles(f.basket)+'</b></p>'+savingCoupon(f.code,url)+
    dates+stale+
    '<details><summary>Как применить и ограничения</summary>'+
    '<p>Введите код при оформлении на сайте или в приложении. Доступны доставка, пункт выдачи и самовывоз. На кассе код не работает.</p>'+
    '<p>Применяется один раз. После сборки итог должен быть не ниже '+savingRubles(f.minimumFinal)+
    '. Если часть товаров недоступна, скидка может уменьшиться. Не действует на заказы с алкоголем и на стоимость доставки. Не суммируется с предложениями программы лояльности. Организатор может завершить акцию досрочно.</p></details>'+
    '<div class="saving-foot">'+link(url,'Правила Fix Price','soft')+'<small>Правила сверены '+savingDay.format(new Date(verifiedAt))+'</small></div></article>'
  }
  const products=savingsKind==='coupons'?'':daSavings(snapshot)+vvBulkSavings(snapshot)+offers.filter(o=>o.facts.kind==='discount').map(renderOffer).join('')
  const coupons=savingsKind==='products'?'':offers.filter(o=>o.facts.kind!=='discount').map(renderOffer).join('')
  const section=(id,title,content)=>content?'<section class="saving-group" data-saving-group="'+id+'" aria-label="'+title+'"><h3>'+title+'</h3>'+content+'</section>':''
  const links=savingsKind==='coupons'?'':link('https://magnit.ru/promo-catalog','Каталог акций Магнита','text')+
    link(vvBulkDirectory,'Каталог «Больше — выгодней»','text')+link(daSavingsDirectory,'Еженедельный каталог «ДА!»','text')
  const rules=savingsKind==='products'?'':link(savingsDirectory,'Правила и скидки Fix Price','text')+
    link(magnitCouponDirectory,'Промокоды и правила Магнита','text')+link(vvSavingsDirectory,'Все промокоды ВкусВилла','text')+
    link(metroSavingsDirectory,'Промокоды METRO','text')
  return '<div class="savings-menu">'+tabs+
    savingsSwitch('savingsKind',savingsKinds,savingsKind,'Вид предложения')+
    '<p class="muted">Розыгрыши отдельно, в «Акциях».</p>'+
    (banner?'<div class="info" role="status">'+esc(banner)+'</div>':'')+
    (section('products','Цены на товары',products)+section('coupons','Промокоды и условия',coupons) ||
     '<div class="saving-empty"><strong>Подтверждённых предложений пока нет</strong><p class="muted">Не показываем просроченные предложения и те, чьи условия не удалось проверить.</p></div>')+
    '<div class="saving-official"><small>Официальные источники</small>'+links+rules+'</div></div>'
}
let savingsMarkup=''
function openSavings() {
  savingsMarkup=savings()
  return modal('Экономия',savingsMarkup)
}
function refreshSavingsView() {
  const current=dialog.open && dialog.querySelector('.savings-menu')
  if (!current) return
  const next=savings()
  if (next===savingsMarkup) return
  // Keep the selected filter, scroll and the terms the user was reading.
  const focus=current.contains(document.activeElement)?document.activeElement:null
  const key=card=>card?.querySelector('h3')?.textContent+'|'+card?.querySelector('.row')?.textContent
  const open=new Set([...current.querySelectorAll('details[open]')].map(x=>key(x.closest('.saving-card'))))
  const scroll=dialog.scrollTop
  current.outerHTML=next
  savingsMarkup=next
  const view=dialog.querySelector('.savings-menu')
  if (focus?.dataset.a) [...view.querySelectorAll('button')].find(b=>b.dataset.a===focus.dataset.a && b.dataset.k===focus.dataset.k)?.focus({preventScroll:true})
  for (const card of view.querySelectorAll('.saving-card')) {
    if (open.has(key(card))) card.querySelector('details').open=true
  }
  dialog.scrollTop=scroll
}
function home() {
  const local = data.items,
    news = all().filter(
      (a) => isUnseen(a) && remaining(a) >= 0 && (!a.end || a.end >= today(a.zone)),
    )
  const pending = local
    .flatMap((a) => a.prizes)
    .filter((p) => p.state !== 'Получен').length
  const stats = [
    ['ticket', 'Новые акции', news.length, 'pink'],
    [
      'check',
      'Участвую',
      local.filter((a) => a.status === states[2]).length,
      'mint',
    ],
    [
      'clock',
      'Жду итоги',
      local.filter((a) => a.status === states[3]).length,
      'lilac',
    ],
    ['gift', 'Призы в пути', pending, 'orange'],
  ]
  const date = new Date().toLocaleDateString('ru-RU', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  })
  const start = !local.length
  return `<div class="row intro"><h1>Обзор</h1>${btn('nav', icon('calendar', 17) + date[0].toUpperCase() + date.slice(1), 'date', 3)}</div>
 <div class="dashboard"><section><div class="hero"><img src="./gift.webp" alt=""><div><h2>${start ? 'Добавьте первую акцию' : 'Мои участия'}</h2><p>${start ? 'Храните чеки и даты розыгрышей под рукой.' : 'Чеков — ' + statistics(data).rs + '<br>Выигрышей — ' + statistics(data).ps}</p>${addButton()}</div></div>
 <div class="metrics">${stats.map(([ic, title, v, c], i) => btn('metric', `<span class="tile ${c}">${icon(ic, 21)}</span><span><b>${v}</b><small>${title}</small></span>`, 'metric', i)).join('')}</div>${btn('prizeCenter', 'Проверка выигрышей '+icon('right',17), 'primary wide')}${btn('shopping', 'Список покупок '+icon('right',17), 'soft wide')}${btn('savings', 'Экономия '+icon('right',17), 'soft wide')}${btn('receiptLookup', 'Проверить чек '+icon('right',17), 'soft wide')}${attention()}</section>
 <section>${news.length ? head('Новые акции', btn('nav', 'Все акции ' + icon('right', 15), 'text', 1)) + cards(news.slice(0, 3)) : local.length ? head('Мои акции', btn('nav', 'Все', 'text', 2)) + cards(local.slice(0, 3)) : empty(fetching ? 'Загружаем каталог…' : 'Каталог недоступен. Добавьте акцию вручную.')}${feedInfo()}</section></div>`
}
function sourceHealth() {
  const sources = feed.monitor?.discovery?.sources || {}
  const names = {'5ka':'Пятёрочка',fix:'Fix Price',magnit:'Магнит',lenta:'Лента',perekrestok:'Перекрёсток','dixy-map':'Дикси'}
  const reasons = {'outside-purchase-window':'Срок покупки не действует','unverified-rule-layout':'Формат правил требует сверки','no-rules-text':'Нет текста правил',robots:'Ограничение robots.txt',timeout:'Сайт не ответил вовремя',network:'Сетевая ошибка','no-links':'Подходящие ссылки не найдены','invalid-xml':'Ошибка карты сайта','invalid-response':'Не удалось разобрать ответ','fetch-error':'Ошибка загрузки'}
  return Object.entries(sources).map(([k,s])=>{
    const explain=code=>reasons[code] || (/^http-[0-9]{3}$/.test(code||'') ? code.toUpperCase() : '')
    const reason=explain(s.reason)
    const stages=[['Страница',s.pageReason],['Документ',s.rulesReason],['Разбор',s.parseReason]]
      .map(([name,code])=>explain(code)?'<small>'+esc(name+': '+explain(code))+'</small>':'').join('')
    return '<div class="line"><strong>'+esc(s.name||names[k]||k)+'</strong><small>'+ (s.status==='ok'?'Доступен':'Недоступен · сохранены актуальные записи')+' · '+esc(String(s.count??'—'))+' акций</small>'+ (s.new || s.reconfirmed ? '<small>Новых: '+esc(String(s.new||0))+' · подтверждены повторно: '+esc(String(s.reconfirmed||0))+'</small>' : '') + (reason?'<small>'+esc(reason)+'</small>':'') +stages+(Number.isInteger(s.scanned)&&Number.isInteger(s.candidates)?'<small>Проверено '+esc(String(s.scanned))+' из '+esc(String(s.candidates))+' кандидатов за обход</small>':'')+'<small>'+esc(s.checkedAt?dateLocal(s.checkedAt):'Дата проверки неизвестна')+'</small></div>'
  }).join('') || empty('Автопоиск ещё не проверялся')
}
function feedInfo() {
  const stale = feed.catalog && gap(today(), feed.catalog.updated) > 7
  return `<div class="info">${feed.log[0]?.ok === false ? '<p class="danger">Не удалось загрузить каталог. Сохранённые данные доступны.</p>' : ''}${feed.monitor?.discovery ? '<p>Автопоиск · ' + fmt(feed.monitor.discovery.updated) + ' · актуальных акций ' + catalog().filter(a=>a.id.startsWith('auto-')).length + '</p>' : ''}${feed.catalog ? 'Подборка от ' + fmt(feed.catalog.updated) + '. ' + (stale ? '<b>Данные могли устареть. Сверьте правила.</b>' : 'Условия уточняйте у организатора.') : ''}</div>`
}
const fNames = {
  store: 'Сеть',
  brand: 'Бренд',
  region: 'Регион',
  kind: 'Вид участия',
  status: 'Стадия',
  category: 'Призы',
}
const participationEnd = a => a.regEnd || a.buyEnd || (a.id.startsWith('auto-') ? a.end : '')
const remaining = a => cutoffReached(a) ? -1 : participationEnd(a) ? gap(participationEnd(a), today(a.zone)) : Infinity
function results() {
  const list = (tab === 2 ? data.items : all()).map(projectOldGurmanCard).filter((a) => {
    const d = cutoffReached(a) ? -1 : a.regEnd ? gap(a.regEnd, today(a.zone)) : null
    if (tab === 1 && !filters.end && (remaining(a) < 0 || !participationEnd(a) && a.end && a.end < today(a.zone))) return false
    if (filters.new && (!isUnseen(a) || remaining(a) < 0 || a.end && a.end < today(a.zone))) return false
    if (filters.pending && !a.prizes?.some((p) => p.state !== 'Получен'))
      return false
    if (filters.fav && !a.fav) return false
    if (filters.auto && !a.id.startsWith('auto-')) return false
    if (filters.soon && !(remaining(a) >= 0 && remaining(a) <= 7)) return false
    if (filters.cash && a.category !== 'Деньги') return false
    if (filters.unjoined && a.status && !states.slice(0,2).includes(a.status)) return false
    if (
      filters.q &&
      ![a.title, a.brand, a.store, a.product, a.awards]
        .join(' ')
        .toLowerCase()
        .includes(filters.q.trim().toLowerCase())
    )
      return false
    for (const k of Object.keys(fNames))
      if (filters[k] && filters[k] !== (a[k] || 'Не указано')) return false
    if (
      filters.end &&
      !{
        soon: d !== null && d >= 0 && d <= 7,
        late: d !== null && d < 0,
        unknown: d === null,
        open:
          d !== null && d >= 0 && (!a.regStart || a.regStart <= today(a.zone)),
      }[filters.end]
    )
      return false
    const known = a.min != null && a.min !== ''
    if (
      (filters.unknown && known) ||
      (filters.max && (!known || +a.min > +filters.max))
    )
      return false
    return true
  })
  if (tab === 1 && filters.soon) list.sort((a,b) => remaining(a)-remaining(b))
  return list.length
    ? cards(list)
    : empty(
        Object.values(filters).some(Boolean)
          ? 'Совпадений нет. Измените фильтры.'
          : 'Здесь появятся сохранённые акции.',
      ) + addButton()
}
function browse() {
  const filtered = Object.keys(filters).some((k) => k !== 'q' && filters[k])
  return `<h1>${tabs[tab]}${tab === 1 ? ' · ' + catalog().filter(a => remaining(a) >= 0 && (participationEnd(a) || !a.end || a.end >= today(a.zone))).length : ''}</h1><div class="row tools"><label class="search">${icon('search')}<input id="query" type="search" aria-label="Поиск" placeholder="Название, бренд или товар" value="${esc(filters.q)}"></label>${btn('filters', icon('filter'), 'round ' + (filtered ? 'primary' : ''), '', 'Фильтры')}</div>
 <div class="catalog-tabs ${tab === 1 ? 'three' : ''}">${btn('clear','Все',!filters.fav&&!filters.new?'chip active':'chip')}${tab === 1 ? btn('unseen','Новые',filters.new?'chip active':'chip') : ''}${btn('favorites','Избранное',filters.fav?'chip active':'chip')}</div>
 ${Object.keys(filters).some(k=>!['q','fav','new'].includes(k)&&filters[k]) ? '<div class="row catalog-filter-summary"><small>Дополнительные фильтры включены</small>'+btn('clear','Сбросить','text')+'</div>' : ''}
 ${tab === 1 && filters.new ? btn('markAllViewed','Отметить все просмотренными','text') : ''}<section id="results">${results()}</section>${tab === 1 ? head('Другие источники', btn('sources','Открыть','text')) + '<p class="muted">PROACTIONS, ПрофПризолов и PromoBills · внешние каталоги, не синхронизируются автоматически.</p>' + feedInfo() : ''}`
}
function calendar() {
  const range = ['Сегодня', 'Ближайшие 7 дней', 'Все']
  const list = events.filter(
    (e) =>
      mode === 'Все' ||
      (!e.done && e.delta >= 0 && e.delta < (mode === 'Сегодня' ? 1 : 7)),
  )
  const pending = events.filter((e) => !e.done && e.delta < 0)
  return `<h1>Календарь</h1><div class="modes">${range.map((m) => btn('mode', m, mode === m ? 'active' : '', m)).join('')}</div>
 ${mode !== 'Все' && pending.length ? btn('mode', 'Прошедшие даты без отметки · ' + pending.length + ' →', 'text danger', 'Все') : ''}
 ${list.length ? '<p class="muted">Отметьте события для экспорта в календарь.</p>' + list.map((e) => eventRow(e, true)).join('') + btn('export', 'Экспорт выбранных в .ics', 'soft wide') : empty('На этот период событий нет. Даты появятся из ваших акций.')}
 <p class="muted">Даты рассчитаны по часовому поясу каждой акции. Экспорт на весь день. При импорте в облачный календарь названия станут доступны его сервису.</p>`
}
function profile() {
  const s = statistics(data)
  const rows = [
    ['Участий', s.joined],
    ['Чеков', s.rs],
    ['Выигрышей', s.ps],
    ['Получено призов', s.got],
    ['Покупки по чекам', amount(s.bought)],
    ['Доп. расходы', amount(s.extra)],
    ['Получено по факту', amount(s.actual)],
  ]
  return `<h1>Профиль</h1><div class="dashboard"><section><div class="panel">${rows.map(([t, v]) => `<div class="row stat"><span>${t}</span><b>${v}</b></div>`).join('')}<small>Суммы только по заполненным полям. Без суммы — чеков ${s.unknown}, полученных призов ${s.missing}. Покупки и дополнительные траты считаются отдельно.</small></div>
 ${head('Напоминания')}<form id="settings" class="panel">${field('intervals', 'За сколько дней до конца регистрации', data.intervals.join(', '), 'text', '7, 3, 1')}<p class="muted">До 10 чисел через запятую. В день окончания напомним всегда. Напоминания видны в открытом приложении.</p><button class="soft">Сохранить</button></form></section>
 <section>${head('Данные на устройстве')}<div class="panel"><p>Копия JSON содержит личные сведения. Храните её в безопасном месте. Очистка данных браузера может удалить записи.</p><div class="actions">${btn('backup', 'Скачать JSON', 'primary')}${btn('restore', 'Импорт', 'soft')}</div><input hidden type="file" id="file" accept=".json,application/json">${btn('erase', 'Удалить мои данные', 'text danger')}</div>
 ${head('Каталог', btn('sync', icon('refresh', 17) + 'Обновить', 'text'))}<div class="panel">${feedInfo()}<p>Загружен успешно — ${feed.success ? dateLocal(feed.success) : 'ещё не загружен'}</p><small>Каталог обновляется из общей базы. ${feed.monitor?.updated ? 'Проверка официальных источников: ' + esc(dateLocal(feed.monitor.updated)) + '. Доступных проверок: ' + Object.values(feed.monitor.entries).filter(e => e.status === 'ok').length + '. Остальные требуют ручной сверки.' : 'Автоматических проверок источников пока нет.'}</small>${block('Для разработчика', btn('sourceHealth','Диагностика автопоиска','text'))}${block('Журнал загрузок', feed.log.map((l) => '<p>' + dateLocal(l.at) + ' · ' + (l.ok ? 'Акций — ' + l.count : 'Ошибка') + '</p>').join(''))}</div>
 <p class="muted">Призолов PRO · 0.4 · ${ready ? 'Офлайн-режим готов' : 'Офлайн-режим пока не подтверждён'}</p></section></div>`
}
let formType = '',
  childId = '',
  incoming
function details(id, purchaseStore = shopOrigin?.id === id ? shopOrigin.store : null) {
  selected = id
  const saved = find(id), a = projectOldGurmanCard(saved),
    mine = !!a.status
  const cutoffLabel = sevenCutoffLabel(a,currentSeven(a))
  const cutoffNote = cutoffLabel ? '<div class="info"><b>Приём чеков и покупок до '+esc(cutoffLabel)+'</b>'+(cutoffReached(a)?'<p>Регистрация закрыта. Сохранённые данные участия доступны.</p>':'')+'</div>' : ''
  const couponPhase=galamartCouponPhase(a,today(a.zone))
  const couponNote=couponPhase==='regular' || couponPhase==='conditional'?
    '<div class="info"><b>Купоны после 31 декабря</b><p>До 15 января их могут выдавать только при наличии остатков. Уточните наличие в магазине до покупки. Чек можно зарегистрировать до 31 января.</p></div>':
    couponPhase==='registration'?'<div class="info"><b>Только регистрация чека</b><p>Выдача купонов закончилась. До 31 января можно зарегистрировать подходящий чек, если купон уже получен.</p></div>':''
  const canPurchase = purchaseStore !== null && a.kind === 'Чек' && (!mine || states.slice(0,4).includes(a.status))
  const stages = a.stages
    .map(
      (s, i) =>
        `<div class="line"><strong>${esc(s.name || 'Этап ' + (i + 1))}</strong><small>Розыгрыш · ${fmt(s.draw)}</small><small>${s.personal ? 'Личная проверка' : 'Публикация'} · ${fmt(s.result)}</small></div>`,
    )
    .join('')
  const summary = Object.entries(terms)
    .filter(([k]) => a[k])
    .map(([k, l]) => `<p><b>${l}</b><br>${esc(a[k])}</p>`)
    .join('')
  const period = Object.entries(dates)
    .filter(([k]) => a[k])
    .map(
      ([k, l]) =>
        `<div class="row stat"><span>${couponPhase && k==='buyEnd' ? 'Обычная выдача купонов до' : l}</span><b>${fmt(a[k])}</b></div>`,
    )
    .join('')
  const entries = (arr, kind) =>
    arr
      .map((r) =>
        btn(
          kind,
          `<span class="grow"><b>${esc(r.description || r.store || 'Чек')} · ${amount(r.amount ?? (r.state === 'Получен' ? r.actual : r.estimate))}</b><small>${fmt(r.date)} · ${esc(r.state)}</small><small>${esc([r.number, r.note, a.stages.find((s) => s.id === r.stage)?.name].filter(Boolean).join(' · '))}</small>${r.due && r.state !== 'Получен' ? '<small>Оформить до ' + fmt(r.due) + '</small>' : ''}</span>${icon('right', 17)}`,
          'cardTitle line',
          r.id,
        ) + (kind === 'editReceipt' && r.state === receiptStates[0] && states.slice(0,4).includes(a.status)
          ? btn('submitReceipt', 'Отметить отправленным', 'text', r.id)
          : ''),
      )
      .join('')
  const acts = events.filter((e) => e.a.id === a.id)
  const delta = changed(a)
    ? '<div class="warn">'+(a!==saved?'Показаны уточнённые условия. Ваша запись и чеки сохранены.':'Каталог изменился. Ваши даты сохранены.') +
      btn('compare', 'Сверить изменения', 'text', id) +
      '</div>'
    : ''
  const monitorInfo = monitorEntries(a).map(e => `<div class="${mine && monitorChanges(a).some(c => c.key === e.key) ? 'warn' : 'info'}">${esc(e.kind === 'rules' ? 'Правила' : 'Страница итогов')} · ${e.status === 'ok' ? 'проверено' : e.status === 'blocked' ? 'автопроверка недоступна по robots.txt' : 'проверка недоступна'}${e.lastSuccess ? ' · ' + esc(dateLocal(e.lastSuccess)) : ''}${mine && monitorChanges(a).some(c => c.key === e.key) ? '<p>' + esc(monitoredTitle(e)) + ' — проверьте оригинал. Это не подтверждение публикации победителей.</p>' + link(e.url, 'Открыть источник') + btn('monitorAck', 'Проверено', 'soft', e.key) : ''}</div>`).join('')
  const showReceipts = purchaseStore === null || a.kind === 'Чек'
  const extra = mine
    ? `${showReceipts ? `${head('Чеки · ' + a.receipts.length, states.slice(0,4).includes(a.status) ? btn('quickReceipt', '+1 отправленный чек', 'primary', id) : '')}${btn('receipt', 'Чек с подробностями', 'text', id)}${entries(a.receipts, 'editReceipt')}` : entries(a.receipts, 'editReceipt')}
 ${head('Призы · ' + a.prizes.length, btn('prize', icon('plus', 17) + 'Выигрыш', 'text', id))}${entries(a.prizes, 'editPrize')}
 ${acts.length ? block('События · ' + acts.length, acts.map((e) => eventRow(e)).join('')) : ''}
 ${btn('custom', icon('plus', 17) + 'Назначить проверку итогов', 'text', id)}${btn('rulesChanged', 'Отметить изменение правил', 'text', id)}`
    : ''
  modal(
    a.title,
    `${purchaseStore !== null ? btn('backToShopping','← В список покупок','text') : ''}<div class="row">${badge(a.brand || a.kind || 'Личная акция', 'lilac')}${btn('fav', icon('book', 17) + (a.fav ? 'В избранном' : 'В избранное'), 'text ' + (a.fav ? 'marked' : ''), id)}</div>
 ${delta}${monitorInfo}${couponNote}${cutoffNote}<p class="lead">${esc(a.summary || 'Условия требуют проверки')}</p>
 <div class="summary"><b>${due(a,currentSeven(a))}</b><small>${a.id.startsWith('auto-') ? 'Период участия до' : 'Вся акция до'} · ${fmt(a.end)}</small><small>${a.id.startsWith('auto-') ? 'Найдено' : 'Проверено'} · ${fmt(a.checked)}</small></div>
 ${mine ? select('status', 'Мой статус', a.status, states) : ''}
 <div class="actions">${!mine || states.slice(0, 2).includes(a.status) ? btn('join', purchaseStore !== null ? 'Отметить участие у себя' : 'Участвую', 'primary', id) : ''}${canPurchase ? '<button type="button" class="soft" data-a="purchaseReceipt" data-k="'+esc(id)+'" data-shop-store="'+esc(purchaseStore)+'">Купила · новый чек</button>' : !mine && showReceipts ? btn('quickReceipt', '+1 отправленный чек', 'soft', id) : ''}${a.kind === 'Чек' && (!mine || states.slice(0,4).includes(a.status)) ? '<button type="button" class="soft" data-a="scanReceipt" data-k="'+esc(id)+'" data-shop-store="'+esc(purchaseStore || '')+'">Сканировать чек</button>' : ''}${link(a.registration, 'Открыть регистрацию', 'soft')}${btn('edit', 'Изменить', 'text', id)}</div>
 <div class="actions">${Object.entries(links)
   .filter(([k]) => k !== 'registration')
   .map(([k, t]) => link(a[k], t))
   .join('')}</div>
 ${extra}${block('Даты и этапы', period + (stages || '<p>Сроки розыгрыша и публикации неизвестны</p>'), !mine)}
 ${block('Условия участия', '<p>Минимум покупки · ' + amount(a.min) + '</p>' + summary)}
 ${mine ? block('История изменений', a.history.map((h) => '<p><small>' + esc(dateLocal(h.at)) + '</small>' + esc(h.text) + '</p>').join('') || 'Пока пусто') + btn('delete', 'Удалить акцию из моих', 'text danger', id) : ''}`,
  )
}
function quickAdd() {
  formType = 'quickAdd'
  selected = ''
  modal('Добавить акцию', `<p>Вставьте публичную ссылку или название. Если акция уже есть в каталоге, откроем её карточку.</p>${field('source', 'Ссылка на акцию', '', 'url', 'https://…')}${field('title', 'Название (необязательно при наличии ссылки)', '', 'text', 'Название акции')}${btn('advancedAdd', 'Дополнительные поля', 'text')}`, 'Сохранить участие')
}
function edit(id = '') {
  selected = id
  formType = 'edit'
  const a = find(id) || { stages: [], zone: 'Europe/Moscow' }
  const inputs = (map, type = 'text') =>
    Object.entries(map)
      .map(([k, l]) => field(k, l, a[k], type))
      .join('')
  const groups = { ...terms }
  delete groups.brand
  delete groups.summary
  const rest = { ...links }
  delete rest.source
  delete rest.registration
  const times = { ...dates }
  delete times.regEnd
  modal(
    id ? 'Изменить акцию' : 'Новая акция',
    `<p class="muted">Достаточно названия или ссылки. Условия и даты заполните вручную.</p>
 ${field('source', 'Ссылка на источник', a.source, 'url', 'https://…')}${field('title', 'Название', a.title, 'text', 'Как называется акция?')}
 ${field('brand', 'Бренд', a.brand)}${select('status', 'Мой статус', a.status || states[2], states)}
 ${field('regEnd', dates.regEnd, a.regEnd, 'date')}${field('registration', 'Ссылка на регистрацию', a.registration, 'url', 'https://…')}
 ${block('Розыгрыши и итоги', '<p class="muted">Заполняйте только известные даты. Для каждого розыгрыша добавьте этап.</p><div id="stages">' + (a.stages.length ? a.stages : [{ id: uid() }]).map(stageRow).join('') + '</div>' + btn('stage', icon('plus') + 'Ещё этап', 'soft'))}
 ${block('Другие сроки и часовой пояс', field('zone', 'Часовой пояс IANA', a.zone, 'text', 'Europe/Moscow', true) + '<div class="pair">' + inputs(times, 'date') + '</div>')}
 ${block('Товары, условия и призы', '<label>Как участвовать<textarea name="summary" maxlength="3000" rows="3">' + esc(a.summary) + '</textarea></label>' + field('min', 'Минимальная покупка, ₽', a.min, 'number') + inputs(groups))}
 ${block('Сайты и проверка правил', inputs(rest, 'url') + field('checked', 'Дата проверки условий', a.checked, 'date'))}`,
    'Сохранить акцию',
  )
}
function qrFields(fiscal = {}, scan = true) {
  const hint = scan ? `<section class="receipt-scan" aria-label="Сканирование QR чека">
    <strong>QR кассового чека</strong>
    <div class="actions">
      ${btn('pickReceiptPhoto','Снять QR','soft','camera')}
      ${btn('pickReceiptPhoto','Фото из галереи','soft','gallery')}
    </div>
    <input type="file" id="receipt-camera" data-receipt-photo accept="image/*" capture="environment" hidden>
    <input type="file" id="receipt-gallery" data-receipt-photo accept="image/*" hidden>
    <small>Фото обрабатывается на устройстве и не сохраняется. QR не содержит названия магазина и списка товаров. Проверьте, что это не чек коррекции; подлинность чека не проверяется. Можно заполнить форму вручную.</small>
    <p data-qr-report role="status" aria-live="polite"></p>
  </section>` : ''
  const idField = (k,title,n) => `<label>${title}<input type="text" name="qr${k}" value="${esc(fiscal[k] || '')}" inputmode="numeric" pattern="[0-9]{${n}}" maxlength="${String(n).split(',').at(-1)}" autocomplete="off"></label>`
  return hint + `<details data-fiscal-fields${fiscal.fn ? ' open' : ''}><summary>Фискальные данные (необязательно)</summary>
    ${idField('fn','ФН',16)}${idField('i','ФД','1,10')}${idField('fp','ФП','1,10')}
  </details>`
}
async function scanDraft(input) {
  const file = input.files?.[0], form = input.closest('form')
  if (!file || !form || form.dataset.qrReading) return
  input.value = ''
  const report = form.querySelector('[data-qr-report]'), submitButton = form.querySelector('[type=submit]')
  const current = () => dialog.open && dialog.querySelector('form') === form
  form.dataset.qrReading = '1'
  submitButton.disabled = true
  report.textContent = 'Читаем QR…'
  try {
    const parsed = await scanReceiptImage(file)
    if (!current()) return
    const put = (k,v) => {form.elements.namedItem(k).value = v}
    const existing = ['fn','i','fp'].some(k => {
      const value = form.elements.namedItem('qr'+k).value
      return value && value !== parsed.fiscal[k]
    })
    if (existing && !confirm('Заменить фискальные данные в черновике расшифрованным QR?')) {
      report.textContent = 'Сканирование отменено. Черновик не изменён.'
      return
    }
    put('date',parsed.date); put('amount',parsed.amount)
    for (const [k,v] of Object.entries(parsed.fiscal)) put('qr'+k,v)
    put('state',receiptStates[0])
    form.elements.namedItem('state').disabled = true
    form.dataset.qrScanned = '1'
    form.querySelector('[data-fiscal-fields]').open = true
    report.textContent = 'QR прочитан. Проверьте дату, сумму и ФН/ФД/ФП, затем нажмите «Сохранить». Чек не отправлен.'
  } catch (err) {
    if (current()) report.textContent = err instanceof Error ? err.message : 'Фото не удалось прочитать. Заполните чек вручную.'
  } finally {
    delete form.dataset.qrReading
    if (current()) submitButton.disabled = false
  }
}
function child(kind, id = '', store = '') {
  childId = id
  formType = kind
  const a = find(selected),
    isR = kind === 'receipt',
    r = (isR ? a.receipts : a.prizes)?.find((x) => x.id === id) || {}
  const stage = select('stage', 'Этап', r.stage, [
    ['', 'Без привязки'],
    ...a.stages.map((s, i) => [s.id, s.name || 'Этап ' + (i + 1)]),
  ])
  const money = (k, t) => field(k, t + ', ₽', r[k], 'number')
  const scan = isR && (!id || r.state === receiptStates[0])
  modal(
    isR ? 'Чек' : 'Выигрыш',
    `<p class="muted">${esc(a.title)}</p>${isR && (scan || r.fiscal) ? qrFields(r.fiscal, scan) : ''}${field('date', isR ? 'Дата покупки' : 'Дата выигрыша', r.date || today(a.zone), 'date', '', true)}
 ${isR ? field('store', 'Магазин', r.store || store) + money('amount', 'Сумма чека') + money('extra', 'Доп. траты ради участия') + field('number', 'Номер заявки', r.number) + field('note', 'Личная заметка', r.note) : field('description', 'Приз', r.description, 'text', 'Например, сертификат', true) + money('estimate', 'Обещанная стоимость') + money('actual', 'Получено по факту') + field('due', 'Срок оформления', r.due, 'date')}
 ${select('state', isR ? 'Регистрация чека' : 'Статус получения', r.state, isR ? receiptStates : prizeStates)}${a.stages.length ? stage : '<input type="hidden" name="stage" value="">'}
 ${id ? btn('deleteChild', 'Удалить запись', 'text danger') : ''}`,
    'Сохранить',
  )
}
function taskDialog(e) {
  selected = e.a.id
  activeTask = e
  formType = 'task'
  const a = e.a
  modal(
    e.title,
    `<strong>${esc([a.title, e.stage].filter(Boolean).join(' · '))}</strong><p>${fmt(e.day)} · ${esc(a.zone)}</p>
 ${badge(e.act?.label || (e.kind === 'result' && e.delta <= 0 ? 'Пора проверить' : 'Ручная проверка'), 'lilac')}
 <div class="actions">${link(a.results, 'Итоги')}${link(a.registration, 'Регистрация')}${link(a.rules, 'Правила')}${link(a.site || a.source, 'Открыть сайт')}</div>
 <p class="muted">Если указано «напоминание», дата рассчитана приложением и не является объявленной датой публикации. Отмечайте публикацию только после сверки у организатора.</p>
 ${select('label', 'Результат проверки', e.act?.label || (e.kind === 'result' ? checks[0] : checks[4]), checks)}
 ${field('until', 'Повторить или перенести на', e.act?.until || shift(today(a.zone), 1), 'date')}
 <div class="actions">${btn('snooze', 'Повторить', 'soft')}${btn('finish', e.done ? 'Вернуть в работу' : 'Завершить', 'primary')}</div>
 ${detailButton(a, 'Перейти к акции')}`,
    'Сохранить отметку',
  )
}
function openFilters() {
  formType = 'filters'
  modal(
    'Фильтры',
    (tab === 1 ? '<div class="filter-options">' + [['onlyReceipts','Чеки',filters.kind==='Чек'],['onlyAuto','Автопоиск',filters.auto],['soon','До 7 дней',filters.soon],['cash','Денежные призы',filters.cash],['unjoined','Не участвую',filters.unjoined]].map(([action,label,on])=>btn(action,label,on?'chip active':'chip')).join('') + '</div>' : '') +
    Object.entries(fNames)
      .map(([k, l]) =>
        select(k, l, filters[k], [
          ['', 'Все'],
          ...new Set(all().map(projectOldGurmanCard).map((a) => a[k] || 'Не указано')),
        ]),
      )
      .join('') +
      select('end', 'Регистрация', filters.end, [
        ['', 'Все сроки'],
        ['open', 'Открыта'],
        ['soon', 'До 7 дней'],
        ['late', 'Закрыта'],
        ['unknown', 'Неизвестно'],
      ]) +
      field('max', 'Минимальная покупка не выше, ₽', filters.max, 'number') +
      `<label class="inline"><input name="unknown" type="checkbox" ${filters.unknown ? 'checked' : ''}>Сумма неизвестна</label>` +
      btn('clear', 'Сбросить всё', 'text'),
    'Применить',
  )
}
function download(name, mime, contents) {
  const u = URL.createObjectURL(new Blob([contents], { type: mime }))
  const a = document.createElement('a')
  a.href = u
  a.download = name
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(u), 60000)
}
async function commit(next) {
  const json = JSON.stringify(next)
  if (new Blob([json]).size > 10000000)
    throw Error('База больше 10 МБ. Сохраните копию и удалите лишнее.')
  await save(next)
  data = next
  render()
}
function ensure(next, id, state = states[2]) {
  let a = next.items.find((x) => x.id === id)
  if (!a) {
    const c = find(id)
    if (!c) throw Error('Каталог обновился. Откройте карточку заново.')
    a = record(c, state)
    a.revision = signature(c)
    log(a, 'Добавлена · ' + state)
    next.items.unshift(a)
  }
  return a
}
async function change(id, fn, show = true, initial) {
  const next = structuredClone(data),
    a = ensure(next, id, initial)
  fn(a)
  await commit(next)
  if (show) details(id)
  else dialog.close()
}
function writeAction(a, e, label, until, done) {
  a.actions = a.actions.filter((x) => x.key !== e.key)
  a.actions.push({ key: e.key, label, until, done })
  log(
    a,
    [
      e.title,
      e.stage,
      e.day,
      label,
      done ? 'Завершено' : until ? 'Повторить ' + until : 'В работе',
    ]
      .filter(Boolean)
      .join(' · '),
  )
}
async function finish(type) {
  const e = activeTask,
    f = new FormData($('dialog form')),
    label = f.get('label')
  const until =
    type === 'snooze'
      ? f.get('until')
      : type === 'finish'
        ? ''
        : e.act?.until || ''
  if (type === 'snooze' && (!until || until <= today(e.a.zone)))
    throw Error('Для повтора укажите будущую дату')
  if (
    type === 'snooze' &&
    e.kind === 'reg' &&
    until > e.day &&
    !confirm('Повтор будет после окончания регистрации. Продолжить?')
  )
    return
  await change(
    selected,
    (a) =>
      writeAction(
        a,
        e,
        label,
        until,
        type === 'finish' ? !e.done : type === 'snooze' ? false : !!e.done,
      ),
    false,
  )
  notify('Отметка сохранена')
}
function readForm(form) {
  return Object.fromEntries(
    [...new FormData(form)].map(([k, v]) => [k, v.trim()]),
  )
}
async function submit(form) {
  const values = readForm(form),
    next = structuredClone(data)
  if (form.id === 'settings') {
    next.intervals = values.intervals
      ? values.intervals.split(',').map((s) => Number(s.trim()))
      : []
    try {
      backup(next)
    } catch {
      throw Error('Укажите разные целые числа от 1 до 365 через запятую')
    }
    await commit(next)
    notify('Интервалы сохранены')
    return
  }
  if (formType === 'filters') {
    if (values.unknown && values.max)
      throw Error('Укажите сумму или выберите неизвестную')
    filters = { q: filters.q, ...values }
    dialog.close()
    render()
    return
  }
  if (formType === 'quickAdd') {
    const source = values.source || ''
    const title = values.title || ''
    const fields = manual({ source, title, zone: 'Europe/Moscow', stages: [] })
    const match = all().find(a => (source && same(a, fields)) || (title && a.title.toLowerCase() === title.toLowerCase()) || (source && [a.site,a.registration,a.rules].includes(source)))
    if (match) { await change(match.id, a => { if (states.slice(0,2).includes(a.status)) status(a, states[2]) }); return }
    const a = record(fields, states[2]); log(a, 'Добавлена по ссылке или названию'); next.items.unshift(a)
    await commit(next); details(a.id); return
  }
  if (formType === 'task') return finish('label')
  if (formType === 'custom')
    return change(selected, (a) => {
      a.stages.push({
        id: uid(),
        personal: true,
        name: values.name || 'Личная проверка',
        draw: '',
        result: values.result,
      })
      log(a, 'Назначена проверка · ' + values.result)
      if ([states[0], states[1], states[5], states[7]].includes(a.status))
        status(a, states[3])
    })
  if (formType === 'edit') {
    const { draw, result, name, status: state, ...fields } = values
    fields.stages = [...form.querySelectorAll('.stage')]
      .map((el) => ({
        id: el.dataset.id,
        ...(el.dataset.personal === '1' ? { personal: true } : {}),
        ...Object.fromEntries(
          [...el.querySelectorAll('input')].map((x) => [
            x.name,
            x.value.trim(),
          ]),
        ),
      }))
      .filter((s) => s.name || s.result || s.draw)
    manual(fields)
    const match = all().find((a) => a.id !== selected && same(a, fields))
    if (match) {
      if (
        confirm(
          'Такая ссылка уже есть. Открыть сохранённую акцию без внесения изменений?',
        )
      )
        details(match.id)
      return
    }
    let a
    if (selected) {
      a = ensure(next, selected, state)
      const prev = datesList(a),
        after = datesList(fields)
      if (prev !== after || a.zone !== fields.zone) {
        if (
          prev &&
          !confirm(
            'Изменятся события календаря. Старые даты останутся в истории. Продолжить?',
          )
        )
          return
        const removed = a.stages.filter(
          (s) => !fields.stages.some((t) => t.id === s.id),
        )
        if (
          [...a.receipts, ...a.prizes].some((r) =>
            removed.some((s) => s.id === r.stage),
          )
        )
          throw Error('Сначала отвяжите чеки или призы от удаляемого этапа')
        const old = [
          ...Object.keys(dates)
            .map((k) => (a[k] ? dates[k] + ' ' + a[k] : ''))
            .filter(Boolean),
          ...a.stages.map(
            (s, i) => 'Этап ' + (i + 1) + ' · ' + s.draw + ' / ' + s.result,
          ),
        ]
        for (let i = 0; i < old.length; i += 40)
          log(
            a,
            'Прежние даты · ' +
              a.zone +
              ' · ' +
              old.slice(i, i + 40).join(', '),
          )
      }
      status(a, state)
      Object.assign(a, fields)
      log(a, 'Карточка изменена вручную')
    } else {
      a = record(fields, state)
      log(a, 'Добавлена · ' + state)
      next.items.unshift(a)
    }
    await commit(next)
    details(a.id)
    return
  }
  const isR = formType === 'receipt'
  const a = ensure(next, selected, isR && (form.dataset.qrScanned || values.state === receiptStates[0]) ? states[1] : undefined)
  const list = isR ? a.receipts : a.prizes
  const r = { ...values, id: childId || uid() }
  if (isR) {
    const fiscal = {fn:r.qrfn || '', i:r.qri || '', fp:r.qrfp || ''}
    delete r.qrfn; delete r.qri; delete r.qrfp
    if (form.dataset.qrScanned) r.state = receiptStates[0]
    if (Object.values(fiscal).some(Boolean)) {
      if (!validFiscal(fiscal)) throw Error('Укажите все три поля: 16 цифр ФН, 1–10 цифр ФД и ФП, либо очистите их.')
      r.fiscal = fiscal
      if (fiscalDuplicate(r, list)) throw Error('Этот фискальный чек уже записан в этой акции. Откройте существующую запись.')
    }
  }
  if (
    isR &&
    duplicate(r, list) &&
    !confirm(
      'Возможный дубль по номеру заявки или дате, магазину и сумме. Сохранить ещё один чек?',
    )
  )
    return
  if (childId) list[list.findIndex((x) => x.id === childId)] = r
  else list.unshift(r)
  if (isR && r.state !== receiptStates[0] && [states[0], states[1]].includes(a.status)) status(a, states[2])
  if (!isR)
    status(a, list.every((p) => p.state === 'Получен') ? states[6] : states[4])
  log(a, (isR ? 'Чек' : 'Приз') + ' · ' + r.date + ' · ' + r.state)
  await commit(next)
  details(a.id)
}
async function sync(user = false) {
  if (fetching) return
  fetching = true
  try {
    feed = await refresh(feed)
    refreshShoppingView()
    refreshSavingsView()
    if (
      !dialog.open &&
      (!main.contains(document.activeElement) || user) &&
      tab !== 3 &&
      !(
        tab === 4 &&
        !user &&
        $('#settings input')?.value !== data.intervals.join(', ')
      )
    )
      render()
    if (user)
      notify(
        feed.log[0].ok ? 'Каталог загружен' : 'Не удалось обновить каталог',
      )
  } catch {
    notify('Не удалось сохранить каталог')
  } finally {
    fetching = false
  }
}
async function action(act, id, el) {
  switch (act) {
    case 'nav':
      return go(+id)
    case 'home':
      return go(0)
    case 'close':
      shopOrigin = null
      return dialog.close()
    case 'receiptLookup':
      return receiptLookup()
    case 'matchReceipt':
      return compareReceipt()
    case 'pickLookupPhoto':
      return $('#lookup-' + id)?.click()
    case 'savingsSection':
      if (id==='food' || id==='stores') savingsSection=id
      return openSavings()
    case 'savingsKind':
      if (Object.hasOwn(savingsKinds,id)) savingsKind=id
      return openSavings()
    case 'restaurantMode':
      if (Object.hasOwn(restaurantModes,id)) restaurantMode=id
      return openSavings()
    case 'savings':
      return openSavings()
    case 'copyCoupon':
      return copySavingCoupon(el)
    case 'shopping':
      shopVisit = {store:'',query:''}
      // fall through: keep the current store and query when returning from a product
    case 'backToShopping':
      shopOrigin = null
      return modal('Список покупок', shopping())
    case 'prizeCenter':
      return modal('Проверка выигрышей',prizeCenter())
    case 'resultTomorrow': {
      const e=events[Number(id)]
      if (!e || e.kind!=='result' || e.done || e.delta>0) return
      await change(e.a.id,a=>writeAction(a,e,e.act?.label || checks[0],shift(today(a.zone),1),false),false)
      modal('Проверка выигрышей',prizeCenter())
      notify('Проверка перенесена на завтра')
      return
    }
    case 'alerts': {
      const alerts = events.filter((e) => e.attention),
        updates = data.items.filter((a) => (changed(a) && a.status !== 'Архив') || monitoredChanged(a))
      return modal(
        'Требуют внимания',
        updates
          .map((a) => detailButton(a, 'Сверить изменения · ' + esc(a.title)))
          .join('') + alerts.map((e) => eventRow(e)).join('') ||
          empty('Срочных дел нет'),
      )
    }
    case 'add':
      return quickAdd()
    case 'advancedAdd':
      return edit()
    case 'edit':
      return edit(id)
    case 'metric':
      return go(
        id === '0' ? 1 : 2,
        [
          { new: true },
          { status: states[2] },
          { status: states[3] },
          { pending: true },
        ][+id],
      )
    case 'clear':
      return go(tab)
    case 'favorites':
      return go(tab, { fav: true })
    case 'onlyReceipts':
      return go(tab, {kind:'Чек'})
    case 'onlyAuto':
      return go(tab, {auto:true})
    case 'unseen':
      return go(1, {new:true})
    case 'markAllViewed':
      catalog().forEach(a=>markViewed(a.id))
      render()
      notify('Каталог отмечен просмотренным')
      return
    case 'soon':
      return go(tab, {soon:true})
    case 'cash':
      return go(tab, {cash:true})
    case 'unjoined':
      return go(tab, {unjoined:true})
    case 'sourceHealth':
      return modal('Состояние автопоиска',sourceHealth())
    case 'sources':
      return modal('Источники акций', '<p>Откройте каталог, найдите интересную акцию и скопируйте публичную ссылку. Личные данные и чеки сюда не передаются.</p>' +
        head('PROACTIONS') + link('https://proactions.ru/tags/registratsiya-chekov/','Акции с чеками') + link('https://proactions.ru/results/','Итоги') +
        head('ПрофПризолов') + link('https://profprizolov.ru/','Каталог') +
        head('PromoBills') + link('https://promobills.ru/','Каталог') +
        '<p class="muted">Автоматический импорт из этих агрегаторов пока не подключён.</p>' + btn('add','Добавить по ссылке','primary wide'))
    case 'filters':
      return openFilters()
    case 'detail':
    case 'shopDetail':
      if (!find(id) || (act==='shopDetail' && cutoffReached(find(id)))) {
        if (dialog.querySelector('.shopping-menu')) refreshShoppingView()
        else render()
        return notify('Срок участия завершён')
      }
      shopOrigin = act === 'shopDetail' ? {id,store:el.dataset.shopStore || ''} : null
      markViewed(id)
      return details(id)
    case 'fav': {
      const exists = personal(id)
      await change(
        id,
        (a) => {
          if (exists) a.fav = !a.fav
        },
        dialog.open,
        states[0],
      )
      if (!dialog.open)
        notify(
          personal(id).fav
            ? 'Сохранено в избранном'
            : 'Избранное снято. Запись осталась в «Моих акциях»',
        )
      return
    }
    case 'join':
      await change(id, (a) => status(a, states[2]), dialog.open)
      notify('Участие сохранено · известные даты в календаре')
      return
    case 'purchaseReceipt':
      await change(id, a => {
        if (a.kind !== 'Чек' || !states.slice(0,4).includes(a.status)) throw Error('Эта акция недоступна для быстрого добавления покупки')
        a.receipts.unshift({...quickReceipt(a),store:el.dataset.shopStore || '',state:receiptStates[0]})
        if (a.status === states[0]) status(a, states[1])
        log(a, 'Добавлен неотправленный чек')
      }, true, states[1])
      notify('Чек сохранён · не отправлен')
      return
    case 'submitReceipt':
      await change(selected, a => {
        const receipt = a.receipts.find(r => r.id === id)
        if (!receipt || receipt.state !== receiptStates[0] || !states.slice(0,4).includes(a.status)) throw Error('Чек уже отмечен или недоступен для этой акции')
        receipt.state = receiptStates[1]
        if (states.slice(0,2).includes(a.status)) status(a, states[2])
        log(a, 'Чек отмечен отправленным · ' + receipt.date)
      })
      notify('Отмечено · на проверке')
      return
    case 'quickReceipt': {
      await change(id, a => { if (!states.slice(0,4).includes(a.status)) throw Error('Для этой акции используйте подробное добавление чека или измените статус'); a.receipts.unshift(quickReceipt(a)); if (states.slice(0,2).includes(a.status)) status(a, states[2]); log(a, 'Добавлен зарегистрированный чек') }, dialog.open)
      notify('Чек добавлен · ' + personal(id).receipts.length)
      return
    }
    case 'pickReceiptPhoto':
      return $('#receipt-' + id)?.click()
    case 'scanReceipt':
      selected = id
      return child('receipt', '', el.dataset.shopStore || '')
    case 'receipt':
    case 'prize':
      selected = id
      return child(act)
    case 'editReceipt':
      return child('receipt', id)
    case 'editPrize':
      return child('prize', id)
    case 'stage':
      $('#stages').insertAdjacentHTML('beforeend', stageRow({ id: uid() }))
      return
    case 'removeStage':
      el.closest('.stage').remove()
      return
    case 'monitorAck': {
      const split = id.lastIndexOf(':'), itemId = id.slice(0, split), a = personal(itemId)
      const e = a && monitorChanges(a).find(x => x.key === id)
      if (!e) return notify('Изменение уже отмечено или источник обновился')
      return change(itemId, a => { a.actions.push({key: monitorAckKey(e), until: '', done: true, label: checks[4]}); log(a, 'Источник проверен вручную') })
    }
    case 'rulesChanged':
      return change(id, (a) => {
        log(a, 'Обнаружено изменение правил · отметка вручную')
        writeAction(
          a,
          {
            key: 'rules_' + today(a.zone),
            title: 'Сверить правила',
            day: today(a.zone),
          },
          checks[2],
          '',
          false,
        )
      })
    case 'custom':
      selected = id
      formType = 'custom'
      return modal(
        'Проверка итогов',
        field('name', 'Этап или заметка') +
          field(
            'result',
            'Когда проверить',
            today(find(id).zone),
            'date',
            '',
            true,
          ) +
          '<p class="muted">Дата личной проверки. Для неактивной акции будет выбран статус «Ожидаю итоги».</p>',
        'Добавить',
      )
    case 'deleteChild':
      if (
        confirm(
          'Удалить эту запись? Статус акции можно скорректировать отдельно.',
        )
      )
        return change(selected, (a) => {
          const k = formType === 'receipt' ? 'receipts' : 'prizes'
          a[k] = a[k].filter((x) => x.id !== childId)
          log(a, k === 'receipts' ? 'Удалён чек' : 'Удалён приз')
        })
      return
    case 'delete':
      if (confirm('Удалить участие вместе со всеми его чеками и призами?')) {
        await commit({ ...data, items: data.items.filter((a) => a.id !== id) })
        dialog.close()
      }
      return
    case 'mode':
      mode = id
      render()
      return
    case 'event':
      return taskDialog(events[Number(id)])
    case 'finish':
    case 'snooze':
      return finish(act)
    case 'export': {
      const list = [...document.querySelectorAll('[name=ics]:checked')].map(
        (b) => events[+b.value],
      )
      if (!list.length) throw Error('Сначала отметьте события')
      return download('prizolov.ics', 'text/calendar;charset=utf-8', ics(list))
    }
    case 'compare': {
      const a = personal(id),
        c = catalog().find((x) => x.id === id)
      const compare = (x) =>
        '<p>' +
        esc(datesList(x)) +
        '</p>' +
        Object.keys({ ...terms, ...links, min: '', zone: '' })
          .filter((k) => c[k] !== a[k])
          .map(
            (k) =>
              '<p>' +
              esc(terms[k] || links[k] || k) +
              ' · ' +
              esc(x[k] || '—') +
              '</p>',
          )
          .join('')
      return modal(
        'Сверка условий',
        head('В каталоге') +
          compare(c) +
          head('Мои данные') +
          compare(a) +
          link(c.rules || c.site, 'Сверить оригинал') +
          btn('ack', 'Оставить мои данные', 'soft wide', id) +
          btn('edit', 'Исправить вручную', 'text', id),
      )
    }
    case 'ack':
      return change(id, (a) => {
        a.revision = signature(catalog().find((c) => c.id === id))
        log(a, 'Изменения каталога просмотрены')
      })
    case 'sync':
      return sync(true)
    case 'backup':
      return download(
        'prizolov-' + today() + '.json',
        'application/json',
        JSON.stringify(data),
      )
    case 'restore':
      $('#file').value = ''
      $('#file').click()
      return
    case 'replace':
    case 'merge': {
      if (!incoming) return
      const add = incoming.items.filter(
        (a) => !data.items.some((x) => same(x, a)),
      )
      if (
        !confirm(
          act === 'replace'
            ? 'Заменить все локальные записи и настройки данными из файла?'
            : 'Добавить записей: ' +
                add.length +
                '? Совпадения и текущие настройки сохранятся без изменений.',
        )
      )
        return
      await commit(
        act === 'replace'
          ? incoming
          : { ...data, items: [...data.items, ...add] },
      )
      incoming = null
      dialog.close()
      notify('Импорт завершён')
      return
    }
    case 'erase':
      if (
        confirm('Удалить все участия, чеки, призы и настройки с устройства?') &&
        confirm('Без резервного JSON восстановить их не получится. Удалить?')
      ) {
        await commit(fresh())
        incoming = null
        notify('Личные данные удалены')
      }
      return
  }
}
async function guard(fn) {
  if (working) return
  working = true
  try {
    await fn()
  } catch (err) {
    notify(err.message || 'Проверьте данные')
  } finally {
    working = false
  }
}
dialog.addEventListener('cancel', () => { shopOrigin = null })
document.addEventListener('click', (e) => {
  const el = e.target.closest('button[data-a]')
  if (el) guard(() => action(el.dataset.a, el.dataset.k, el))
})
document.addEventListener('submit', (e) => {
  e.preventDefault()
  guard(() => submit(e.target))
})
document.addEventListener('keydown', e => {
  if (e.key==='Enter' && e.target.name==='shopQuery' && !e.isComposing) {
    e.preventDefault()
    e.target.blur()
  }
})
document.addEventListener('input', (e) => {
  if (e.target.name === 'shopQuery') updateShopResults(e.target)
  if (e.target.id === 'query') {
    filters.q = e.target.value
    $('#results').innerHTML = results()
  }
})
document.addEventListener(
  'invalid',
  (e) => {
    const panel = e.target.closest('details')
    if (panel) panel.open = true
  },
  true,
)
document.addEventListener('change', e => {
  if (e.target.name === 'shopStore') updateShopResults(e.target)
  if (e.target.matches('[data-lookup-photo]')) recogniseLookupPhoto(e.target)
  if (e.target.matches('[data-receipt-photo]')) scanDraft(e.target)
})
dialog.addEventListener('close', () => {
  const panel=dialog.querySelector('[data-receipt-lookup]')
  if (!panel || dialog.open) return
  lookupController?.abort()
  panel.remove()
})
document.addEventListener('cancel', e => {
  if (e.target.matches('[data-lookup-photo]')) {
    const report=e.target.closest('[data-receipt-lookup]')?.querySelector('[data-lookup-status]')
    if (report) report.textContent='Фото не выбрано. Можно вставить текст.'
  }
  if (e.target.matches('[data-receipt-photo]')) {
    const report = e.target.closest('form')?.querySelector('[data-qr-report]')
    if (report) report.textContent = 'Фото не выбрано. Можно заполнить чек вручную.'
  }
}, true)
document.addEventListener('change', (e) =>
  guard(async () => {
    const el = e.target
    if (el.name === 'status' && !el.closest('form')) {
      const scroll = dialog.scrollTop
      await change(selected, (a) => status(a, el.value))
      dialog.scrollTop = scroll
    }
    if (el.id === 'file' && el.files[0]) {
      const f = el.files[0]
      if (f.size > 10000000) throw Error('Файл больше 10 МБ')
      try {
        incoming = backup(JSON.parse(await f.text()))
      } catch {
        incoming = null
        throw Error(
          'Файл повреждён или версия несовместима. Данные не изменены.',
        )
      }
      const count = incoming.items.filter((a) =>
        data.items.some((b) => same(a, b)),
      ).length
      modal(
        'Импорт копии',
        '<p>Записей в файле — ' +
          incoming.items.length +
          '. Совпадений по ссылке или ID — ' +
          count +
          '.</p><p>При объединении добавятся только новые акции. При замене будут перезаписаны все записи и настройки.</p>' +
          btn('merge', 'Добавить новые', 'primary wide') +
          btn('replace', 'Заменить всё', 'text danger'),
      )
    }
  }),
)
let sevenWasClosed = false
function tick() {
  // Refresh only the visible catalog/list when the known exact cutoff crosses.
  // Keep the search and any open receipt/editor form intact.
  const closed = [...(feed?.monitor?.discovery?.items || []), ...(data?.items || [])].some(cutoffReached)
  const crossed = closed && !sevenWasClosed
  sevenWasClosed = closed
  if (crossed && dialog.open && dialog.querySelector('.shopping-menu')) return refreshShoppingView()
  if (crossed && !dialog.open && tab===1) {
    if (!main.contains(document.activeElement)) render()
    else if ($('#results')) $('#results').innerHTML = results()
    return
  }
  if (dialog.open && dialog.querySelector('.savings-menu')) return refreshSavingsView()
  if (
    dialog.open ||
    main.contains(document.activeElement) ||
    document.querySelector('input:checked')
  )
    return
  if (tab === 0 || tab === 3) render()
}
async function init() {
  try {
    ;({ data, feed } = await connect())
    render()
  } catch {
    main.textContent =
      'Не удалось открыть хранилище. Проверьте разрешение на хранение данных и перезапустите приложение. Данные не сброшены.'
    return
  }
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker
      .register('./sw.js', { updateViaCache: 'none' })
      .then(async (r) => {
        await navigator.serviceWorker.ready
        ready = true
        if (tab === 4 && !main.contains(document.activeElement)) render()
        const announce = () => {
          if (r.waiting)
            notify(
              'Обновление готово. Закройте все окна приложения и откройте снова.',
            )
        }
        announce()
        r.addEventListener('updatefound', () =>
          r.installing?.addEventListener('statechange', announce),
        )
      })
      .catch(() => notify('Офлайн-загрузка недоступна'))
  }
  if (navigator.onLine) sync()
  window.addEventListener('online', () => {
    message()
    sync()
  })
  window.addEventListener('offline', message)
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) {
      tick()
      if (
        navigator.onLine &&
        Date.now() - Date.parse(feed.success || '2000-01-01') > 21600000
      )
        sync()
    }
  })
  setInterval(tick, 30000)
}
init()
