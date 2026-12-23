"""Mobile regression of old/current public feeds and pristine saved Gurman records. Run from repo root; CHROME, ENGINES optional."""
import os, json, shutil, tempfile, threading, copy, sys
from pathlib import Path
from datetime import datetime,timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
root=Path.cwd()
sys.path.insert(0,str(root/'scripts'))
from gurman import GURMAN_ID,correct_cached_gurman
# December 23 live monitor row, reduced to the original public card fields.
legacy=dict(id=GURMAN_ID,title="Выиграй iPhone 18 Pro",store="Мясной Гурман",region="",
    kind="Покупка или заказ",zone="Europe/Moscow",site="https://shopgurman.ru/iphonezakolbasu/",
    source="https://shopgurman.ru/iphonezakolbasu/",checked="2026-12-23",start="2026-12-01",
    end="2026-12-27",summary="Период участия по данным организатора. Проверьте точное время и условия на сайте.",
    point="Автоматическое обнаружение; не проверено редактором.",stages=[],
    rules="https://shopgurman.ru/iphonezakolbasu/rules.html",awards="iPhone 18 Pro",
    buyStart="2026-12-01",buyEnd="2026-12-27",min="600")
old=dict(version=1,updated="2026-12-23T01:24:22Z",entries={},
         discovery=dict(updated="2026-12-23",items=[legacy],sources={}))
fresh=correct_cached_gurman(copy.deepcopy(legacy))
assert fresh['min']=='800' and legacy['min']=='600'
old['discovery']['items']=[legacy]
new=copy.deepcopy(old);new['discovery']['items']=[fresh]
new['updated']='2026-12-23T02:00:00Z'
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
with tempfile.TemporaryDirectory() as d:
  site=Path(d)/'app';shutil.copytree(root,site,ignore=shutil.ignore_patterns('.git','tests','scripts','.github'))
  storage=site/'storage.js'
  storage.write_text(storage.read_text().replace('https://raw.githubusercontent.com/Unextt/prizolov-pro/refs/heads/monitor-data/monitor.json','./monitor-fixture.json'))
  (site/'catalog.json').write_text(json.dumps({'version':1,'updated':'2026-12-23','items':[]}))
  fixture=site/'monitor-fixture.json'
  with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(site))) as server,sync_playwright() as pw:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    for engine in os.getenv('ENGINES','chromium,webkit').split(','):
      browser=getattr(pw,engine).launch(**({'executable_path':os.getenv('CHROME'),'args':['--disable-dev-shm-usage']} if engine=='chromium' else {}))
      for label,feed in [('cached',old),('corrected',new)]:
        fixture.write_text(json.dumps(feed,ensure_ascii=False))
        c=browser.new_context(viewport={'width':393,'height':852},is_mobile=True,has_touch=True,timezone_id='Europe/Moscow')
        page=c.new_page();page.clock.set_fixed_time(datetime(2026,12,23,10,0,tzinfo=timezone.utc));errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
        page.goto(f'http://127.0.0.1:{server.server_port}/')
        page.locator('nav button').nth(1).click()
        target=page.locator('.card').filter(has_text='Выиграй iPhone 18 Pro')
        expect(target).to_have_count(1,timeout=10000)
        expect(target).to_contain_text('5 отдельных чеков')
        expect(target).to_contain_text('4 000 ₽')
        expect(target).to_contain_text('доставка не участвует')
        for budget,count in [('600',0),('799',0),('800',1)]:
          page.locator('[data-a=filters]').click()
          page.locator('input[name=max]').fill(budget)
          page.get_by_role('button',name='Применить').click()
          expect(target).to_have_count(count)
        target.locator('[data-a=detail]').first.click()
        expect(page.locator('dialog')).to_contain_text('800 ₽')
        expect(page.locator('dialog')).not_to_contain_text('600 ₽')
        expect(page.locator('dialog')).not_to_contain_text('Открыть регистрацию')
        expect(page.locator('dialog').locator('a[href="https://shopgurman.ru/iphonezakolbasu/rules.html"]')).to_have_count(1)
        page.locator('dialog [data-a=join]').click()
        page.locator('dialog [data-a=quickReceipt]').click()
        expect(page.locator('dialog')).to_contain_text('Чеки · 1')
        page.reload();page.locator('nav button').nth(2).click()
        expect(target).to_have_count(1)
        target.locator('[data-a=detail]').first.click()
        expect(page.locator('dialog')).to_contain_text('Чеки · 1')
        page.evaluate("""async legacy => {
          const {record,quickReceipt,fresh}=await import('./core.js');
          const {signature}=await import('./storage.js');
          const a=record(legacy); a.revision=signature(legacy);
          a.receipts.push({...quickReceipt(a),note:'Личный старый чек'});
          const d=fresh(); d.items=[a];
          const db=await new Promise((ok,no)=>{const r=indexedDB.open('prizolov-pro',1);r.onsuccess=()=>ok(r.result);r.onerror=no});
          await new Promise((ok,no)=>{const t=db.transaction('records','readwrite');t.objectStore('records').put({data:d,revision:99},'local');t.oncomplete=ok;t.onerror=no});
          db.close();
        }""",legacy)
        saved=lambda: page.evaluate("""async () => {const db=await new Promise(ok=>{const r=indexedDB.open('prizolov-pro',1);r.onsuccess=()=>ok(r.result)}); const a=await new Promise(ok=>{const r=db.transaction('records').objectStore('records').get('local');r.onsuccess=()=>ok(r.result)});db.close();return a.data.items[0]}""")
        before=saved()
        page.reload();page.locator('nav button').nth(1).click()
        for budget,count in [('600',0),('799',0),('800',1)]:
          page.locator('[data-a=filters]').click()
          page.locator('input[name=max]').fill(budget)
          page.get_by_role('button',name='Применить').click()
          expect(target).to_have_count(count)
        target.locator('[data-a=detail]').first.click()
        expect(page.locator('dialog')).to_contain_text('800 ₽')
        expect(page.locator('dialog')).to_contain_text('Личный старый чек')
        expect(page.locator('dialog')).to_contain_text('Ваша запись и чеки сохранены')
        assert saved()==before
        assert before['min']=='600'
        assert not errors,errors
        print(engine,label,'one matching id; budgets 600/799 exclude, 800 includes (one step); saved legacy record byte-equivalent, corrected view and receipt preserved')
        c.close()
      browser.close()
