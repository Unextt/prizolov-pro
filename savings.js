// No recommendation claims a code will be accepted by a particular user's cart.
export const savingsDirectory = 'https://fix-price.com/rules'
export const vvSavingsDirectory = 'https://vkusvill.ru/promocodes/'
export const vvBulkDirectory = 'https://vkusvill.ru/offers/bolshe-vygodney.html'
export const vvLocalShop = 'https://vkusvill.ru/shops/?shop_id=3261'
export const magnitCouponDirectory = 'https://magnit.ru/promo_rules'
export const chibbisDirectory = 'https://chibbis.ru/kotelniki/restaurants'
export const metroSavingsDirectory = 'https://online.metro-cc.ru/promo/promocode/'
export const daSavingsDirectory = 'https://market-da.ru/actions/'
export const daShopDirectory = 'https://market-da.ru/shops/'
const linkPattern = /^https:\/\/fix-price\.com\/doc\/pravila-provedeniya-akcii-promokod-edadil-na-([1-9]\d{1,3})-rublei-s-(\d{8})-po-(\d{8})$/
const magnitPattern=/^https:\/\/magnit\.ru\/promo-product\/([1-9]\d{4,10})-detskie-igrushki\?shopCode=[1-9]\d{3,10}$/
const instant = s => typeof s==='string' && /^20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s) && Number.isFinite(Date.parse(s)) && new Date(s).toISOString().replace('.000Z','Z')===s
const sourceStatuses = ['ok','blocked','unavailable','review']
const localeDay = new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Moscow',day:'2-digit',month:'2-digit',year:'numeric'})
function validCoupon(f, link) {
  return f && f.kind==='coupon' && Number.isInteger(f.discount) && f.discount===Number(link[1]) &&
    f.code==='E-FIX'+f.discount && f.discount>0 && Number.isInteger(f.basket) && f.basket>f.discount && f.basket<1e6 &&
    Number.isInteger(f.minimumFinal) && f.minimumFinal>0 && f.minimumFinal<=f.basket &&
    instant(f.startAt) && instant(f.endAt) && f.startAt<f.endAt &&
    localeDay.format(new Date(f.startAt)).replaceAll('/','')===link[2] &&
    localeDay.format(new Date(f.endAt)).replaceAll('/','')===link[3]
}
const validDiscount = f => f && f.kind==='discount' && f.category==='Детские игрушки' &&
  Number.isInteger(f.percent) && f.percent>=1 && f.percent<=99 &&
  instant(f.startAt) && instant(f.endAt) && f.startAt<f.endAt && Date.parse(f.endAt)-Date.parse(f.startAt)<=32*86400000
const validVv = f => f && f.kind==='vv-first' && /^[А-Яа-яЁёA-Za-z0-9-]{3,20}$/.test(f.code) &&
  Number.isInteger(f.discount) && f.discount>0 && f.discount<=9999 &&
  Number.isInteger(f.basket) && f.basket>f.discount && f.basket<1e6 && !f.startAt && !f.endAt
const validMetro = f => f && f.kind==='metro-first' && f.code==='HAPPY' &&
  Number.isInteger(f.percent) && f.percent>0 && f.percent<100 &&
  Number.isInteger(f.cap) && f.cap>0 && f.cap<=50000 && !f.startAt && !f.endAt

