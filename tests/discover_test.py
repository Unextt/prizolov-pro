import datetime as dt
import pathlib
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
from discover import candidates, dates, card, registration_dates, official_path, purchase_dates, rules_pdf_link
class Discovery(unittest.TestCase):
    def test_seven_receipt_cutoff_and_sellers_from_official_sources(self):
        from discover import TextOnly, discover
        root = "https://promo-seven.ru/"
        fixtures = pathlib.Path(__file__).with_name("fixtures") / "seven"
        landing = (fixtures / "landing.html").read_text()
        rules_page = (fixtures / "rules.html").read_text()
        parser = TextOnly(); parser.feed(rules_page)
        rules = " ".join(parser.parts)
        day = dt.date(2026, 12, 23)
        def parse(html=landing, text=rules, link=root+"rules", when=day):
            return card("seven-market", "SEVEN", root, "", html, when, text, link)
        row = parse()
        self.assertEqual(row["id"], "auto-323d32807a00285b458b")
        self.assertEqual((row["buyStart"], row["buyEnd"], row["regStart"], row["regEnd"]),
                         ("2026-11-01", "2026-12-30", "2026-11-12", "2026-12-30"))
        self.assertEqual(row["min"], "500")
        self.assertIn("одном чеке",row["summary"])
        self.assertIn("30.12.2026 19:00 МСК",row["limit"])
        self.assertEqual(row["results"], root+"results")
        self.assertEqual([x["draw"] for x in row["stages"]], ["2026-11-29", "2026-12-13", "2026-12-27", "2026-12-30"])
        self.assertTrue(all(not x["result"] for x in row["stages"]))
        # Do not infer the final draw time as the upload cutoff or trust arbitrary
        # link hosts, conflicting amounts/dates, or missing legal evidence.
        for bad in [landing.replace("Регистрация чеков", "Финальный розыгрыш"),
                    landing.replace("19:00 мск", "19:00"),
                    landing.replace("30 декабря", "31 декабря"),
                    landing.replace("500₽", "600₽"),
                    landing.replace('href="/results"', 'href="https://evil.example/results"'),
                    landing.replace("www.wildberries.ru", "evil.example")]:
            self.assertIsNone(parse(html=bad))
        self.assertIsNone(parse(text=""))
        self.assertIsNone(parse(link="https://evil.example/rules"))
        self.assertIsNone(parse(when=dt.date(2026,12,31)))
        # Monitor entry point, prior card ID and outage cache preserved.
        class ReviewTime(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                value = cls(2026,12,23,12,0,tzinfo=dt.timezone.utc)
                return value.astimezone(tz) if tz else value.replace(tzinfo=None)
        previous = {"discovery":{"items":[dict(row, summary="Old snapshot", stages=[])]}}
        with patch("discover.dt.datetime", ReviewTime), patch("discover.fetch_html", side_effect=lambda url: landing if url==root else rules_page):
            current=discover({"items":[]}, previous, ["seven-market"])
        self.assertEqual(current["items"], [row])
        self.assertEqual(current["sources"]["seven-market"]["reconfirmed"],1)
        with patch("discover.dt.datetime", ReviewTime), patch("discover.fetch_html", side_effect=TimeoutError):
            cached=discover({"items":[]}, {"discovery":current}, ["seven-market"])
        self.assertEqual(cached["items"], [row])

    def test_correct_exact_old_seven_on_outage_without_rechecking(self):
        import json
        from discover import correct_seven_cache, discover
        old = json.loads((pathlib.Path(__file__).with_name("fixtures") / "seven" / "old-row.json").read_text())
        before = dict(old)
        corrected = correct_seven_cache(old)
        self.assertEqual(old, before)
        self.assertEqual((corrected["id"],corrected["checked"]),(old["id"],old["checked"]))
        self.assertEqual((corrected["regStart"],corrected["regEnd"],corrected["min"]),("2026-11-12","2026-12-30","500"))
        self.assertIn("19:00 МСК",corrected["limit"])
        self.assertEqual(corrected["results"],"https://promo-seven.ru/results")
        self.assertIs(correct_seven_cache(corrected),corrected)
        for custom in [dict(old,min="700"),dict(old,summary="Мои условия"),dict(old,status="Участвую"),dict(old,checked="2026-12-24"),dict(old,checked="2026-11-99"),dict(old,end="2026-12-29"),dict(old,rules="https://example.org/rules")]:
            self.assertIs(correct_seven_cache(custom),custom)
        class ReviewTime(dt.datetime):
            @classmethod
            def now(cls,tz=None):
                value=cls(2026,12,23,12,0,tzinfo=dt.timezone.utc)
                return value.astimezone(tz) if tz else value.replace(tzinfo=None)
        with patch("discover.dt.datetime",ReviewTime),patch("discover.fetch_html",side_effect=TimeoutError):
            out=discover({"items":[]},{"discovery":{"items":[old]}},["seven-market"])
        self.assertEqual(out["items"],[corrected])
        self.assertEqual(out["cached"],1)
        self.assertEqual(out["sources"]["seven-market"]["status"],"unavailable")

    def test_outage_retains_active_and_tracks_ended(self):
        from discover import discover
        day=dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
        active={"id":"auto-live","kind":"Чек","title":"Розыгрыш","store":"Пятёрочка","site":"https://actions.5ka.ru/live","end":str(day+dt.timedelta(days=2)),"results":"https://actions.5ka.ru/live"}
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
            return listing if url==root else "<p>Купите товар. Розыгрыш призов.</p>"
        with patch("discover.DIRECTORIES",[("5ka","Пятёрочка",root,r"/promo[0-9]+")]),patch("discover.SITEMAPS",[]),patch("discover.fetch_html",side_effect=fetch):
            first=discover({"items":[]},{})
            second=discover({"items":[]},{"discovery":first})
        self.assertEqual(len(first["items"]),16)
        self.assertEqual(len(second["items"]),25)
        self.assertEqual(second["sources"]["5ka"]["candidates"],25)
    def test_x5_public_directory_does_not_depend_on_store_catalog(self):
        from discover import discover
        day=dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
        start=day.strftime("%d.%m.%Y")
        end=(day+dt.timedelta(days=9)).strftime("%d.%m.%Y")
        root="https://x5club.ru/"
        promo=root+"test-promo"
        def fetch(url):
            if url=="https://www.perekrestok.ru/promotions":
                raise ValueError("robots denied")
            if url==root:
                return (
                    f'<a href="/test-promo?erid=dummy">Выиграйте призы {start} — {end}</a>'
                    '<a href="/account">Войти</a>'
                    '<a href="https://evil.example/offer">Выиграйте призы</a>'
                    '<a href="/privacy">Подробнее</a>'
                )
            if url==promo:
                return (
                    '<h1>Праздничные призы</h1><p>Покупайте товары-участники в магазинах Перекрёсток.</p>'
                    '<footer>С картой клуба в Пятёрочке и Перекрёстке</footer>'
                )
            raise AssertionError(url)
        with patch("discover.fetch_html",side_effect=fetch):
            result=discover({"items":[]},{},["perekrestok","x5club-home"])
        self.assertEqual(result["sources"]["perekrestok"]["reason"],"robots")
        self.assertEqual(result["sources"]["x5club-home"]["count"],1)
        self.assertEqual(result["items"][0]["store"],"Перекрёсток")
        self.assertEqual(result["items"][0]["site"],promo)
        self.assertNotIn("erid",result["items"][0]["source"])

    def test_x5_public_pdf_can_confirm_campaign_when_landing_is_unavailable(self):
        from discover import discover, CONFIG
        day=dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
        start=day.strftime("%d.%m.%Y")
        end=(day+dt.timedelta(days=9)).strftime("%d.%m.%Y")
        ru=(f'Правила акции «Создай игристое настроение». Розыгрыш призов. '
            f'Период совершения покупок: с {start} по {end}. '
            'Купите товары с картой Х5 Клуба в Перекрёстке.')
        spec=CONFIG["perek-danissimo"]
        with patch("discover.fetch_html",side_effect=TimeoutError),patch("discover.read_pdf",return_value=ru) as pdf:
            result=discover({"items":[]},{},["perek-danissimo"])
            pdf.assert_called_once_with(spec["rules"])
        health=result["sources"]["perek-danissimo"]
        self.assertEqual((health["status"],health["rulesFallback"],health["pageReason"]),("ok",1,"timeout"))
        row=result["items"][0]
        self.assertEqual(row["site"],spec["url"])
        self.assertEqual(row["source"],spec["rules"])
        self.assertEqual(row["end"],(day+dt.timedelta(days=9)).isoformat())
        with patch("discover.fetch_html",side_effect=TimeoutError),patch("discover.read_pdf",side_effect=ValueError("robots denied")):
            failed=discover({"items":[]},{},["perek-danissimo"])
        self.assertEqual(failed["items"],[])
        self.assertEqual(failed["sources"]["perek-danissimo"]["status"],"unavailable")

    def test_bristol_requires_rules_and_rejects_discounts_and_other_stores(self):
        from discover import bristol_card, bristol_rules_link
        day = dt.date(2026, 12, 18)
        link = "https://proactions.ru/actions/food/brand/bristol.html"
        pdf = "https://prod-cdn.mobile.bristol.ru/images/4ae3pcopkz7zrog4hf4rvgc2jt8y"
        text = (
            "Правила рекламной акции «Отмечайте нежность» в торговой сети «Бристоль». "
            "Сроки подачи заявок и приобретения продукции: с 00:00:00 часов "
            "01 декабря 2026 г. по 23:59:59 часов 31 января 2027 г. "
            "Примените карту лояльности. Приобретите товар с применением карты лояльности. "
            "Розыгрыш призов пройдёт 03 февраля 2027 года."
        )
        self.assertEqual(bristol_rules_link(
            '<a href="https://elsewhere.test/discount.pdf">Правила</a>'
            f'<a href="{pdf}">Полные правила акции</a>', link), pdf)
        row = bristol_card(link, text, day, pdf)
        self.assertEqual((row["kind"], row["end"]), ("Карта лояльности", "2027-01-31"))
        self.assertNotIn("registration", row)
        self.assertIsNone(bristol_card(link, text.replace("Розыгрыш призов", "Скидка"), day, pdf))
        self.assertIsNone(bristol_card(link, text.replace("Бристоль", "Пятёрочка"), day, pdf))
        self.assertIsNone(bristol_card(link, text, dt.date(2027, 2, 1), pdf))

    def test_bristol_backup_checks_real_rules_when_directory_is_down(self):
        from discover import CONFIG, discover
        spec = CONFIG["bristol-milka-rules"]
        day = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
        start, end = [d.strftime("%d.%m.%Y") for d in (day, day + dt.timedelta(days=7))]
        rules = (
            'Правила рекламной акции «Праздничные призы» в торговой сети «Бристоль». '
            f'Сроки подачи заявок и приобретения продукции: с {start} по {end}. '
            'Купите товар с применением карты лояльности. Розыгрыш призов.'
        )
        with patch("discover.fetch_html", side_effect=TimeoutError), patch("discover.read_pdf", return_value=rules) as pdf:
            result = discover({"items": []}, {}, ["bristol-proactions", "bristol-milka-rules"])
            pdf.assert_called_once_with(spec["rules"])
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["store"], "Бристоль")
        self.assertEqual(result["sources"]["bristol-proactions"]["status"], "unavailable")
        self.assertEqual(result["sources"]["bristol-milka-rules"]["rulesFallback"], 1)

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
    def test_real_purchase_evidence(self):
        from discover import eligible_offer, title_for_card, purchase_minimum, receipt_action
        base = "Розыгрыш призов. Купите товар с картой лояльности. "
        for extra in ("Регистрация чеков не предусмотрена.", "Загрузить чек победитель может при передаче документов."):
            row=card("test","Пятёрочка","https://example.org/l","1–31 декабря 2026",base+extra,dt.date(2026,12,18))
            self.assertEqual(row["kind"],"Карта лояльности")
            self.assertNotIn("registration",row)
        self.assertTrue(receipt_action("После покупки загрузите чек на сайте."))
        self.assertFalse(receipt_action("Нужно ли регистрировать чеки? Нет, регистрировать чек не требуется."))
        self.assertIsNone(purchase_minimum("Главный приз на сумму от 100 000 рублей."))
        self.assertEqual(purchase_minimum("Покупка от 1 000 рублей. Чек от 1000,00 рублей."), "1000")
        self.assertIsNone(purchase_minimum("Покупка от 1 000 рублей. Покупка от 1 200 рублей."))
        self.assertEqual(title_for_card("Главная страница — Orient — Промо 500 000 ₽", "orient"), "Orient — Промо 500 000 ₽")
        self.assertEqual(title_for_card("Энергетик MY ELEMENT (Май Элемент) | Официальный сайт", "element"), "MY ELEMENT · Розыгрыш")
        self.assertFalse(eligible_offer({"site":"https://example.org/l","kind":"Найдена автоматически"}))
        self.assertTrue(eligible_offer({"site":"https://example.org/l","kind":"Чек"}))

    def test_regional_minimum_no_amount_fallback(self):
        from discover import purchase_minimum, purchase_minimum_amounts
        region = ("Чек на сумму не менее 600 рублей (в Костромской области) и 800 рублей "
                  "(Москва и Московская обл. и Тверь) после скидок.")
        self.assertEqual(purchase_minimum_amounts(region), {"600", "800"})
        self.assertIsNone(purchase_minimum(region))
        three = ("Чек от 600 рублей (Костромская область), 800 рублей (Москва) "
                 "и 1 200,50 рублей (другой регион)")
        self.assertEqual(purchase_minimum_amounts(three), {"600", "800", "1200.50"})
        self.assertEqual(purchase_minimum("Чек от 800 рублей (только продукты). Главный приз — 50 000 рублей."), "800")
        body = "Розыгрыш. Период покупки 01.12.2026 по 27.12.2026. Чек от 600 рублей."
        for rules in [region, "Чек от 600 рублей. Чек от 800 рублей."]:
            r=card("test","Сеть","https://example.org/a","",body,dt.date(2026,12,23),rules)
            self.assertNotIn("min",r)
        self.assertEqual(card("test","Сеть","https://example.org/a","",body,dt.date(2026,12,23),"Чек от 800 рублей.")["min"],"800")

    def test_gurman_local_loyalty_minimum_and_cache(self):
        from discover import discover
        from gurman import GURMAN_PAGE, GURMAN_RULES, GURMAN_ID, terms_from_rules
        # Reduced rules-shape fixture: only participation evidence needed by the parser.
        rules = ("Розыгрыш. Период покупки 01.12.2026 по 27.12.2026. "
                 "Предъявить бонусную карту или назвать номер телефона, зарегистрированный в программе. "
                 "Чек на сумму не менее 600 рублей (в Костромской, Ивановской, Ярославской и Владимирской обл.) "
                 "и 800 рублей (Москва и Московская обл. и Тверь) после применения всех скидок: 1 шаг из 5. "
                 "Шаги фиксируются автоматически в Программе Лояльности. "
                 "Минимальное количество шагов для получения гарантированного приза — 5 шагов. "
                 "В Акции учитываются покупки любых товаров в фирменных торговых точках, за исключением покупок с доставкой. "
                 "В розыгрыше главного приза участвуют все участники, завершившие 5 шагов.")
        body = "<title>Выиграй iPhone 18 Pro</title><p>Розыгрыш. Чек от 600 рублей. Период покупки 01.12.2026 по 27.12.2026.</p>"
        day = dt.date(2026,12,23)
        self.assertEqual(terms_from_rules(rules), (5,800))
        row = card("gurman","Мясной Гурман",GURMAN_PAGE,"",body,day,rules,GURMAN_RULES)
        self.assertEqual(row["id"], GURMAN_ID)
        self.assertEqual((row["min"],row["kind"],row["region"]), ("800","Карта лояльности","Москва и Московская область"))
        self.assertIn("5 отдельных чеков",row["summary"])
        self.assertIn("4 000 ₽",row["summary"])
        self.assertIn("доставка не участвует",row["summary"])
        self.assertNotIn("registration",row)
        self.assertIsNone(card("gurman","Мясной Гурман",GURMAN_PAGE,"",body,day,"",GURMAN_RULES))
        self.assertIsNone(card("gurman","Мясной Гурман",GURMAN_PAGE,"",body,day,rules,"https://example.org/rules"))
        self.assertIsNone(terms_from_rules(rules.replace("за исключением покупок с доставкой","включая доставку")))
        self.assertIsNone(terms_from_rules(rules.replace("завершившие 5 шагов","завершившие 6 шагов")))
        self.assertIsNone(card("gurman","Мясной Гурман",GURMAN_PAGE,"",body,dt.date(2026,12,28),rules,GURMAN_RULES))

        legacy=dict(row,min="600",kind="Покупка или заказ",region="",summary="Старые сведения",checked="2026-12-22")
        old={"discovery":{"items":[legacy]}}
        class ReviewTime(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                instant=cls(2026,12,23,1,tzinfo=dt.timezone.utc)
                return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)
        with patch("discover.dt.datetime",ReviewTime),patch("discover.fetch_html",side_effect=TimeoutError()):
            cached=discover({"items":[]},old,["gurman"])
        self.assertEqual(cached["cached"],1)
        self.assertEqual((cached["items"][0]["id"],cached["items"][0]["min"],cached["items"][0]["checked"]),
                         (GURMAN_ID,"800","2026-12-22"))
        self.assertEqual(legacy["min"],"600") # No mutation of caller's saved snapshot.
        def fetch(url):
            if url == GURMAN_PAGE:
                return body
            if url == GURMAN_RULES:
                return rules
            return '<a href="/iphonezakolbasu/">Выиграй iPhone</a>'
        with patch("discover.dt.datetime",ReviewTime),patch("discover.fetch_html",side_effect=fetch):
            fresh=discover({"items":[]},old,["gurman"])
        self.assertEqual(fresh["sources"]["gurman"]["reconfirmed"],1)
        self.assertEqual(fresh["items"][0]["id"],GURMAN_ID)
        self.assertEqual(fresh["items"][0]["min"],"800")
        self.assertEqual(fresh["cached"],0)

    def test_official_dates_win_and_new_year_registration_survives(self):
        from discover import still_active
        rules="Розыгрыш. Период покупки 01.12.2026 по 10.12.2026. Чеки принимаются с 01.12.2026 по 02.01.2027."
        h="Розыгрыш. Период покупки 01.12.2026 по 27.12.2026. Чеки принимаются с 01.12.2026 по 09.01.2027."
        result=card("test","Лента","https://example.org/receipt","",h,dt.date(2026,12,18),rules)
        self.assertEqual((result["buyEnd"],result["regEnd"]),("2026-12-10","2027-01-02"))
        self.assertTrue(still_active(result,"2026-12-18"))
        self.assertFalse(still_active(result,"2027-01-03"))

    def test_x5_fallback_uses_manual_canonical_record(self):
        import json
        from discover import discover
        src=pathlib.Path(__file__).resolve().parents[1]/"catalog.json"
        catalog=json.loads(src.read_text())
        manual=next(x for x in catalog["items"] if x["id"]=="x5-lovi-moment-26")
        legacy={"id":"auto-x5-old","title":"Лови момент, выиграй автомобиль и другие призы",
                "site":"https://www.x5club.ru/perekpromo?utm_source=old","kind":"Карта лояльности",
                "start":"2026-11-16","end":"2099-12-31"}
        self.assertEqual(manual["registration"],"https://x5club.ru/perekpromo")
        result=discover(catalog,{"discovery":{"items":[legacy]}},source_ids=set())
        self.assertEqual(result["items"],[])

    def test_structured(self):
        from discover import structured
        self.assertEqual(list(structured(b'<feed><entry><link href="/a"/><title>A</title></entry></feed>',"atom",{})),[("/a","A")])
        self.assertEqual(list(structured(b'{"itemListElement":[{"item":{"url":"/a","name":"A"}}]}',"json",{})),[("/a","A")])
        self.assertEqual(list(structured(b'{"rows":[{"href":"/b"}]}',"api",{"itemsPath":["rows"],"urlField":"href"})),[("/b","")])
    def test_partner_section_boundaries_dates_mechanics(self):
        from organizer_sections import read_sections
        day = dt.date(2026,12,19)
        footer = ('Общий срок с 09.11.2026 по 21.02.2027, включая выдачу призов. '
                  'Период совершения покупок с 09.11.2026 по 31.12.2026. Правила в приложении Бристоль.')
        def section(store="Бристоль", title="Тестовая серия", prize="Участвуйте в розыгрыше", terms=footer):
            return f"""<div class="popupBlock" data-flag="shop_popup7"><h1 class="shopContent__title">{title}</h1>
             <p class="shopContent__date">09.11.2026 – 31.12.2026</p>
             <p class="shopItem__text">Нажимайте «участвовать» в приложении {store}</p>
             <p class="shopItem__text">Покупайте напитки Добрый</p>
             <p class="shopItem__text">{prize}</p><p class="shopBottomText">{terms}</p></div>"""
        base = section()
        self.assertEqual(len(read_sections(base,day)[2]),1)
        self.assertEqual(read_sections(base,day)[2][0]["buyEnd"],"2026-12-31")
        row=read_sections(base,day)[2][0]
        self.assertEqual(row["kind"],"Приложение")
        self.assertNotIn("registration",row)
        self.assertNotIn("regEnd",row)
        self.assertFalse(read_sections(base.replace("в приложении Бристоль","в приложении банка Бристоль"),day)[2])
        for mixed in ("Загрузите кассовый чек", "Сканируйте QR-код чека", "Введите код с упаковки"):
            extra=f'<p class="shopItem__text">{mixed}</p>'
            self.assertFalse(read_sections(base.replace('<p class="shopBottomText">',extra+'<p class="shopBottomText">'),day)[2])
        self.assertFalse(read_sections(base,dt.date(2027,1,1))[2])
        for raw in [section(prize="Скидка 20%"), section(terms=footer.replace("31.12.2026","01.01.2027")),
                    section(terms=footer.replace("Бристоль","Дикси")), section(terms=footer+" Только в Перми."),
                    section(terms=footer+" Требуется лотерейный билет."), section()+section(),
                    section(terms="Срок вручения 09.11.2026 – 31.12.2026. Бристоль."),
                    section(terms="")+section(store="Дикси",terms=footer,title="Соседняя секция")]:
            self.assertFalse(read_sections(raw,day)[2])

    def test_partner_roundtrip_new_known_cached_and_expiry(self):
        from discover import discover
        from organizer_sections import URL
        day = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
        start,end=[d.strftime("%d.%m.%Y") for d in (day,day+dt.timedelta(days=5))]
        def block(i,name):
            return f"""<div class="popupBlock" data-flag="shop_popup{i}"><h1 class="shopContent__title">Тест {name}</h1>
            <p class="shopContent__date">{start} — {end}</p>
            <p class="shopItem__text">Активируйте предложение в приложении {name}</p>
            <p class="shopItem__text">Покупайте напитки Добрый{" с картой Х5 Клуб" if name=="Перекрёсток" else ""}</p>
            <p class="shopItem__text">Участвуйте в еженедельных розыгрышах</p>
            <p class="shopBottomText">Период совершения покупок с {start} по {end}. Подробности в приложении {name}.</p></div>"""
        src = ["dobry-partners"]
        catalog = {"items":[{"id":"base","site":URL,"source":URL,"title":"Общая акция"}]}
        with patch("discover.fetch_html", return_value=block(1,"Бристоль")+block(2,"Дикси")):
            first = discover(catalog,{},src)
            again = discover(catalog,{"discovery":first},src)
        self.assertEqual(first["sources"][src[0]]["new"],2)
        self.assertEqual(again["sources"][src[0]].get("new",0),0)
        self.assertEqual(again["sources"][src[0]]["reconfirmed"],2)
        self.assertEqual({r["id"] for r in first["items"]},{r["id"] for r in again["items"]})
        self.assertEqual(len(first["items"]),2)
        self.assertEqual({r["kind"] for r in first["items"]},{"Приложение"})
        with patch("discover.fetch_html", return_value=block(3,"Перекрёсток")):
            loyalty=discover(catalog,{},src)["items"][0]
        self.assertEqual(loyalty["kind"],"Карта лояльности")
        self.assertIn("Х5 Клуба",loyalty["summary"])
        self.assertNotIn("registration",loyalty)

        for row in first["items"]:
            row["checked"]=str(day-dt.timedelta(days=2))
            row["kind"]="Покупка или заказ"  # Already-verified r12 snapshot before automatic reclassification.
        with patch("discover.fetch_html",side_effect=TimeoutError()):
            cached=discover(catalog,{"discovery":first},src)
        self.assertEqual(cached["cached"],2)
        self.assertEqual({r["kind"] for r in cached["items"]},{"Приложение"})
        self.assertEqual({r["id"] for r in cached["items"]},{r["id"] for r in first["items"]})
        self.assertEqual(cached["sources"][src[0]]["status"],"unavailable")
        self.assertTrue(all(r["checked"]==str(day-dt.timedelta(days=2)) for r in cached["items"]))
        with patch("discover.fetch_html",return_value=block(1,"Бристоль")):
            curated=discover({"items":catalog["items"]+first["items"]},{"discovery":again},src)
        self.assertFalse(curated["items"])

class MagnitRulesHost(unittest.TestCase):
    def test_scoped_grocery_campaign_pdf(self):
        from discover import rules_pdf_link
        origin="https://magnit.ru/promo-product/2191470-example"
        url=("https://storage.yandexcloud.net/web-admin-api-core-prod/web-common-content/upload/"
             "8477c717-d0f9-49e1-861b-e7d3477d98f5.pdf")
        link=lambda u: f'<a href="{u}">Полные правила акции</a>'
        self.assertEqual(rules_pdf_link(link(url),origin),url)
        self.assertIsNone(rules_pdf_link(link(url),origin.replace("magnit.ru","example.org")))
        self.assertIsNone(rules_pdf_link(link(url.replace("web-admin-api-core-prod","other-bucket")),origin))
        self.assertIsNone(rules_pdf_link(link(url+"?other=1"),origin))

if __name__=="__main__":
    unittest.main()
