"""Run from the root with Python, Playwright, icalendar and Chromium."""
import os, threading, tempfile, json, shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright
from icalendar import Calendar
root=Path.cwd()
tmp=tempfile.TemporaryDirectory()
out=Path(tmp.name)
site=out/'prizolov-pro'
site.mkdir()
for src in root.iterdir():
    if src.is_file():shutil.copy(src,site)
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(out),**kwargs)
    def log_message(self,*args):pass
server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}/prizolov-pro/'
day=datetime.now(timezone(timedelta(hours=3))).date()
errors=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('CHROME'),args=['--disable-gpu','--disable-dev-shm-usage'])
    ctx=browser.new_context(viewport=dict(width=393,height=852),is_mobile=True,has_touch=True,timezone_id='Asia/Vladivostok')
    p=ctx.new_page()
    p.set_default_timeout(3700)
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
    dialogs=[]
    def answer(d):
        dialogs.append(d.message)
        if 'дубль' in d.message:d.dismiss()
        else:d.accept()
    p.on('dialog',answer)
    def act(a):p.locator('[data-a="'+a+'"]:visible').last.click()
    def nav(i):p.locator('nav button').nth(i).click()
    def fill(name,s):p.locator('dialog [name="'+name+'"]').last.fill(s)
    def submit():p.locator('dialog button[type=submit]').click()
    def fits():
        assert p.evaluate('document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll("dialog[open]")].every(d=>d.scrollWidth<=d.clientWidth)'),p.viewport_size
    try:
        p.goto(url);p.wait_for_selector('.card');p.evaluate('navigator.serviceWorker.ready.then(()=>true)')
        assert p.locator('.card').count()==3
        if os.getenv('SNAPSHOT'):p.screenshot(path=os.environ['SNAPSHOT'])
        for w in [320,430,1120,393]:
            p.set_viewport_size(dict(width=w,height=810))
            for i in [0,1,2,3,4]:nav(i);fits()
            act('add');fits()
            p.locator('dialog summary').first.click();fits();act('close')
        print('Layouts OK')
        nav(1);p.locator('[data-a=join]').first.click();act('close')
        ctx.set_offline(True);p.reload();p.wait_for_selector('.hero')
        act('add');fill('source','https://example.org/campaign');fill('title','Тест <img onerror=alert()>')
        fill('regEnd',str(day+timedelta(days=3)))
        p.locator('dialog summary').first.click()
        fill('draw',str(day));fill('result',str(day));act('stage');fill('draw',str(day+timedelta(days=5)));submit()
        p.locator('dialog [data-a=receipt]').wait_for()
        for v in ['550','550','600']:
            act('receipt');fill('store','Магазин');fill('amount',v);fill('extra','15');submit()
            if p.locator('dialog [name=amount]').count():act('close');nav(2);p.locator('[data-a=detail]').first.click()
        assert any('дубль' in s for s in dialogs)
        assert p.locator('dialog [data-a=editReceipt]').count()==2
        act('prize');fill('description','Сертификат');fill('estimate','500');fill('actual','450')
        p.locator('[name=state]').select_option('Получен');submit()
        p.locator('dialog [name=status]').select_option('Ожидаю итоги')
        p.wait_for_timeout(100);act('close');p.reload()
        nav(2);p.locator('[data-a=detail]').first.click()
        assert p.locator('dialog [name=status]').input_value()=='Ожидаю итоги'
        assert p.locator('[data-a=editReceipt]').count()==2 and p.locator('[data-a=editPrize]').count()==1
        act('close');print('Offline create, duplicate, save, reload OK')
        nav(3);p.locator('[name=ics]').first.check()
        with p.expect_download() as dl:act('export')
        event=Calendar.from_ical(dl.value.path().read_bytes()).walk('VEVENT')[0]
        assert event.decoded('dtstart')==day and event.decoded('dtend')==day+timedelta(days=1)
        p.locator('button[data-a=event]').filter(has_text='Проверить итоги').first.click();act('snooze')
        p.locator('[data-a=mode]').first.click()
        assert not p.locator('.event').filter(has_text='Проверить итоги').count()
        print('ICS import and snooze OK')
        nav(4)
        assert '450' in p.inner_text('main')
        with p.expect_download() as dl:act('backup')
        copy=dl.value.path().read_bytes()
        def restore(content):p.locator('#file').set_input_files(dict(name='copy.json',mimeType='application/json',buffer=content))
        restore(b'{broken');p.wait_for_selector('#toast:text("повреждён")')
        act('erase');p.wait_for_selector('#toast:text("Личные данные удалены")');restore(copy);act('replace');p.wait_for_selector('#toast:text("Импорт завершён")');p.wait_for_selector('main:has-text("450")')
        restore(copy);act('merge');p.wait_for_selector('dialog',state='hidden')
        print('Backup, damaged JSON, delete, replace, merge OK')
        path=site/'catalog.json';raw=json.loads(path.read_text())
        path.write_text('{"version":1,"items":[]}')
        ctx.set_offline(False);p.wait_for_selector('main:has-text("Не удалось загрузить каталог")')
        nav(1);assert p.locator('.card').count()==4
        raw['items'][0]['limit']='Обновлено';path.write_text(json.dumps(raw))
        nav(4);act('sync');p.wait_for_selector('#toast:text("Каталог загружен")')
        nav(2);assert p.locator('.card').count()==2
        p.locator('[data-a=detail]').last.click()
        p.wait_for_selector('dialog .warn');act('close')
        worker=site/'sw.js';worker.write_text(worker.read_text().replace('0.1.0','0.1.1'))
        p.evaluate('navigator.serviceWorker.getRegistration().then(r=>r.update()).then(()=>true)')
        p.wait_for_function('navigator.serviceWorker.getRegistration().then(r=>!!r.waiting)')
        p.goto('about:blank');p.wait_for_timeout(250);p.goto(url)
        assert p.evaluate('caches.keys().then(keys=>keys.some(k=>k.endsWith("0.1.1")))')
        nav(4);p.wait_for_selector('main:has-text("450")')
        assert not errors,errors
        print('Reconnect, invalid feed, new catalog, service worker upgrade, console OK')
    except Exception:
        print('TOAST',p.inner_text('#toast'),'ERRORS',errors,'DIALOGS',dialogs,'PAGE',p.inner_text('body')[-550:]);raise
    finally:browser.close()
server.shutdown()
