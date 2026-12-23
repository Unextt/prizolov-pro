"""No production writes. Feed from independently captured official-text fixture;
click the real PWA UI before and at the exact Moscow cutoff, retaining a saved receipt.
"""
from pathlib import Path
import datetime as dt
import json, os, sys, threading
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
from playwright.sync_api import sync_playwright
root = Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0,str(root/'scripts'))
from discover import discover
base='https://promo-seven.ru/'
fixture=Path('tests/fixtures/seven')
html=(fixture/'landing.html').read_text(); rules=(fixture/'rules.html').read_text()
class ReviewTime(dt.datetime):
    @classmethod
    def now(cls,tz=None):
        value=cls(2026,12,23,12,0,tzinfo=dt.timezone.utc)
        return value.astimezone(tz) if tz else value.replace(tzinfo=None)
with patch('discover.dt.datetime',ReviewTime),patch('discover.fetch_html',side_effect=lambda u: html if u==base else rules):
    found=discover(json.loads(Path('catalog.json').read_text()),{},['seven-market'])
assert len(found['items'])==1
if os.getenv('OLD_FEED')=='1':
    found['items']=[json.loads((fixture/'old-row.json').read_text())]
card=found['items'][0]; cid=card['id']; monitor=dict(version=1,updated='2026-12-23T12:00:00Z',discovery=found,entries={})
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server, sync_playwright() as pw:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    name=os.getenv('BROWSER','chromium')
    args={'executable_path':os.getenv('CHROME'),'args':['--disable-dev-shm-usage']} if name=='chromium' else {}
    b=getattr(pw,name).launch(**args)
    c=b.new_context(viewport={'width':393,'height':852},is_mobile=True,has_touch=True,timezone_id='Europe/Moscow')
    c.route('https://raw.githubusercontent.com/**/monitor.json',lambda rt:rt.fulfill(json=monitor,headers={'Access-Control-Allow-Origin':'*'}))
    page=c.new_page(); errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
    page.clock.set_fixed_time(dt.datetime(2026,12,30,15,59,tzinfo=dt.timezone.utc))
    page.goto(f'http://127.0.0.1:{server.server_port}/');page.locator('nav button').nth(1).click()
    page.locator('#query').fill('SEVEN')
    row=page.locator('.card').filter(has_text=card['title']);row.wait_for()
    assert '19:00 МСК' in row.inner_text()
    row.locator('[data-a=detail]').first.click()
    assert '500 ₽' in page.locator('dialog').inner_text()
    assert page.locator('dialog a[href="https://promo-seven.ru/results"]').count()==1
    page.locator('dialog [data-a=join]').first.click()
    page.locator('dialog [data-a=quickReceipt]').first.click()
    page.locator('dialog').get_by_text('Чеки · 1',exact=True).wait_for()
    page.locator('dialog [data-a=close]').first.click()
    page.clock.set_fixed_time(dt.datetime(2026,12,30,16,0,tzinfo=dt.timezone.utc))
    page.locator('nav button').nth(1).click();page.locator('#query').fill('SEVEN')
    assert row.count()==0
    page.locator('nav button').nth(0).click();page.locator('[data-a=shopping]').first.click()
    page.locator('dialog input[name=shopQuery]').fill('SEVEN')
    assert page.locator('dialog .shelf-card').count()==0
    page.locator('dialog [data-a=close]').first.click();page.locator('nav button').nth(2).click()
    saved=page.locator('.card').filter(has_text=card['title']);saved.wait_for()
    assert 'Регистрация закрыта' in saved.inner_text()
    saved.locator('[data-a=detail]').first.click()
    page.locator('dialog').get_by_text('Чеки · 1',exact=True).wait_for()
    assert not errs, errs
    print(f'{name} mobile 393x852: correct 19:00 cutoff, result link, receipt preserved, no open shopping/raffle after cutoff.')
    b.close()
