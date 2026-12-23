import { today, gap, sevenClosed, sevenCutoffLabel } from './core.js'
export const esc = (x) =>
  String(x ?? '').replace(
    /[<>&"']/g,
    (c) =>
      ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&#39;' })[
        c
      ],
  )
const paths = {
  home: 'M3 10 12 3 21 10V20Q21 21 20 21H15V14H9V21H4Q3 21 3 20Z',
  ticket:
    'M3 5H21V9A3 3 0 0 0 21 15V19H3V15A3 3 0 0 0 3 9Z M15 5V7M15 11V13M15 17V19',
  book: 'M6 4Q6 3 7 3H17Q18 3 18 4V21L12 17L6 21Z',
  calendar:
    'M5 5H19Q21 5 21 7V19Q21 21 19 21H5Q3 21 3 19V7Q3 5 5 5M3 10H21M8 3V7M16 3V7M8 14H9M12 14H13M8 17H9',
  person: 'M16 8A4 4 0 1 1 8 8A4 4 0 1 1 16 8M4 21C4 13 20 13 20 21',
  bell: 'M4 17C7 14 4 4 12 4S17 14 20 17ZM10 20Q12 22 14 20M12 2V4',
  plus: 'M5 12H19M12 5V19',
  close: 'M6 6L18 18M6 18L18 6',
  right: 'M9 5L16 12L9 19',
  out: 'M7 17L19 5M9 5H19V15',
  clock: 'M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12M12 6V12L16 14',
  gift: 'M3 9H21V13H3ZM5 13V21H19V13M12 9V21M12 9C-1 9 8 -4 12 9C25 9 16 -4 12 9Z',
  check: 'M4 12L9 17L20 6',
  search: 'M18 10A7.5 7.5 0 1 1 3 10A7.5 7.5 0 1 1 18 10M16 16L21 21',
  filter:
    'M3 7H6M10 7H21M3 17H14M18 17H21M10 7A2 2 0 1 1 6 7A2 2 0 1 1 10 7M18 17A2 2 0 1 1 14 17A2 2 0 1 1 18 17',
  star: 'M12 2L15 8.5L22 9.5L17 14.5L18 21L12 18L6 21L7 14.5L2 9.5L9 8.5Z',
  receipt: 'M5 3L8 5L12 3L16 5L19 3V21L16 19L12 21L8 19L5 21ZM9 10H15M9 14H13',
  burger:
    'M3 10C3 1 21 1 21 10ZM3 14H8L11 16L14 14H21M4 18Q4 21 7 21H17Q20 21 20 18M10 7H10.2M14 7H14.2',
  candy:
    'M8 8C12 4 20 11 16 16C11 20 4 13 8 8ZM8 8L7 2L2 7L7 9M16 16L17 22L22 17L17 15M9 15L15 9',
  bag: 'M4 8H20L21 21H3ZM8 10V6A4 4 0 0 1 16 6V10',
  refresh: 'M20 5V10H15M20 10A8.3 8.3 0 1 0 20 15',
  trophy:
    'M6 3H18V9C18 18 6 18 6 9ZM6 5H2Q2 12 7 12M18 5H22Q22 12 17 12M12 16V21M8 21H16',
}
export const icon = (name, size = 21) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`
export const btn = (act, html, cls = '', key = '', label = '') =>
  `<button type="button" class="${cls}" data-a="${esc(act)}" data-k="${esc(key)}" ${label ? 'aria-label="' + esc(label) + '"' : ''}>${html}</button>`
export const link = (url, title, cls = 'link') =>
  url
    ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="${cls}">${esc(title)} ${icon('out', 16)}</a>`
    : ''
export const fmt = (d, full = true) =>
  d
    ? new Date(d + 'T12:00Z')
        .toLocaleDateString('ru-RU', {
          timeZone: 'UTC',
          day: 'numeric',
          month: full ? 'long' : 'short',
          year: full ? 'numeric' : undefined,
        })
        .replace(' г.', '')
    : 'Неизвестно'
export const amount = (v) =>
  v == null || v === ''
    ? 'Неизвестно'
    : Number(v).toLocaleString('ru-RU', { maximumFractionDigits: 2 }) + ' ₽'
export const badge = (t, cls = '') =>
  `<span class="badge ${cls}">${esc(t)}</span>`
export const field = (
  k,
  title,
  val = '',
  type = 'text',
  ph = '',
  req = false,
) =>
  `<label>${esc(title)}${req ? ' *' : ''}<input name="${k}" type="${type}" value="${esc(val)}" placeholder="${esc(ph)}" maxlength="3000" ${type === 'date' ? 'min="2000-01-01" max="2099-12-31"' : ''} ${type === 'number' ? 'inputmode="decimal" min="0" max="999999999.99" step="0.01"' : ''} ${req ? 'required' : ''}></label>`
export const select = (k, title, v, options) =>
  `<label>${esc(title)}<select name="${k}">${options
    .map((o) => {
      const [key, label] = Array.isArray(o) ? o : [o, o]
      return `<option value="${esc(key)}" ${key === v ? 'selected' : ''}>${esc(label)}</option>`
    })
    .join('')}</select></label>`
export const stageRow = (s) =>
  `<div class="stage" data-personal="${s.personal ? 1 : 0}" data-id="${esc(s.id)}">${field('name', 'Название этапа', s.name, 'text', 'Например, неделя 1')}<div class="pair">${field('draw', 'Розыгрыш', s.draw, 'date')}${field('result', s.personal ? 'Личная проверка' : 'Публикация итогов', s.result, 'date')}</div>${btn('removeStage', 'Убрать этап', 'text danger')}</div>`
export function due(a, live) {
  const cutoff = sevenCutoffLabel(a,live)
  if (cutoff) return sevenClosed(a,new Date(),live) ? 'Регистрация закрыта' : 'До ' + cutoff
  if (a.regStart && a.regStart > today(a.zone))
    return 'Регистрация с ' + fmt(a.regStart, false)
  if (a.buyEnd && a.buyEnd < today(a.zone) && a.regEnd && a.regEnd >= today(a.zone))
    return 'Покупки завершены · регистрация до ' + fmt(a.regEnd, false)
  if (!a.regEnd && a.buyEnd && a.buyEnd >= today(a.zone))
    return 'Покупки до ' + fmt(a.buyEnd, false)
  if (!a.regEnd && a.end && a.id?.startsWith('auto-'))
    return (a.end < today(a.zone) ? 'Участие завершено' : 'Участие до ' + fmt(a.end, false))
  if (!a.regEnd) return 'Срок регистрации неизвестен'
  const d = gap(a.regEnd, today(a.zone))
  return d < 0
    ? 'Регистрация закрыта'
    : d === 0
      ? 'Последний день регистрации'
      : 'До ' + fmt(a.regEnd, false)
}
export const block = (title, body, open = false) =>
  `<details ${open ? 'open' : ''}><summary>${esc(title)}</summary>${body}</details>`
export const head = (title, action = '') =>
  `<div class="row heading"><h2>${esc(title)}</h2>${action}</div>`
export const empty = (msg) => `<p class="panel muted">${esc(msg)}</p>`
export const dateLocal = (at) =>
  new Date(at).toLocaleString('ru-RU', {
    dateStyle: 'short',
    timeStyle: 'short',
  })
