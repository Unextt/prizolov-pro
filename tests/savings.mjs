import assert from 'node:assert/strict'
import { activeSavings,normaliseSavings } from '../savings.js'
const checkedAt='2026-12-19T16:35:00Z'
const active=new Date('2026-12-19T16:39:00Z')
const twoDaysLater=new Date('2026-12-22T12:00:00Z')
const coupon='https://fix-price.com/doc/pravila-provedeniya-akcii-promokod-edadil-na-400-rublei-s-01122026-po-31032027'
const magnit='https://magnit.ru/promo-product/2191340-detskie-igrushki?shopCode=992301'
const facts={kind:'coupon',code:'E-FIX400',discount:400,basket:1700,minimumFinal:700,
  startAt:'2026-11-30T21:01:00Z',endAt:'2027-03-31T20:59:59Z'}
const mag={kind:'discount',category:'Детские игрушки',percent:30,
  startAt:'2026-12-17T21:00:00Z',endAt:'2026-12-19T20:59:59Z'}
const entry=(url,facts,status='ok')=>({url,facts,status,checkedAt,verifiedAt:checkedAt})
const normal=(...entries)=>normaliseSavings({status:'ok',checkedAt,entries})
assert.deepEqual(activeSavings(null,active),[])
assert.equal(activeSavings(normal(entry(coupon,facts),entry(magnit,mag)),active).length,2)
assert.equal(activeSavings(normal(entry(coupon,facts),entry(magnit,mag)),new Date('2026-12-19T21:00:00Z')).length,1)
assert.equal(activeSavings(normal(entry(coupon,facts)),twoDaysLater).length,0)
assert.equal(activeSavings(normal(entry(coupon,facts,'unavailable')),active).length,1)
assert.equal(activeSavings(normal(entry(coupon,facts,'closed'),entry(magnit,mag,'review')),active).length,0)
assert.equal(normal(entry(coupon,{...facts,kind:'raffle'}),entry(magnit,{...mag,category:'Водка'})).entries.length,0)
assert.equal(normal(entry(coupon.replace('fix-price.com','example.org'),facts)).entries.length,0)
assert.equal(normal(entry(magnit,mag),entry(magnit,mag)).entries.length,1)
console.log('OK: savings isolated from contests, strict sources and scope, live/cached/expired/review')

const {normaliseRestaurants,activeRestaurants,restaurantWindow,restaurantSchedule}=await import('../savings.js')
const hoursUrl='https://kotelniki.setsushi.ru/promos/51'
const claim=[
  {type:'happy-hours',mode:'delivery',code:'3040',percent:10,from:'12:00',until:'15:00'},
  {type:'happy-hours',mode:'pickup',code:'3020',percent:20,from:'12:00',until:'15:00'},
]
const food = normaliseRestaurants({region:'Котельники',checkedAt,entries:[
  entry(hoursUrl,claim),
  entry('https://kotelniki.setsushi.ru/promos/16',[{type:'first-gift',mode:'unknown',code:'888',min:1799}]),
  entry('https://sushipati.ru/actions/4328',[{type:'delivery-gift',mode:'delivery',code:'ПАТИ',min:3800}],'review'),
]})
assert.equal(activeRestaurants(food,'all',active).length,3)
assert.equal(activeRestaurants(food,'delivery',active).length,1)
assert.equal(activeRestaurants(food,'venue',active).length,0)
assert.equal(activeRestaurants(food,'all',new Date('2026-12-20T16:35:01Z')).length,0)
assert.equal(normaliseRestaurants({region:'Люберцы',checkedAt,entries:[]}),null)
assert.equal(normaliseRestaurants({region:'Котельники',checkedAt,entries:[entry(hoursUrl,[claim[0],claim[0]])]}).entries.length,0)
console.log('OK: Kotelniki scope, exclusive channels, first-order method ambiguity, and 24h freshness')