const daStatuses=[...sourceStatuses,'closed']
const daPrice=k=>Number.isSafeInteger(k) && k>0 && k<=5000000
const daText=(s,max)=>typeof s==='string' && s.length>0 && s.length<=max && !/[<>\p{C}]/u.test(s)
const daRestricted=/алкогол|безалкогол|(?<![А-Яа-яЁё])пив[оае](?![А-Яа-яЁё])|(?<![А-Яа-яЁё])(?:вино|вина|вине|ром|виски)(?![А-Яа-яЁё])|винный|сидр|водк|лик[её]р|коньяк|шампанск|табак|вейп|сигарет|кальян|розыгрыш|промокод|энергетическ|18\s*\+/iu
function normaliseDa(r) {
  if (!r || r.region!=='Котельники' || !daStatuses.includes(r.status) || !instant(r.checkedAt)) return null
  const base={region:r.region,status:r.status,checkedAt:r.checkedAt}
  if (!['ok','blocked','unavailable'].includes(r.status) || !instant(r.verifiedAt) || r.verifiedAt>r.checkedAt ||
      !Array.isArray(r.shops) || !r.shops.length || r.shops.length>10 || !r.shops.every(s=>daText(s,140)) ||
      !Array.isArray(r.offers) || r.offers.length>16) return r.status==='ok'?null:base
  const itemKey=o=>o.name.toLocaleLowerCase('ru')+'\x1f'+o.pack.toLocaleLowerCase('ru')
  const rows=r.offers.filter(o=>o && typeof o.id==='string' && /^\d{1,9}$/.test(o.id) && daText(o.name,130) &&
    daText(o.pack,165) && !daRestricted.test(o.name+' '+o.pack) && daPrice(o.priceKop) &&
    (o.wasKop===undefined || daPrice(o.wasKop) && o.wasKop>o.priceKop) && instant(o.startAt) && instant(o.endAt) &&
    o.startAt.endsWith('T21:00:00Z') && o.endAt.endsWith('T20:59:59Z') && o.startAt<o.endAt &&
    Date.parse(o.endAt)-Date.parse(o.startAt)<=32*86400000)
  const offers=rows.filter(o=>rows.filter(p=>p.id===o.id || itemKey(p)===itemKey(o)).length===1)
  if (!offers.length) return r.status==='ok'?null:base
  return {...base,verifiedAt:r.verifiedAt,shops:[...new Set(r.shops)],offers}
}
export function activeDa(r,now=new Date()) {
  const t=+now, v=Date.parse(r?.verifiedAt)
  if (!r?.offers || !Number.isFinite(t) || !Number.isFinite(v) || t<v || t-v>86400000 ||
      !['ok','blocked','unavailable'].includes(r.status)) return []
  return r.offers.filter(o=>t>=Date.parse(o.startAt) && t<=Date.parse(o.endAt))
    .sort((a,b)=>a.endAt.localeCompare(b.endAt))
}
function normaliseVvBulk(raw) {
  if (!raw || raw.region!=='Котельники' || !daStatuses.includes(raw.status) || !instant(raw.checkedAt)) return null
  const base={region:raw.region,status:raw.status,checkedAt:raw.checkedAt}
  if (!['ok','blocked','unavailable'].includes(raw.status) || !instant(raw.verifiedAt) || raw.verifiedAt>raw.checkedAt ||
      raw.address!=='Кузьминская, 17' || !Array.isArray(raw.offers) || raw.offers.length>40) return raw.status==='ok'?null:base
  const rows=raw.offers.filter(o=>o && typeof o.path==='string' && typeof o.id==='string' &&
    /^\d{1,9}$/.test(o.id) && /^\/goods\/[a-z0-9][a-z0-9-]{0,135}-[0-9]{1,9}\/$/.test(o.path) && o.path.endsWith('-'+o.id+'/') &&
    daText(o.name,150) && !daRestricted.test(o.name) && typeof o.pack==='string' &&
    (!o.pack || /^\d+(?:[.,]\d+)? (?:г|кг|л|мл|шт)$/.test(o.pack)) && daPrice(o.priceKop) && daPrice(o.wasKop) && o.wasKop>o.priceKop &&
    ['шт','кг'].includes(o.unit) && Number.isInteger(o.minimum100) && o.minimum100>0 && o.minimum100<=10000 &&
    (o.unit==='кг' || o.minimum100>=200 && o.minimum100%100===0) && typeof o.onlineOnly==='boolean' && instant(o.endAt) &&
    o.endAt.endsWith('T20:59:59Z') && Date.parse(o.endAt)-Date.parse(raw.verifiedAt)<=32*86400000)
  const offers=rows.filter(o=>rows.filter(p=>p.id===o.id).length===1)
  if (!offers.length) return raw.status==='ok'?null:base
  return {...base,verifiedAt:raw.verifiedAt,address:raw.address,offers}
}
export function activeVvBulk(raw,now=new Date()) {
  const t=+now,v=Date.parse(raw?.verifiedAt)
  return raw?.offers && t>=v && t-v<=86400000 ? raw.offers.filter(o=>t<=Date.parse(o.endAt)) : []
}
const magnitDeliveryPattern=/^https:\/\/magnit\.ru\/akcii_uslovia_[1-9]\d{0,3}$/
const validMagnitDelivery=f=>f && f.kind==='magnit-first' &&
  (f.profile==='app-formats'?Number.isInteger(f.percent) && f.percent>0 && f.percent<=99:f.profile===undefined && f.percent===undefined) &&
  typeof f.code==='string' && /^[А-ЯЁA-Z0-9][А-ЯЁA-Z0-9-]{2,19}$/.test(f.code) &&
  Number.isInteger(f.basket) && f.basket>=100 && f.basket<1e6 && Number.isInteger(f.cap) && f.cap>=100 && f.cap<1e5 &&
  instant(f.startAt) && instant(f.endAt) && f.startAt.endsWith('T21:00:00Z') && f.endAt.endsWith('T20:59:59Z') &&
  f.startAt<f.endAt && Date.parse(f.endAt)-Date.parse(f.startAt)<=5*366*86400000
