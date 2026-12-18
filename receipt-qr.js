import { validFiscal } from './core.js'

const invalid = () => Error('Это не QR российского кассового чека. Можно заполнить чек вручную.')
export function parseReceiptQr(raw) {
  if (typeof raw !== 'string' || raw.length > 256) throw invalid()
  const parts = raw.trim().split('&'), params = new Map()
  if (parts.length !== 6) throw invalid()
  for (const part of parts) {
    const m = /^(t|s|fn|i|fp|n)=([0-9.T]+)$/.exec(part)
    if (!m || params.has(m[1])) throw invalid()
    params.set(m[1], m[2])
  }
  if (params.get('n') !== '1') throw Error('Поддерживается QR чека покупки (тип 1). Возврат, коррекцию и другие операции можно записать вручную.')
  const time = /^(20\d\d)(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)?$/.exec(params.get('t'))
  const sum = /^(\d{1,9})(?:\.(\d{1,2}))?$/.exec(params.get('s'))
  const fiscal = Object.fromEntries(['fn','i','fp'].map(k => [k, params.get(k)]))
  if (!time || !sum || !validFiscal(fiscal)) throw invalid()
  const [,y,m,d,h,mi,se] = time
  const date = y+'-'+m+'-'+d, utc = new Date(Date.UTC(+y,+m-1,+d))
  if (utc.toISOString().slice(0,10) !== date || +h > 23 || +mi > 59 || +(se || 0) > 59) throw invalid()
  const cents = Number(sum[1])*100 + Number((sum[2] || '').padEnd(2,'0'))
  if (!Number.isSafeInteger(cents)) throw invalid()
  const amount = Math.floor(cents/100)+'.'+String(cents%100).padStart(2,'0')
  return {date,amount,cents,fiscal}
}

const allowedImage = /^(?:image\/(?:jpeg|png|webp|heic|heif|avif))$/i
export async function scanReceiptImage(file) {
  if (!file || file.size === 0 || file.size > 20*1024*1024) throw Error('Выберите фото размером до 20 МБ или введите данные вручную.')
  if (!(allowedImage.test(file.type) || (!file.type && /\.(?:jpe?g|png|webp|heic|heif|avif)$/i.test(file.name))))
    throw Error('Нужно фото JPEG, PNG, WebP, HEIC или AVIF. Если оно не открывается, введите данные вручную.')
  const url = URL.createObjectURL(file)
  const image = new Image()
  const canvas = document.createElement('canvas')
  let timer
  try {
    try {
      await Promise.race([
        new Promise((ok,no) => {image.onload=ok;image.onerror=no;image.src=url}),
        new Promise((_,no) => {timer=setTimeout(no,8000)}),
      ])
    } catch { throw Error('Не удалось открыть фото. Попробуйте другое фото или заполните чек вручную.') }
    const w=image.naturalWidth,h=image.naturalHeight
    if (!w || !h || w*h > 52_000_000) throw Error('Фото слишком большое. Обрежьте его до QR или заполните чек вручную.')
    try { await import('./vendor/jsQR-1.4.0.js') }
    catch { throw Error('Сканер недоступен. Заполните чек вручную или обновите приложение онлайн.') }
    const scale=Math.min(1,1600/Math.max(w,h))
    canvas.width=Math.max(1,Math.round(w*scale)); canvas.height=Math.max(1,Math.round(h*scale))
    const ctx=canvas.getContext('2d',{willReadFrequently:true})
    if (!ctx || typeof globalThis.jsQR !== 'function') throw Error('Сканер недоступен. Можно заполнить чек вручную.')
    ctx.drawImage(image,0,0,canvas.width,canvas.height)
    const raw=globalThis.jsQR(ctx.getImageData(0,0,canvas.width,canvas.height).data,canvas.width,canvas.height,{inversionAttempts:'attemptBoth'})
    if (!raw) throw Error('QR не читается. Сделайте фото ближе и без бликов или заполните чек вручную.')
    return parseReceiptQr(raw.data)
  } finally {
    clearTimeout(timer)
    URL.revokeObjectURL(url)
    image.onload=image.onerror=null
    image.removeAttribute('src')
    canvas.width=canvas.height=0
  }
}
