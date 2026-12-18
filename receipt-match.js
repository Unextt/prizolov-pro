import { today } from './core.js'

// Explicit, campaign-specific clues from curated product and rules fields.
// A clue is never proof of a qualifying SKU, quantity, spend or registration.
const drink = ['сок','нектар','напиток','газировка','морс','лимонад']
const candy = ['батончик','бат','шоколад','шок']
const dobry = {any:['добрый','dobry'],with:drink}
const hints = {
  'korkunov-26': [{any:['коркунов','korkunov']}],
  'miratorg-razmoroz-26': [{any:['мираторг','miratorg'],with:['пельмени','пельм']}],
  '5ka-newyear-26': [{any:['агуша','j7','ламбер','фругурт','мажитель','домик в деревне']},{any:['чудо','neo'],with:['йогурт','творог','молоко','десерт','напиток']}],
  'skittles-fix-26': [{any:['skittles','скитлс','скиттлс']}],
  'dobry-fix-26': [dobry,{any:['burn','берн'],with:['напиток','энергетик','энерг']}],
  'dobry-5ka-26': [dobry],
  'dobry-monetka-26': [dobry],
  'dobry-lenta-26': [dobry],
  'dobry-edadeal-26': [dobry],
  'nuts-fix-26': [{any:['nuts','натс','goodmix','гудмикс','good mix'],with:candy}],
  'zollider-5ka-26': [{any:['zollider','золлидер','золлидэр']}],
  'viola-5ka-26': [{any:['viola','виола'],with:['сыр','сырный']}],
  'borjomi-5ka-26': [{any:['borjomi','боржоми']}],
  'lays-5ka-26': [{any:['lays','lay s','лейс','лэйс'],with:['чипсы','чипс']}],
  'greenfield-club-26': [{any:['greenfield','гринфилд'],with:['чай','чайн','черный','зеленый']}],
  'ferrero-newyear-26': [{any:['ferrero rocher','ферреро роше','raffaello','рафаэлло'],with:['конфеты','конф']}],
  'malutka-magnit-26': [{any:['малютка','malutka'],with:['смесь','молочная','nutricia']}],
  'mms-newyear-26': [{any:['m m s','mm s','mms','эм энд эмс','skittles','скитлс','скиттлс']}],
  'whiskas-5ka-newyear-26': [{any:['whiskas','вискас'],with:['влажный','пауч','паштет','рагу','желе','соус']}],
  'felix-lenta-26': [{any:['felix','феликс'],with:['корм','пауч','рагу','желе','соус']}],
  'ritter-sport-lenta-26': [{any:['ritter sport','риттер спорт']}],
  'gp-batteries-26': [{any:['gp','джи пи'],with:['батарейки','батарейка','батар','batap','элемент питания']}],
}