function normaliseChibbis(r) {
  if (!r || r.region!=='Котельники' || r.status!=='ok' || !instant(r.checkedAt) ||
      !instant(r.verifiedAt) || r.verifiedAt!==r.checkedAt || !Array.isArray(r.offers) || r.offers.length>20) return null
  const rows=r.offers.filter(o=>o && typeof o.id==='string' && /^[a-z0-9-]{1,60}$/.test(o.id) &&
    daText(o.name,70) && !daRestricted.test(o.name) && Number.isInteger(o.basket) && o.basket>=100 && o.basket<1e5)
  return {verifiedAt:r.verifiedAt,offers:rows.filter(o=>rows.filter(p=>p.id===o.id).length===1)}
}
export function activeChibbis(r,now=new Date()) {
  const t=+now,v=Date.parse(r?.verifiedAt)
  return r?.offers && t>=v && t-v<=12*60*60*1000 ? r.offers : []
}
const storeRules = new Map([[vvSavingsDirectory,validVv],[metroSavingsDirectory,validMetro]])
export function normaliseSavings(raw) {
  if (!raw || !sourceStatuses.includes(raw.status) || !instant(raw.checkedAt) || !Array.isArray(raw.entries) || raw.entries.length>30) return null
  const seen=new Set(), entries=[]
  for(const r of raw.entries) {
    const url=typeof r?.url==='string' && r.url, link=url && linkPattern.exec(url), mag=url && magnitPattern.exec(url), magCode=url && magnitDeliveryPattern.test(url), store=storeRules.get(url)
    if ((!link && !mag && !magCode && !store) || seen.has(url) || ![...sourceStatuses,'closed'].includes(r.status) || !instant(r.checkedAt)) continue
    const facts = ['ok','blocked','unavailable'].includes(r.status) && instant(r.verifiedAt) && r.verifiedAt<=r.checkedAt && (link?validCoupon(r.facts,link):store?store(r.facts):magCode?validMagnitDelivery(r.facts):validDiscount(r.facts)) ? r.facts : null
    if (r.status==='ok' && !facts) continue
    entries.push({url,status:r.status,checkedAt:r.checkedAt,...(facts?{facts,verifiedAt:r.verifiedAt}:{})})
    seen.add(url)
  }
  const sources=Object.fromEntries(['fix','magnit','vv','metro','da','vvBulk','magnitDelivery','chibbis'].filter(k=>[...sourceStatuses,'closed'].includes(raw.sources?.[k]))
    .map(k=>[k,raw.sources[k]]))
  return {status:raw.status,checkedAt:raw.checkedAt,sources,entries,da:normaliseDa(raw.da),vvBulk:normaliseVvBulk(raw.vvBulk),chibbis:normaliseChibbis(raw.chibbis),restaurants:normaliseRestaurants(raw.restaurants)}
}
const restaurantRules = new Map([
  ["https://niyama.ru/promos/20_na_pervyy_zakaz_cherez_mobilnoe_prilozhenie/","niyama-first"],
  ["https://beliysad.com/aktsii/besplatnaya-dostavka-edy-","sad-delivery"],
  ["https://beliysad.com/aktsii/skidka-v-den-rozhdeniya","sad-birthday"],
  ["https://niyama.ru/about/bonus-program/","niyama-pickup"],
  ['https://kotelniki.setsushi.ru/promos/16','first-gift'],
  ['https://kotelniki.setsushi.ru/promos/31','pickup-gift'],
  ['https://kotelniki.setsushi.ru/promos/51','happy-hours'],
  ['https://sushipati.ru/actions/4328','delivery-gift'],
  ['https://sushipati.ru/actions/3741','pati-hours'],
  ['https://upsushi.ru/kotelniki/landing/promotions','up-birthday'],
  ['https://deluxe.pizza/action/skidka-40','deluxe-second'],
  ['https://pirogi-osetinskie.ru/akczii/','pirogi-bundle'],
])
const hour=/^(?:[01]\d|2[0-3]):[0-5]\d$/
const clockMsk=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Moscow',weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
const scheduledDays = {'happy-hours':['Mon','Tue','Wed','Thu'],'pati-hours':['Mon','Tue','Wed','Thu','Fri'],
  'deluxe-second':['Sun','Mon','Tue','Wed','Thu']}