const patiHours={type:'pati-hours',mode:'delivery',percent:10,from:'12:00',until:'22:00'}
const up={type:'up-birthday',mode:'venue',percent:15,min:1790,before:7,after:7}
const local=(...entries)=>normaliseRestaurants({region:'Котельники',checkedAt,entries})
const patiHoursUrl='https://sushipati.ru/actions/3741'
const upUrl='https://upsushi.ru/kotelniki/landing/promotions'
assert.equal(activeRestaurants(local(entry(patiHoursUrl,[patiHours]),entry(upUrl,[up])),'venue',active).length,1)
assert.equal(activeRestaurants(local(entry(patiHoursUrl,[patiHours],'unavailable')),'delivery',active).length,1)
assert.equal(activeRestaurants(local(entry(patiHoursUrl,[patiHours],'closed'),entry(upUrl,[up],'review')),'all',active).length,0)
assert.equal(restaurantWindow(claim[0],new Date('2026-12-21T08:59:59Z')),false)
assert.equal(restaurantWindow(claim[0],new Date('2026-12-21T09:00:00Z')),true)
assert.equal(restaurantWindow(claim[0],new Date('2026-12-21T12:00:00Z')),false)
assert.equal(restaurantWindow(claim[0],new Date('2026-12-25T10:00:00Z')),false)
assert.equal(restaurantWindow(patiHours,new Date('2026-12-25T14:00:00Z')),true)
assert.equal(restaurantWindow(patiHours,new Date('2026-12-26T14:00:00Z')),false)
assert.equal(restaurantWindow(up,active),null)
assert.deepEqual(restaurantSchedule(patiHours,new Date('2026-12-21T08:59:59Z')),{open:false,next:'сегодня, 12:00'})
assert.deepEqual(restaurantSchedule(claim[0],new Date('2026-12-24T12:00:00Z')),{open:false,next:'пн, 12:00'})
console.log('OK: Moscow schedule boundaries, local restaurant formats and stale/closed offers')

const vv='https://vkusvill.ru/promocodes/'
const voucher={kind:'vv-first',discount:200,basket:1000,code:'1раз'}
assert.equal(activeSavings(normal(entry(vv,voucher)),active).length,1)
assert.equal(activeSavings(normal(entry(vv,voucher,'unavailable')),active).length,1)
assert.equal(activeSavings(normal(entry(vv,voucher)),new Date('2026-12-20T16:35:01Z')).length,0)
assert.equal(activeSavings(normal(entry(vv,voucher,'closed')),active).length,0)
assert.equal(normal(entry(vv,{...voucher,startAt:checkedAt}),entry(vv.replace('vkusvill.ru','sample.test'),voucher)).entries.length,0)
console.log('OK: narrow public first-delivery coupon and 24h freshness')

const metro='https://online.metro-cc.ru/promo/promocode/'
const happy={kind:'metro-first',code:'HAPPY',percent:15,cap:1000}
assert.equal(activeSavings(normal(entry(metro,happy)),active).length,1)
assert.equal(activeSavings(normal(entry(metro,happy)),new Date('2026-12-20T16:35:01Z')).length,0)
assert.equal(activeSavings(normal(entry(metro,happy,'unavailable')),active).length,1)
assert.equal(activeSavings(normal(entry(metro,happy,'closed')),active).length,0)
assert.equal(normal(entry(metro,{...happy,cap:-1}),entry(metro,{...happy,code:'20NEW'})).entries.length,0)
const deluxe='https://deluxe.pizza/action/skidka-40'
const pizza={type:'deluxe-second',mode:'unknown',quantity:2,percent:40,size:32,code:'222'}
const pirogi='https://pirogi-osetinskie.ru/akczii/'
const pie={type:'pirogi-bundle',mode:'delivery',quantity:5}
const expanded=local(entry(deluxe,[pizza]),entry(pirogi,[pie]))
assert.equal(activeRestaurants(expanded,'all',active).length,2)
assert.equal(activeRestaurants(expanded,'pickup',active).length,0)
assert.equal(activeRestaurants(expanded,'delivery',active)[0].url,pirogi)
assert.equal(activeRestaurants(expanded,'all',new Date('2026-12-20T16:35:01Z')).length,0)
assert.deepEqual(restaurantSchedule(pizza,new Date('2026-12-19T12:00:00Z')),{open:false,next:'вс'})
assert.deepEqual(restaurantSchedule(pizza,new Date('2026-12-20T12:00:00Z')),{open:true})
console.log('OK: new sources, rotating weekly availability and 24-hour expiry, no invented modes or minimum')

