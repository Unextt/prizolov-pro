import assert from 'node:assert/strict'
import fs from 'node:fs'
import {matchReceiptPromos} from '../receipt-match.js'

const catalog=JSON.parse(fs.readFileSync(new URL('../catalog.json',import.meta.url))).items
const now = new Date('2026-12-18T12:00:00Z')
const find = (value,opts={},rows=catalog)=>matchReceiptPromos(value,rows,{now,...opts})
const ids = result=>result.matches.map(m=>m.campaign.id)
const sample='ЛЕНТА\n18.12.2026\nШОК RITTЕR SPORT МОЛ 100Г 159.99\nBATAP GP ALK AA 2ШТ 129.90\nИТОГ 289.89'
const a=find(sample)
assert.deepEqual(ids(a),['ritter-sport-lenta-26','gp-batteries-26'])
assert.equal(a.receiptStore,'Лента')
assert.equal(a.receiptDate,'2026-12-18')
assert(!a.matches.some(m=>m.evidence.join('').includes('ИТОГ')))
assert.deepEqual(ids(find(sample.replace('ЛЕНТА','Пятёрочка'))),['gp-batteries-26'])
assert.deepEqual(ids(find(sample.replace('18.12.2026','01.11.2025'))),[])
assert.deepEqual(ids(find('Лента\nGP\nБатарейки других брендов\nИтого 1000')),[])
assert.deepEqual(ids(find('Лента\nБАТАР GP AA 39.90\nИТОГ 501.00')),['gp-batteries-26'])
assert.equal(find('ВОЗВРАТ ПРИХОДА\n'+sample).matches.length,0)
assert(find('ВОЗВРАТ ПРИХОДА\n'+sample).rejected)
assert.deepEqual(ids(find('МАГНИТ\nПельмени\nКолбаса Мираторг')),[])
assert(ids(find('МАГНИТ\nПельмени МИРАТOРГ 99.00')).includes('miratorg-razmoroz-26'))
assert(ids(find('РИТТЕР СПОРТ 100 г 159.00')).includes('ritter-sport-lenta-26'))
const ritter=catalog.find(a=>a.id==='ritter-sport-lenta-26')
const registerOnly={...ritter,buyEnd:'2026-12-17',regEnd:'2026-12-31'}
assert(ids(find('Лента\nДата: 17.12.2026\nRITTER SPORT 100 Г',{},[registerOnly])).includes(ritter.id))
assert.deepEqual(ids(find('Лента\nRITTER SPORT 100 Г',{},[registerOnly])),[])
assert.deepEqual(ids(find(sample,{date:'2027-01-02'})),[])
assert.equal(find('ИТОГ 9999',{},[{...ritter,id:'auto-generic'}]).covered,0)
console.log('PASS matching item lines, exact hints, OCR variants, dates/store, register-only, returns and total boundaries')