const latin = {а:'a',в:'b',с:'c',е:'e',к:'k',м:'m',н:'h',о:'o',р:'p',т:'t',х:'x',у:'y'}
const cyr = Object.fromEntries(Object.entries(latin).map(([k,v])=>[v,k]))
const replaceChars = (s,map) => [...s].map(c=>map[c] || c).join('')
const tokens = s => String(s || '').normalize('NFKC').toLowerCase().replace(/ё/g,'е').replace(/[^a-zа-я0-9]+/g,' ').trim()
const variants = s => {
  const clean=tokens(s)
  const mapMixed=map => clean.split(' ').map(w => /[a-z]/.test(w) && /[а-я]/.test(w) ? replaceChars(w,map) : w).join(' ')
  return [...new Set([clean,mapMixed(latin),mapMixed(cyr)])].map(t=>' '+t+' ')
}
const phrase = (xs,name) => xs.some(s=>s.includes(' '+tokens(name)+' '))
const retailerNames = {'Пятёрочка':['пятерочка','5ка'],'Fix Price':['fix price','фикс прайс'],'Магнит':['магнит'],'Магнит у дома':['магнит у дома'],'Перекрёсток':['перекресток','perekrestok'],'Лента':['лента','lenta'],'Гипер Лента':['гипер лента','гиперлента'],'Монетка':['монетка'],'Победа':['победа'],'Ozon Fresh':['ozon fresh','озон фреш'],'М.Косметик':['м косметик'],'Магнит Аптека':['магнит аптека']}
export const receiptStores=Object.keys(retailerNames)
const knownStore = value => receiptStores.find(k=>retailerNames[k].includes(tokens(value))) || ''
const allowedStore = (expected, observed) => {
  if (!observed || !expected || /^любой/i.test(expected)) return true
  const stores=String(expected).split(/[,;]/).map(v=>knownStore(v.trim()))
  if (stores.some(v=>!v)) return true
  if (stores.some(v=>v===observed)) return true
  return (observed==='Магнит' && stores.includes('Магнит у дома')) ||
    (observed==='Магнит у дома' && stores.includes('Магнит')) ||
    (observed==='Лента' && stores.includes('Гипер Лента')) ||
    (observed==='Гипер Лента' && stores.includes('Лента'))
}
const iso = value => {
  if (!/^20\d\d-\d\d-\d\d$/.test(value || '')) return ''
  const d=new Date(value+'T00:00:00Z')
  return Number.isFinite(+d) && d.toISOString().slice(0,10)===value ? value : ''
}
function inferredDate(lines) {
  const dates=new Set()
  for (const raw of lines.slice(0,18)) {
    const m=/^\s*(?:(?:дата(?:\s*и\s*время)?|дата покупки)\s*[:=-]?\s*)?(\d{2})[./](\d{2})[./](20\d\d)(?=\s|$)/i.exec(raw)
    const z=/^\s*(?:дата\s*[:=-]?\s*)?(20\d\d-\d\d-\d\d)(?=\s|$)/i.exec(raw)
    const d=iso(z?.[1] || (m ? m[3]+'-'+m[2]+'-'+m[1] : ''))
    if (d) dates.add(d)
  }
  return dates.size===1 ? [...dates][0] : ''
}
const metadata=/^(?:(?:кассовый )?чек|кассир|телефон|адрес|магазин|регистрация|сумма|итого|итог|скидка|возврат|спасибо|инн|фн|фд|фп|дата|промокод|баланс|оплата|наличными|ао|ооо|ип)(?:\s|$)/
export function matchReceiptPromos(input, cards, {date,store,now=new Date()}={}) {
  const lines=String(input || '').slice(0,16000).split(/\r?\n/).slice(0,350)
  const headerStores=new Set(lines.slice(0,12).map(l=>knownStore(l.replace(/^\s*магазин\s*[:=-]?\s*/i,''))).filter(Boolean))
  const receiptDate=iso(date) || inferredDate(lines)
  const receiptStore=knownStore(store) || (headerStores.size===1 ? [...headerStores][0] : '')
  if (lines.slice(0,12).some(l=>/^(?:(?:кассовый )?чек )?возврат (?:прихода|расхода)(?: |$)/.test(tokens(l))))
    return {matches:[],covered:0,receiptDate,receiptStore,rejected:'Это чек возврата. Для поиска подойдёт чек покупки.'}
  const products=lines.flatMap(line=>{
    const raw=line.trim(), norm=tokens(raw)
    if (!norm || norm.length>240 || metadata.test(norm) || knownStore(raw)) return []
    return [{raw,forms:variants(raw)}]
  })
  const matches=[]
  let covered=0
  for (const a of cards) {
    if (!Object.hasOwn(hints,a.id) || !a.rules && !a.site) continue
    const day=today(a.zone,now), purchase=receiptDate || day
    if (purchase>day || (a.regEnd||a.end||'')<day) continue
    if ([a.start,a.buyStart].some(v=>v && purchase<v) || [a.end,a.buyEnd].some(v=>v && purchase>v)) continue
    covered++
    if (!allowedStore(a.store,receiptStore)) continue
    const evidence=[]
    for (const item of products) {
      if (hints[a.id].some(({any,with:needs})=>any.some(v=>phrase(item.forms,v)) &&
        (!needs || needs.some(v=>phrase(item.forms,v)))) && !evidence.includes(item.raw)) evidence.push(item.raw)
      if (evidence.length===3) break
    }
    if (evidence.length) matches.push({campaign:a,evidence})
  }
  return {matches,covered,receiptDate,receiptStore}
}
