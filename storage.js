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
    return {version: 1, updated: m.updated, entries, discovery}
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
