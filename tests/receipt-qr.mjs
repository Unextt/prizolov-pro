import assert from 'node:assert/strict'
import { parseReceiptQr } from '../receipt-qr.js'
import { backup, fresh, record, quickReceipt, fiscalDuplicate, validFiscal, receiptStates } from '../core.js'

const raw='t=20240229T073159&s=123.45&fn=0000000000000042&i=007&fp=0123456789&n=1'
const fiscal={fn:'0000000000000042',i:'007',fp:'0123456789'}
assert.deepEqual(parseReceiptQr(raw),{date:'2024-02-29',amount:'123.45',cents:12345,fiscal})
assert.equal(parseReceiptQr(raw.replace('073159','0731').replace('123.45','3.7')).amount,'3.70')
assert.equal(parseReceiptQr(raw.replace('123.45','999999999.99')).cents,99999999999)
assert.equal(parseReceiptQr(raw.split('&').reverse().join('&')).date,'2024-02-29')
for (const x of [
  'https://example.org',raw.replace('2024','2025'),raw.replace('0229','0431'),
  raw.replace('073159','243100'),raw.replace('073159','076159'),raw.replace('073159','073160'),
  raw.replace('123.45','123.456'),raw.replace('123.45','-12.00'),raw.replace('123.45','1000000000.00'),
  raw.replace('123.45','1e9'),raw.replace('123.45','1,25'),raw.replace('t=','t=%20'),
  raw.replace('fp=','i='),raw.replace('fn=','f='),raw.replace('0000000000000042','42'),
  raw+'&n=1', raw+'&mode=correction', raw.replace('n=1','n=2'),
  raw.replace('n=1','n=3'),raw.replace('n=1','n=4'),raw+' '.repeat(300)
]) assert.throws(()=>parseReceiptQr(x),x)
assert(validFiscal(fiscal))
assert(!validFiscal({...fiscal,i:7}))
assert(!validFiscal({...fiscal,number:'00042'}))
const p=record({title:'Чек тест',id:'qr-a',zone:'Europe/Moscow',stages:[]})
const old=quickReceipt(p), a={...quickReceipt(p),fiscal,state:receiptStates[0]}
assert(fiscalDuplicate({...a,id:'new',fiscal:{...fiscal,i:'7',fp:'123456789'}},[a]))
assert(!fiscalDuplicate(a,[a]))
assert(!fiscalDuplicate({...a,id:'new'},[old]))
assert(!fiscalDuplicate({...a,id:'new',fiscal:{...fiscal,i:'8'}},[a]))
const other=record({title:'Отдельная акция',id:'qr-b',zone:'Europe/Moscow',stages:[]})
p.receipts=[old,a];other.receipts=[{...a,id:'other'}]
const json=JSON.parse(JSON.stringify({...fresh(),items:[p,other]}))
assert.deepEqual(backup(json).items[0].receipts[1].fiscal,fiscal)
assert.equal(backup(json).items[0].receipts[1].number,'')
json.items[0].receipts[1].fiscal.fn=42
assert.throws(()=>backup(json))
console.log('PASS: strict fiscal QR, exact cents, legacy/cross-campaign backup and fiscal duplicate checks')