const {activeDa}=await import('../savings.js')
const daBread={id:'123',name:'Хлеб Фермерский',pack:'200 г',priceKop:4490,wasKop:4990,
  startAt:'2026-12-16T21:00:00Z',endAt:'2026-12-23T20:59:59Z'}
const daHerring={id:'124',name:'Филе сельди',pack:'400 г',priceKop:19990,wasKop:22990,
  startAt:'2026-12-16T21:00:00Z',endAt:'2026-12-30T20:59:59Z'}
const daRaw={region:'Котельники',status:'ok',checkedAt,verifiedAt:checkedAt,shops:['Полевой проезд, стр. 1'],offers:[daBread,daHerring]}
const normDa=r=>normaliseSavings({status:'ok',checkedAt,entries:[],da:r}).da
assert.deepEqual(activeDa(normDa(daRaw),active).map(o=>o.id),['123','124'])
assert.equal(activeDa(normDa({...daRaw,status:'blocked'}),active).length,2)
assert.equal(activeDa(normDa({...daRaw,status:'review'}),active).length,0)
assert.equal(activeDa(normDa({...daRaw,region:'Люберцы'}),active).length,0)
assert.equal(activeDa(normDa({...daRaw,shops:[]}),active).length,0)
assert.equal(activeDa(normDa({...daRaw,offers:[{...daBread,pack:'персональный промокод'}]}),active).length,0)
assert.equal(activeDa(normDa({...daRaw,offers:[{...daBread,name:'Пиво 0,5 л'}]}),active).length,0)
assert.equal(activeDa(normDa({...daRaw,offers:[{...daBread,endAt:'2026-12-19T13:00:00Z'}]}),active).length,0)
const cutoff=new Date('2026-12-23T21:00:00Z'), last='2026-12-23T17:00:00Z'
assert.deepEqual(activeDa(normDa({...daRaw,verifiedAt:last,checkedAt:last}),cutoff).map(o=>o.id),['124'])
assert.equal(activeDa(normDa(daRaw),new Date('2026-12-20T16:35:01Z')).length,0)
assert.deepEqual(activeDa(normDa({...daRaw,offers:[daBread,{...daBread,priceKop:4290},daHerring]}),active).map(o=>o.id),['124'])
console.log('OK: official Да catalogue, Kotelniki branches, date-specific expiry, restricted products, 24-hour caution')

const {activeVvBulk, activeChibbis}=await import('../savings.js')
const vvRow={id:'55217',path:'/goods/goroshek-55217/',name:'Горошек',pack:'400 г',
  priceKop:13600,wasKop:15600,unit:'шт',minimum100:200,onlineOnly:true,endAt:'2026-12-20T20:59:59Z'}
