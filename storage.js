import { normaliseSavings } from './savings.js'
import { backup, fresh, catalog, canonical } from './core.js'
let db,
  revision = 0
export async function connect() {
  db = await new Promise((ok, no) => {
    const req = indexedDB.open('prizolov-pro', 1)
    req.onupgradeneeded = () => req.result.createObjectStore('records')
    req.onsuccess = () => ok(req.result)
    req.onerror = () => no(req.error)
  })
  const s = db.transaction('records').objectStore('records')
  const read = (key) =>
    new Promise((ok, no) => {
      const r = s.get(key)
      r.onsuccess = () => ok(r.result)
      r.onerror = () => no(r.error)
    })
  const [personal, feed] = await Promise.all([read('local'), read('feed')])
  revision = personal?.revision || 0
  return {
    data: personal ? backup(personal.data) : fresh(),
    feed: feed || { log: [] },
  }
}
function put(key, value) {
  return new Promise((ok, no) => {
    const tx = db.transaction('records', 'readwrite'),
      s = tx.objectStore('records')
    tx.onabort = () =>
      no(
        Error(
          'Не удалось сохранить. Проверьте свободное место и перезагрузите страницу, если открыта другая вкладка.',
        ),
      )
    tx.oncomplete = () => {
      if (key === 'local') revision++
      ok()
    }
    if (key === 'local') {
      const r = s.get(key)
      r.onsuccess = () => {
        if ((r.result?.revision || 0) !== revision) {
          tx.abort()
          return
        }
        s.put({ data: value, revision: revision + 1 }, key)
      }
    } else s.put(value, key)
  })
}
export const save = (x) => put('local', backup(x))
export function manual(fields) {
  for (const k of ['source', 'site', 'rules', 'results', 'registration'])
    if (fields[k]) canonical(fields[k])
  if (!fields.title && fields.source)
    fields.title = new URL(fields.source).hostname
  if (!fields.title) throw Error('Введите название или ссылку на источник')
  return fields
}
export const signature = (a) =>
  JSON.stringify([
    a.title,
    a.summary,
    a.limit,
    a.product,
    a.loyalty,
    a.min,
    a.awards,
    a.point,
    a.rules,
    a.results,
    a.start,
    a.end,
    a.regStart,
    a.regEnd,
    a.buyStart,
    a.buyEnd,
    a.docs,
    a.claim,
    a.zone,
    a.stages,
  ])
// A saved campaign is a snapshot, not an instruction to overwrite the person's
// edits. Use current verified shopping terms in this derived view only when the
// saved terms still match the original fingerprint; never write into the record.
export function shoppingSnapshot(a, live) {
  // Before the next sync, the existing organizer evidence already proves these
  // legacy Bristol and Dixy cards need their app. Project it only into shopping,
  // keep user edits and the original saved kind in storage and exports.
  const legacyApp = a.kind==='Покупка или заказ' && (!a.status || a.revision===signature(a)) &&
    ['Бристоль','Дикси'].includes(a.store) && a.brand==='Добрый' &&
    /^auto-[a-f0-9]{20}$/.test(a.id) && a.source===a.site &&
    /^https:\/\/dobrycola-promo[.]ru\/#:~:text=[^<>#?\s]+$/.test(a.site) &&
    a.summary===`Активируйте участие в приложении «${a.store}» и купите акционный напиток.` &&
    a.point===`Источник: раздел «${a.store}» на карте партнёров «Доброго». Полные правила смотрите в приложении сети.`
  if (legacyApp && (!live || (live.id===a.id && live.store===a.store && live.source===a.source &&
    ['Приложение',a.kind].includes(live.kind)))) a = {...a,kind:'Приложение'}
  if (!a.status || !a.revision || !live || live.id!==a.id || a.revision===signature(live)) return a
  if (a.revision!==signature(a) || ['store','kind','brand','source','region'].some(k=>a[k]!==live[k]))
    return {...a,shopNotice:'Показаны ваши условия. Обновление каталога можно сверить в карточке.'}
  return {...a,...Object.fromEntries(['title','summary','product','loyalty','min','point','rules',
    'start','end','regStart','regEnd','buyStart','buyEnd','zone'].map(k=>[k,live[k]])),
    shopNotice:'Условия из обновлённого каталога. Ваша запись не изменена.'}
}
export const x5ShelfSource = 'https://x5club.ru/api/secure/file-storage/file/public?filekey=e5bf357b-393a-40e9-ace8-dff012e8c8cb'
const shelfSource = s => typeof s==='string' && (s === x5ShelfSource || s === 'https://probnick.ru/wp-content/uploads/2026/12/rules_milka_bristol.pdf' ||
  /^https:\/\/prod-cdn\.mobile\.bristol\.ru\/images\/[a-z0-9]{12,64}$/.test(s))
