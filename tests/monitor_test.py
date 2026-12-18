import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from monitor import fingerprint, observation

class Monitoring(unittest.TestCase):
    def test_ignore_scripts(self):
        text = "Public official rules " * 12
        self.assertEqual(fingerprint(f"<p>{text}</p><script>1</script>".encode(), "text/html"),
                         fingerprint(f"<p>{text}</p><script>2</script>".encode(), "text/html"))
        self.assertNotEqual(fingerprint(text.encode(), "text/plain"),
                            fingerprint((text + " changed").encode(), "text/plain"))
    def test_baseline_and_errors(self):
        a = observation({}, "https://example.com/rules", "rules", "2026-12-16T00:00:00Z", "ok", "a")
        self.assertEqual(a["changedAt"], "")
        b = observation(a, a["url"], "rules", "2026-12-16T06:00:00Z", "unavailable")
        self.assertEqual(b["digest"], "a")
        self.assertEqual(b["changedAt"], "")
        c = observation(b, b["url"], "rules", "2026-12-16T12:00:00Z", "ok", "b")
        self.assertEqual(c["changedAt"], c["checkedAt"])
        d = observation(c, c["url"], "rules", "2026-12-16T18:00:00Z", "ok", "b")
        self.assertEqual(d["changedAt"], c["changedAt"])
        e = observation(d, "https://example.com/new", "rules", "2026-12-17T00:00:00Z", "ok", "c")
        self.assertEqual(e["changedAt"], "")

    def test_public_only(self):
        from monitor import safe_url
        from unittest.mock import patch
        for ip in ("127.0.0.1","::1","10.0.0.1","169.254.169.254","224.0.0.1"):
            with patch("monitor.socket.getaddrinfo",return_value=[(0,0,0,"",(ip,443))]):
                with self.assertRaises(ValueError):
                    safe_url("https://example.org/")
        for url in ("http://example.org/","https://user@example.org/","https://example.org:8080/"):
            with self.assertRaises(ValueError):
                safe_url(url)

    def test_receipt_dates_with_time_and_new_year(self):
        import datetime as dt
        from discover import registration_dates
        self.assertEqual(
            registration_dates("Период совершения покупок с Картой №1 и регистрации чеков для участия в акции с 00 часов 01 мин 00 сек «1» декабря 2026 года по 23 час 59 мин 59 сек «15» января 2027 года"),
            (dt.date(2026, 12, 1), dt.date(2027, 1, 15)))
        self.assertEqual(
            registration_dates("Период регистрации участниками кассовых чеков: с 18.11.2026 г. по 31.12.2026 г."),
            (dt.date(2026, 11, 18), dt.date(2026, 12, 31)))
        self.assertIsNone(registration_dates("Регистрация чеков завершена. Выдача призов с 01.01.2027 по 31.01.2027."))

    def test_invalid_calendar_date_does_not_hide_next_valid_range(self):
        import datetime as dt
        from discover import dates
        self.assertEqual(dates("31.11.2026 по 05.12.2026; 01.12.2026 по 15.01.2027"),
                         (dt.date(2026, 12, 1), dt.date(2027, 1, 15)))

    def test_local_recommendations(self):
        from discover import eligible_offer, DIRECTORIES, SITEMAPS
        self.assertFalse(eligible_offer({"site": "https://afimall.ru/ny2027/", "store": "Афимолл", "region": "Москва"}))
        self.assertFalse(eligible_offer({"site": "https://example.org/promo", "store": "ТРЦ Новый", "region": "Москва"}))
        self.assertFalse(eligible_offer({"site": "https://example.org/promo", "store": "Магнит", "region": "Новосибирск"}))
        self.assertFalse(eligible_offer({"site": "https://semishagoff.org/sales/promo/", "store": "Семишагофф"}))
        self.assertTrue(eligible_offer({"site": "https://winprize.prosushi.ru/", "store": "Магнит, Перекрёсток, Ozon Fresh", "kind": "Чек"}))
        self.assertTrue(eligible_offer({"site": "https://lenta.com/landings/toxis/", "store": "Лента", "region": "Москва и Московская область", "kind": "Покупка или заказ"}))
        self.assertNotIn("aura", [row[0] for row in DIRECTORIES + SITEMAPS])
        self.assertIn("sushi", [row[0] for row in DIRECTORIES + SITEMAPS])

    def test_watch_for_results_after_purchase_closed(self):
        from monitor import watch_until
        item={"id":"manual", "end":"2026-12-31", "stages":[{"result":"2027-01-17"}]}
        self.assertEqual(watch_until(item,"rules"),"2026-12-31")
        self.assertEqual(watch_until(item,"results"),"2027-01-31")
        item["stages"].append({"result":"2028-01-01","personal":True})
        self.assertEqual(watch_until(item,"results"),"2027-01-31")

    def test_explicit_same_host_html_rules(self):
        from discover import rules_html_link
        page = "https://promo.example.org/"
        html = ('<a href="https://other.example.org/rules">Правила акции</a>'
                '<a href="/privacy">Политика персональных данных</a>'
                '<a href="/rules?token=secret">Правила акции</a>'
                '<a href="/rules">Правила проведения акции</a>')
        self.assertEqual(rules_html_link(html, page), page + "rules")
        self.assertIsNone(rules_html_link('<a href="/login">Правила акции</a>', page))

if __name__ == "__main__":
    unittest.main()
