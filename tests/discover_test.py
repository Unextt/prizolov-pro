import datetime as dt
import pathlib
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
from discover import candidates, dates, card, registration_dates, official_path, purchase_dates, rules_pdf_link
class Discovery(unittest.TestCase):
    def test_outage_retains_active_and_tracks_ended(self):
        from discover import discover
        day=dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
        active={"id":"auto-live","store":"Пятёрочка","site":"https://actions.5ka.ru/live","end":str(day+dt.timedelta(days=2)),"results":"https://actions.5ka.ru/live"}
        ended={"id":"auto-ended","store":"Пятёрочка","site":"https://actions.5ka.ru/ended","end":str(day-dt.timedelta(days=2)),"results":"https://actions.5ka.ru/ended"}
        closed=dict(active,id="auto-closed",site="https://actions.5ka.ru/closed",regEnd=str(day-dt.timedelta(days=1)))
        with patch("discover.fetch_html",side_effect=OSError("offline")):
            result=discover({"items":[]},{"discovery":{"items":[active,ended,closed]}})
        self.assertEqual([x["id"] for x in result["items"]],["auto-live"])
        self.assertEqual({x["id"] for x in result["tracked"]},{"auto-live","auto-ended","auto-closed"})
        self.assertTrue(all(x["status"]=="unavailable" for x in result["sources"].values()))
    def test_rotating_batches(self):
        from discover import discover
        day=dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
        start=day.strftime("%d.%m.%Y")
        end=(day+dt.timedelta(days=20)).strftime("%d.%m.%Y")
        root="https://actions.5ka.ru/"
        listing="".join('<a href="/promo%d">%s — %s</a>'%(i,start,end) for i in range(25))
        def fetch(url):
            return listing if url==root else "<p>Розыгрыш призов</p>"
        with patch("discover.DIRECTORIES",[("5ka","Пятёрочка",root,r"/promo[0-9]+")]),patch("discover.SITEMAPS",[]),patch("discover.fetch_html",side_effect=fetch):
            first=discover({"items":[]},{})
            second=discover({"items":[]},{"discovery":first})
        self.assertEqual(len(first["items"]),16)
        self.assertEqual(len(second["items"]),25)
        self.assertEqual(second["sources"]["5ka"]["candidates"],25)
    def test_sitemap(self):
        from discover import sitemap_candidates
        raw=b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://dixy.ru/promo/new</loc></url><url><loc>https://amelie.dixy.ru/</loc></url><url><loc>https://evil.example/promo/new</loc></url><url><loc>https://dixy.ru/catalog/item</loc></url></urlset>'
        with patch("discover.permission",return_value=(True,0)),patch("discover.download",return_value=(raw,"application/xml","utf-8")):
            self.assertEqual(list(sitemap_candidates("https://dixy.ru/sitemap.xml",r"/promo/[^/]+")), [("https://dixy.ru/promo/new",""),("https://amelie.dixy.ru/","")])
    def test_links(self):
        raw='<a href="/new">New</a><a href="/new?x=1">Duplicate</a><a href="https://evil.example/x">External</a>'
        self.assertEqual(list(candidates(raw,"https://actions.5ka.ru/",r"/[a-z]+","5ka")),[("https://actions.5ka.ru/new","New")])
    def test_nado_and_specials(self):
        raw='<a href="/missiya100-5ka">Регистрируйте чек и выиграйте призы</a><a href="/faq">Вопросы</a>'
        self.assertEqual(list(candidates(raw,"https://promo-nado.ru/actions",r"/[a-z0-9_-]+/?","nado")),[("https://promo-nado.ru/missiya100-5ka","Регистрируйте чек и выиграйте призы")])
        self.assertEqual(len(list(candidates('<a href="/specials/1308">Акция</a>',"https://fix-price.com/specials",r"/specials/\d+/?","fix-specials"))),1)
        row=card("nado","Промонадо","https://promo-nado.ru/missiya100-5ka","","<title>Миссия выполнима</title><p>02.11.2026 - 28.12.2026. Регистрируйте чеки и участвуйте в розыгрыше.</p>",dt.date(2026,12,16))
        self.assertEqual(row["title"],"Миссия выполнима")
        self.assertEqual(row["kind"],"Чек")
    def test_dates(self):
        self.assertEqual(dates("1 декабря 2026 — 10 января 2027"),(dt.date(2026,12,1),dt.date(2027,1,10)))
        self.assertIsNone(dates("1 декабря — 10 января"))
        self.assertEqual(dates("19 октября по 27 декабря 2026 года"),(dt.date(2026,10,19),dt.date(2026,12,27)))
        self.assertEqual(dates("1—31 декабря 2026"),(dt.date(2026,12,1),dt.date(2026,12,31)))
        self.assertEqual(dates("09.12.2026 г. по 12.01.2027 г."),(dt.date(2026,12,9),dt.date(2027,1,12)))
        self.assertIsNone(dates("1 декабря по 10 января 2027"))
        self.assertEqual(registration_dates("Период регистрации чеков - с 09.12.2026 г. по 12.01.2027 г."),(dt.date(2026,12,9),dt.date(2027,1,12)))
        self.assertIsNone(dates("31 февраля 2026 — 1 марта 2026"))
    def test_combined_registration_period(self):
        expected=(dt.date(2026,9,1),dt.date(2026,11,30))
        phrase="Период совершения покупок и регистрации чеков: с 00 часов 01 минуты 1 сентября 2026 г. по 23 часа 59 минут 30 ноября 2026 г."
        self.assertEqual(registration_dates(phrase),expected)
        self.assertEqual(registration_dates("Период для регистрации чеков: с 1 сентября 2026 г. по 30 ноября 2026 г."),expected)
        self.assertIsNone(card("test","Разные сети","https://example.com/promo","", "<p>Розыгрыш. Общий срок проведения акции: 24 августа 2026 г. по 30 декабря 2026 г. "+phrase+"</p>",dt.date(2026,12,16)))
    def test_result_deadline(self):
        from discover import result_deadline
        self.assertEqual(result_deadline("Публикация списка победителей: не позднее 15 января 2027 г."),dt.date(2027,1,15))
        self.assertEqual(result_deadline("Размещение результатов акции до 15.01.2027"),dt.date(2027,1,15))
        self.assertIsNone(result_deadline("Вручение призов до 15.01.2027"))
        self.assertIsNone(result_deadline("Публикация списка победителей до 15.01.2027. Публикация списка победителей до 20.01.2027."))
        row=card("5ka","Пятёрочка","https://actions.5ka.ru/new","1 декабря 2026 — 10 января 2027","<p>Розыгрыш призов</p>",dt.date(2026,12,16),"Публикация списка победителей до 15.01.2027")
        self.assertEqual(row["stages"][0]["result"],"2027-01-15")
    def test_pdf_link_and_dates(self):
        html = '<a href="https://evil.example/rules.pdf">Правила</a><a href="/rules.pdf">Правила акции</a>'
        self.assertEqual(rules_pdf_link(html,"https://actions.5ka.ru/new"),"https://actions.5ka.ru/rules.pdf")
        self.assertIsNone(rules_pdf_link('<a href="/winners.pdf">Победители</a>',"https://actions.5ka.ru/new"))
        row=card("5ka","Пятёрочка","https://actions.5ka.ru/new","1 декабря 2026 — 10 января 2027","<p>Розыгрыш призов</p>",dt.date(2026,12,16),"Период регистрации чеков: с 00:00 01.12.2026 по 23:59 10.01.2027.","https://actions.5ka.ru/rules.pdf")
        self.assertEqual(row["regEnd"],"2027-01-10")
        self.assertEqual(row["rules"],"https://actions.5ka.ru/rules.pdf")
        self.assertEqual(row["kind"],"Чек")
        self.assertTrue(card("5ka","Пятёрочка","https://actions.5ka.ru/pdf","", "<p>Правила</p>",dt.date(2026,12,16),"Розыгрыш. Период регистрации чеков: 01.12.2026 — 10.01.2027."))
    def test_official_duplicate(self):
        self.assertEqual(official_path('https://magnit.ru/promo-product/item/?shopCode=123'),official_path('https://magnit.ru/promo-product/item'))
    def test_card(self):
        row=card("5ka","Пятёрочка","https://actions.5ka.ru/new","1 декабря 2026 — 10 января 2027","<p>Розыгрыш призов</p>",dt.date(2026,12,16))
        self.assertTrue(row)
        self.assertNotIn("regEnd",row)
        self.assertIsNone(card("5ka","Пятёрочка","https://actions.5ka.ru/new","1 декабря 2026 — 10 января 2027","<p>Розыгрыш. Период регистрации чеков: 01.12.2026 — 10.12.2026.</p>",dt.date(2026,12,16)))
        self.assertIsNone(card("5ka","Пятёрочка","https://actions.5ka.ru/new","1 декабря 2026 — 10 января 2027","<p>Розыгрыш</p>",dt.date(2027,2,1)))
        self.assertEqual(purchase_dates("Период совершения покупки с 01 октября по 30 ноября 2026 г."),(dt.date(2026,10,1),dt.date(2026,11,30)))
        self.assertIsNone(card("5ka","Пятёрочка","https://actions.5ka.ru/old","1 октября — 13 декабря","<p>Розыгрыш. Общий срок проведения акции с 01 октября по 30 декабря 2026 г. Период совершения покупки с 01 октября по 30 ноября 2026 г.</p>",dt.date(2026,12,16)))
    def test_registration_only_and_dedup(self):
        from discover import duplicate
        html="<title>Акция</title>Розыгрыш. Период покупки: 01.12.2026 — 10.12.2026. Чеки принимаются с 01.12.2026 по 17.12.2026."
        a=card("test","Сеть","https://example.com/one","",html,dt.date(2026,12,16))
        self.assertEqual((a["buyEnd"],a["regEnd"]),("2026-12-10","2026-12-17"))
        self.assertTrue(duplicate(a,dict(a,site=a["site"]+"/?utm_source=x")))
        self.assertFalse(duplicate(a,dict(a,site="https://example.com/two",end="2026-12-20")))
        self.assertIsNone(card("test","Сеть",a["site"],"",html,dt.date(2026,12,18)))
        self.assertIsNone(registration_dates("Регистрация чеков. Публикация результатов 01.12.2026 — 10.12.2026."))
    def test_structured(self):
        from discover import structured
        self.assertEqual(list(structured(b'<feed><entry><link href="/a"/><title>A</title></entry></feed>',"atom",{})),[("/a","A")])
        self.assertEqual(list(structured(b'{"itemListElement":[{"item":{"url":"/a","name":"A"}}]}',"json",{})),[("/a","A")])
        self.assertEqual(list(structured(b'{"rows":[{"href":"/b"}]}',"api",{"itemsPath":["rows"],"urlField":"href"})),[("/b","")])
    def test_receipt_candidate_priority_without_losing_rotation(self):
        from discover import discover
        day=dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
        start=day.strftime("%d.%m.%Y")
        end=(day+dt.timedelta(days=20)).strftime("%d.%m.%Y")
        root="https://actions.5ka.ru/"
        listing='<a href="/low">Акция %s — %s</a><a href="/high">Регистрация чеков %s — %s</a>'%(start,end,start,end)
        def fetch(url):
            return listing if url==root else "<p>Розыгрыш призов</p>"
        with patch("discover.DIRECTORIES",[("5ka","Пятёрочка",root,r"/(?:low|high)")]),patch("discover.SITEMAPS",[]),patch("discover.fetch_html",side_effect=fetch),patch.dict("discover.CONFIG",{"5ka":{"type":"html","limit":1}}):
            first=discover({"items":[]},{})
            second=discover({"items":[]},{"discovery":first})
        self.assertEqual(first["items"][0]["site"],root+"high")
        self.assertEqual({x["site"] for x in second["items"]},{root+"high",root+"low"})
if __name__=="__main__":
    unittest.main()