export function shelfFacts(rows) {
  const clean = Object.create(null)
  if (!rows || typeof rows!=='object' || Array.isArray(rows)) return clean
  for (const [id,r] of Object.entries(rows).slice(0,200)) {
    if (!/^[a-zA-Z0-9_-]{1,70}$/.test(id) || Object.hasOwn(Object.prototype,id) || !r || Array.isArray(r) ||
      !shelfSource(r.source) || !['ok','blocked','unavailable','review'].includes(r.status) ||
      typeof r.checkedAt!=='string' || !Number.isFinite(Date.parse(r.checkedAt))) continue
    const base = {source:r.source, status:r.status, checkedAt:r.checkedAt}
    if (r.status!=='ok') { clean[id]=base; continue }
    const f=r.facts
    if (!f || typeof f.buyStart!=='string' || typeof f.buyEnd!=='string' || !/^20\d{2}-\d{2}-\d{2}$/.test(f.buyStart) || !/^20\d{2}-\d{2}-\d{2}$/.test(f.buyEnd) || f.buyEnd<f.buyStart ||
      !Number.isInteger(f.minimumUnits) || f.minimumUnits<1 || f.minimumUnits>5) continue
    if (r.source===x5ShelfSource) {
      if (f.scope!=='x5-brand' || typeof f.brand!=='string' || !/^[а-яёa-z0-9][а-яёa-z0-9 .-]{1,39}$/i.test(f.brand)) continue
      clean[id]={...base,scope:f.scope,brand:f.brand,minimumUnits:f.minimumUnits,buyStart:f.buyStart,buyEnd:f.buyEnd}
      continue
    }
    if (!Array.isArray(f.products) || f.products.length<1 || f.products.length>64 ||
      !f.products.every(p=>p && typeof p.name==='string' && p.name.length>=4 && p.name.length<=100 &&
        !/[<>@\x00-\x1f]/.test(p.name) && typeof p.size==='string' &&
        /^\d{1,4}(?:,\d{1,3})?(?:–\d{1,4}(?:,\d{1,3})?)? (?:г|кг|мл|л)$/.test(p.size))) continue
    clean[id]={...base,buyStart:f.buyStart,buyEnd:f.buyEnd,minimumUnits:f.minimumUnits,products:f.products.map(p=>({name:p.name,size:p.size}))}
  }
  return clean
}
async function refreshMonitor(old) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 18000)
  try {
    const response = await fetch('https://raw.githubusercontent.com/Unextt/prizolov-pro/refs/heads/monitor-data/monitor.json', {
      signal: controller.signal, credentials: 'omit', cache: 'no-store', redirect: 'error',
    })
    if (!response.ok) throw Error()
    const raw = await response.text()
    if (raw.length > 2000000) throw Error()
    const m = JSON.parse(raw)
    if (m.version !== 1 || typeof m.updated !== 'string' || (m.updated && !Number.isFinite(Date.parse(m.updated))) || !m.entries || typeof m.entries !== 'object' || Array.isArray(m.entries)) throw Error()
    const entries = {}
    for (const [k, e] of Object.entries(m.entries)) {
      if (!/^[a-zA-Z0-9_-]{1,70}:(rules|results)$/.test(k) || !e || e.kind !== k.split(':')[1] ||
          typeof e.url !== 'string' || !e.url.startsWith('https://') ||
          !['ok','blocked','unavailable'].includes(e.status) ||
          !/^(?:[a-f0-9]{64})?$/.test(e.digest) ||
          !['checkedAt','changedAt','lastSuccess'].every(p => typeof e[p] === 'string' && (!e[p] || Number.isFinite(Date.parse(e[p]))))) continue
      entries[k] = e
    }
    if (old?.updated && (!m.updated || Date.parse(m.updated) < Date.parse(old.updated))) return old
    let discovery = old?.discovery
    try {
      if (m.discovery && Array.isArray(m.discovery.items) && m.discovery.items.length <= 200) {
        if (m.discovery.items.length) catalog({version:1,updated:m.discovery.updated,items:m.discovery.items})
        discovery = {updated:m.discovery.updated,items:m.discovery.items,sources:m.discovery.sources || {}}
      }
    } catch { /* malformed discovery must not destroy the last valid data */ }
    return {version: 1, updated: m.updated, entries, discovery, shopping: shelfFacts(m.shopping), savings: normaliseSavings(m.savings) || old?.savings}
  } catch {
    return old
  } finally { clearTimeout(timer) }
}
export async function refresh(old) {
  const at = new Date().toISOString()
  const monitored = refreshMonitor(old.monitor)
  let feed
  try {
    const c = new AbortController(),
      timer = setTimeout(() => c.abort(), 12000)
    try {
      const r = await fetch('./catalog.json', {
        signal: c.signal,
        cache: 'no-store',
        credentials: 'omit',
        redirect: 'error',
      })
      if (!r.ok) throw Error()
      const raw = await r.text()
      if (raw.length > 1500000) throw Error()
      const latest = catalog(JSON.parse(raw))
      if (old.catalog && latest.updated < old.catalog.updated) throw Error()
      feed = {
        catalog: latest,
        success: at,
        log: [{ at, ok: true, count: latest.items.length }, ...old.log].slice(
          0,
          12,
        ),
      }
    } finally {
      clearTimeout(timer)
    }
  } catch {
    feed = { ...old, log: [{ at, ok: false }, ...old.log].slice(0, 12) }
  }
  const monitor = await monitored
  if (monitor) feed.monitor = monitor
  await put('feed', feed)
  return feed
}