const goodPercent = p => Number.isInteger(p) && p>0 && p<=99
const goodMin = p => Number.isInteger(p) && p>0 && p<=50000
function validRestaurant(f,type) {
  if (!f || f.type!==type) return false
  const time=hour.test(f.from) && hour.test(f.until) && f.from<f.until
  if (type==='niyama-first') return f.mode==='delivery' && goodPercent(f.percent) &&
    typeof f.code==='string' && /^[А-ЯЁA-Z0-9-]{3,20}$/.test(f.code) && f.min===undefined
  if (type==='sad-delivery') return f.mode==='delivery' && goodPercent(f.percent) && goodMin(f.min) && f.code===undefined
  if (type==='sad-birthday') return f.mode==='venue' && goodPercent(f.percent) &&
    Number.isInteger(f.maxPeople) && f.maxPeople>=1 && f.maxPeople<=30 && f.code===undefined
  if (type==='niyama-pickup') return f.mode==='pickup' && goodPercent(f.percent) && f.code===undefined && f.min===undefined
  if (type==='pirogi-bundle') return f.mode==='delivery' && Number.isInteger(f.quantity) && f.quantity>=2 && f.quantity<=19
  if (type==='deluxe-second') return f.mode==='unknown' && goodPercent(f.percent) && f.quantity===2 &&
    Number.isInteger(f.size) && f.size>=20 && f.size<50 && typeof f.code==='string' && /^\d{3,8}$/.test(f.code)
  if (type==='pati-hours') return f.mode==='delivery' && goodPercent(f.percent) && time
  if (type==='up-birthday') return f.mode==='venue' && goodPercent(f.percent) && goodMin(f.min) &&
    [f.before,f.after].every(x=>Number.isInteger(x) && x>=0 && x<=31)
  if (typeof f.code!=='string' || !/^[А-ЯЁA-Z0-9-]{3,20}$/.test(f.code)) return false
  if (type==='happy-hours') return ['delivery','pickup'].includes(f.mode) && goodPercent(f.percent) && time
  const expected={'first-gift':'unknown','pickup-gift':'pickup','delivery-gift':'delivery'}
  return expected[type]===f.mode && goodMin(f.min)
}
const week=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'], ruWeek=['вс','пн','вт','ср','чт','пт','сб']
export function restaurantSchedule(f,now=new Date()) {
  if (!Object.hasOwn(scheduledDays,f.type)) return null
  const days=scheduledDays[f.type]
  const msk=Object.fromEntries(clockMsk.formatToParts(now).map(({type,value})=>[type,value]))
  const at=msk.hour+':'+msk.minute
  // End time is exclusive; the next visiting window is not a new campaign.
  const wholeDay=f.type==='deluxe-second'
  if (days.includes(msk.weekday) && (wholeDay || at>=f.from && at<f.until)) return {open:true}
  for (let i=0;i<=7;i++) {
    const j=(week.indexOf(msk.weekday)+i)%7
    if (days.includes(week[j]) && (i>0 || at<f.from))
      return {open:false,next:(i===0?'сегодня':ruWeek[j])+(wholeDay?'':', '+f.from)}
  }
  return {open:false}
}
export function restaurantWindow(f,now=new Date()) {
  return restaurantSchedule(f,now)?.open ?? null
}
export function normaliseRestaurants(raw) {
  if (!raw || raw.region!=='Котельники' || !instant(raw.checkedAt) || !Array.isArray(raw.entries) || raw.entries.length>16) return null
  const registry=new Set(), entries=[]
  for(const r of raw.entries){
    if (!r || !restaurantRules.has(r.url) || registry.has(r.url) || ![...sourceStatuses,'closed'].includes(r.status) || !instant(r.checkedAt)) continue
    const type=restaurantRules.get(r.url)
    const facts=instant(r.verifiedAt) && r.verifiedAt<=r.checkedAt && !['review','closed'].includes(r.status) &&
      Array.isArray(r.facts) && r.facts.length===(type==='happy-hours'?2:1) &&
      new Set(r.facts.map(f=>f?.mode)).size===r.facts.length &&
      r.facts.every(f=>validRestaurant(f,type)) ? r.facts : null
    if (r.status==='ok' && !facts) continue
    entries.push({url:r.url,status:r.status,...(facts?{facts,verifiedAt:r.verifiedAt}:{})})
    registry.add(r.url)
  }
  const sources=Object.fromEntries(['setsushi','sushipati','upsushi','deluxe','pirogi','niyama','niyamaDelivery','beliysad'].filter(k=>sourceStatuses.includes(raw.sources?.[k]?.status))
    .map(k=>[k,raw.sources[k].status]))
  return {region:raw.region,checkedAt:raw.checkedAt,sources,entries}
}
export function activeRestaurants(data,mode='all',now=new Date()) {
  const t=+now
  return (data?.entries || []).flatMap(r=>r.facts && !['review','closed'].includes(r.status) &&
    Date.parse(r.verifiedAt)<=t && t-Date.parse(r.verifiedAt)<=24*60*60*1000
    ? r.facts.filter(f=>mode==='all' || f.mode===mode).map(f=>({url:r.url,verifiedAt:r.verifiedAt,status:r.status,f}))
    : [])
}
export function activeSavings(feed, now=new Date()) {
  const t=+now, freshness=48*60*60*1000, groups=new Map()
  for (const r of feed?.entries || []) {
    const undated=storeRules.has(r.url)
    if (!r.facts || ['review','closed'].includes(r.status) || Date.parse(r.verifiedAt)>t ||
      t-Date.parse(r.verifiedAt)>(undated || magnitDeliveryPattern.test(r.url)?freshness/2:freshness) ||
      !undated && (t<Date.parse(r.facts.startAt) || t>Date.parse(r.facts.endAt))) continue
    const key=(undated || magnitDeliveryPattern.test(r.url)?r.facts.kind+':':'')+(r.facts.code || magnitPattern.exec(r.url)?.[1])
    const group=groups.get(key) || []
    group.push(r)
    groups.set(key,group)
  }
  return [...groups.values()].filter(g=>g.every(r=>JSON.stringify(r.facts)===JSON.stringify(g[0].facts)))
    .map(g=>g.sort((a,b)=>b.verifiedAt.localeCompare(a.verifiedAt))[0])
    .sort((a,b)=>(Date.parse(a.facts.endAt)||Infinity)-(Date.parse(b.facts.endAt)||Infinity))
}

// Manually checked official offer; do not treat as a reusable code or a
// successful automated scan. The stated expiry is inclusive in Moscow.
export function yakitoriyaNewsletter(mode,now=new Date()) {
  const t=+now
  if (!['all','delivery'].includes(mode) || !(t>=Date.parse('2026-12-21T18:16:14Z') && t<Date.parse('2026-12-31T21:00:00Z'))) return null
  return {min:1990,end:'2026-12-31',rules:'https://yakitoriya.ru/roll-za-podpisku-usloviya',site:'https://yakitoriya.ru/'}
}