const vvBulk={region:'Котельники',status:'ok',checkedAt,verifiedAt:checkedAt,address:'Кузьминская, 17',offers:[vvRow]}
const chibbis={region:'Котельники',status:'ok',checkedAt,verifiedAt:checkedAt,offers:[{id:'tanuki',name:'Тануки',basket:990}]}
const couponUrl='https://magnit.ru/akcii_uslovia_2'
const magnitFirst={kind:'magnit-first',code:'ДОСТАВКА25',basket:1000,cap:4000,startAt:'2023-08-31T21:00:00Z',endAt:'2026-12-31T20:59:59Z'}
const extra=normaliseSavings({status:'ok',checkedAt,entries:[entry(couponUrl,magnitFirst)],vvBulk,chibbis})
assert.equal(activeVvBulk(extra.vvBulk,active)[0].onlineOnly,true)
assert.equal(activeVvBulk(extra.vvBulk,twoDaysLater).length,0)
assert.equal(activeChibbis(extra.chibbis,active)[0].basket,990)
assert.equal(activeChibbis(extra.chibbis,new Date('2026-12-20T05:00:00Z')).length,0)
assert.equal(activeSavings(extra,active)[0].facts.code,'ДОСТАВКА25')
assert.equal(normal(entry(couponUrl+'?redirect=x',magnitFirst)).entries.length,0)
const badBulk={...vvBulk,offers:[{...vvRow,path:'//evil.test/goroshek-55217/'}]}
assert.equal(normaliseSavings({status:'ok',checkedAt,entries:[],vvBulk:badBulk}).vvBulk,null)
console.log('OK: official delivery coupons, multi-buy prices and address-sensitive loyalty dishes are isolated and expire')
const appCode={...magnitFirst,code:'ПРОСТО',profile:'app-formats',percent:25,cap:2000}
assert.equal(normal(entry(couponUrl,appCode)).entries.length,1)
assert.equal(normal(entry(couponUrl,{...appCode,profile:'unknown'})).entries.length,0)
assert.equal(normal(entry(couponUrl,{...appCode,percent:'25'})).entries.length,0)
const nearby=[
  entry('https://niyama.ru/about/bonus-program/',[{type:'niyama-pickup',mode:'pickup',percent:15}]),
  entry('https://beliysad.com/aktsii/besplatnaya-dostavka-edy-',[{type:'sad-delivery',mode:'delivery',percent:10,min:3000}]),
  entry('https://beliysad.com/aktsii/skidka-v-den-rozhdeniya',[{type:'sad-birthday',mode:'venue',percent:10,maxPeople:9}])
]
const officialLocal=normaliseRestaurants({region:'Котельники',checkedAt,entries:nearby})
for(const [mode,type] of [['pickup','niyama-pickup'],['delivery','sad-delivery'],['venue','sad-birthday']]) {
  const match=activeRestaurants(officialLocal,mode,active)
  assert.equal(match.length,1)
  assert.equal(match[0].f.type,type)
}
assert.equal(activeRestaurants(officialLocal,'all',twoDaysLater).length,0)
const badLocal=normaliseRestaurants({region:'Котельники',checkedAt,entries:[{...nearby[0],facts:[{type:'niyama-pickup',mode:'delivery',percent:15}]}]})
assert.equal(badLocal.entries.length,0)
const niyamaFirstLink='https://niyama.ru/promos/20_na_pervyy_zakaz_cherez_mobilnoe_prilozhenie/'
const niyamaFirst=entry(niyamaFirstLink,[{type:'niyama-first',mode:'delivery',percent:20,code:'SMART20'}])
const niyamaFeed=normaliseRestaurants({region:'Котельники',checkedAt,entries:[niyamaFirst,...nearby]})
assert.equal(activeRestaurants(niyamaFeed,'delivery',active).find(o=>o.f.type==='niyama-first').f.code,'SMART20')
assert.equal(activeRestaurants(niyamaFeed,'pickup',active).some(o=>o.f.code==='SMART20'),false)
const {yakitoriyaNewsletter}=await import('../savings.js')
const yakLive=new Date('2026-12-31T20:59:59Z')
assert.equal(yakitoriyaNewsletter('delivery',yakLive).min,1990)
assert.equal(yakitoriyaNewsletter('all',yakLive).site,'https://yakitoriya.ru/')
assert.equal(yakitoriyaNewsletter('pickup',yakLive),null)
assert.equal(yakitoriyaNewsletter('venue',yakLive),null)
assert.equal(yakitoriyaNewsletter('delivery',new Date('2026-12-31T21:00:00Z')),null)
