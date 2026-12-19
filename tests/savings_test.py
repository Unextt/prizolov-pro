from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from monitor import TextOnly
from urllib.error import HTTPError
from savings import INDEX,MAGNIT_INDEX,PILOT,VV_PROMOS,METRO_PROMOS,collect,parse_coupon,parse_magnit,parse_vv,parse_metro

MOMENT=datetime(2026,12,19,16,35,tzinfo=timezone.utc)
TOYS="https://magnit.ru/promo-product/2191340-detskie-igrushki?shopCode=992301"
SYNTHETIC_COUPON="""
Правила проведения акции «Промокод E-FIX400 на 400 рублей на заказ от 1700 рублей».
1.3. Для теста предоставляется Скидка, равная номиналу Промокода – 400 руб.
Скидка распределяется пропорционально, номинал Скидки снижается при исключении товара.
1.4. Наименование Промокода Акции – E-FIX400.
2. Доступно в мобильном приложении Fix Price. Доставка курьером до двери, Пункт выдачи заказов, Самовывоз из магазина.
Применение Промокода на кассе розничного магазина «Fix Price» недоступно.
Промокод можно активировать только один раз. Заказы, куда входит хоть один товар из алкогольной продукции, исключены.
Если итоговая сумма заказа (после окончания сборки заказа) меньше 700 рублей, код не принимается.
2.1. Для получения скидки в размере 400 руб. надо набрать товаров на сумму от 1700 рублей.
2.3. Срок проведения Акции: 00.01 часов 01.12.2026 - 23.59 часов 31.03.2027 по московскому времени.
2.4. Не суммируется с акционными предложениями Программы лояльности.
2.9. Минимальная стоимость товаров составляет не менее 1700 рублей; на стоимость доставки не распространяется.
2.12. Магазин может досрочно прекратить действие Промокода.
"""
SYNTHETIC_TOYS="""
Скидка на категорию Детские игрушки -30% Описание
При предъявлении на кассе карты Магнит Плюс. Акция действует с 18 декабря по 19 декабря 2026 г.
Акция действует во всех магазинах Магнит Семейный и Магнит Экстра.
Особые условия: кроме акций «1+1», «2+1» и акции «Скидка на набор от 2 штук и более»; не суммируется с другими скидками.
Рекомендуем: Алкоголь и лотерея.
"""

SYNTHETIC_VV = "Промокоды ВкусВилл Воспользуйтесь промокодом на свой первый заказ -200 ₽ на первый заказ от 1000 ₽ 1раз 1раз Промокод скопирован Как и где ввести промокод Делаете заказ своей первой доставки и вводите промокод при ее оформлении. Как покупать выгодно"

METRO = """
HAPPY Промокод «HAPPY» предоставляет скидку 15% на первый заказ на сайте online.metro-cc.ru или в мобильном приложении METRO (18+) только для новых клиентов.
Минимальная сумма заказа зависит от региона и может отличаться. Максимальный размер скидки на заказ – 1000 рублей.
Предложение не действует при покупке в ТЦ METRO и при самовывозе. Не распространяется на алкогольную продукцию, на б/а продукцию (б/а пиво, б/а вино), на пиротехнические изделия, а также на товары с отметкой «финальная цена».
Промокод не суммируется с текущими акциями и скидками. Организатор вправе досрочно изменить условия или завершить проведение акции. ДРУЖИМ Промокод
"""

class Savings(unittest.TestCase):
    def test_metro_never_assumes_a_fixed_minimum_channel_or_expiration(self):
        self.assertEqual(parse_metro(METRO),dict(kind="metro-first",code="HAPPY",percent=15,cap=1000))
        for changed in [
            METRO.replace("только для новых клиентов","для всех включая повторный заказ"),
            METRO.replace("ДРУЖИМ Промокод","до 15.12.2026 ДРУЖИМ Промокод"),
            METRO.replace("Не распространяется на алкогольную продукцию", "Действует на алкогольную продукцию"),
            METRO.replace("и при самовывозе", ""),
        ]:
            self.assertIsNone(parse_metro(changed))

    @unittest.skipUnless(os.getenv("METRO_HTTP_HTML"),"optional real official catalogue 200 body")
    def test_public_metro_offer(self):
        p=TextOnly()
        p.feed(Path(os.environ["METRO_HTTP_HTML"]).read_text())
        self.assertEqual(parse_metro(" ".join(p.parts))["cap"],1000)

    def test_vkusvill_requires_public_consistent_first_delivery(self):
        self.assertEqual(parse_vv(SYNTHETIC_VV),dict(kind="vv-first",discount=200,basket=1000,code="1раз"))
        for changed in ("персональная скидка", "закрытый розыгрыш", "акция по 18.12"):
            self.assertIsNone(parse_vv(SYNTHETIC_VV.replace("Как покупать выгодно",changed+" Как покупать выгодно")))
        self.assertIsNone(parse_vv(SYNTHETIC_VV.replace("1раз 1раз","1раз 3раз")))
        self.assertIsNone(parse_vv(SYNTHETIC_VV.replace("первой доставки","повторной доставки")))

    @unittest.skipUnless(os.getenv("VV_HTTP_HTML"),"optional ordinary HTTP 200 offer body")
    def test_official_vkusvill_coupon(self):
        p=TextOnly()
        p.feed(Path(os.environ["VV_HTTP_HTML"]).read_text())
        self.assertEqual(parse_vv(" ".join(p.parts))["code"],"1раз")

    def test_store_404_never_reuses_old_code(self):
        def read(url,_):
            if url==VV_PROMOS: raise HTTPError(url,404,"fixture",None,None)
            raise OSError("network")
        historic={"entries":[{"url":VV_PROMOS,"verifiedAt":"2026-12-19T16:00:00Z","facts":parse_vv(SYNTHETIC_VV)}]}
        row=collect(historic,lambda u:(True,2),read,TextOnly,MOMENT)["entries"][0]
        self.assertEqual(row["status"],"closed")
        self.assertNotIn("facts",row)

    def test_fixed_coupon_requires_complete_conditions(self):
        row=parse_coupon(SYNTHETIC_COUPON,PILOT[1])
        self.assertEqual((row["kind"],row["discount"],row["basket"],row["minimumFinal"]),("coupon",400,1700,700))
        self.assertEqual(row["endAt"],"2027-03-31T20:59:59Z")
        for text in (SYNTHETIC_COUPON+"Розыгрыш 400 ₽",
                     SYNTHETIC_COUPON.replace("01.12.2026","02.12.2026"),
                     SYNTHETIC_COUPON.replace("на сумму от 1700","на сумму от 1800"),
                     SYNTHETIC_COUPON.replace("Промокод можно активировать только один раз",""),
                     SYNTHETIC_COUPON.replace("досрочно прекратить действие Промокода","")):
            self.assertIsNone(parse_coupon(text,PILOT[1]))

    def test_magnit_is_exact_narrow_discount_not_guess(self):
        row=parse_magnit(SYNTHETIC_TOYS,TOYS)
        self.assertEqual((row["kind"],row["percent"],row["category"]),("discount",30,"Детские игрушки"))
        self.assertEqual(row["endAt"],"2026-12-19T20:59:59Z")
        for text,url in ((SYNTHETIC_TOYS,TOYS.replace("detskie-igrushki","vodka")),
                         (SYNTHETIC_TOYS,TOYS.replace("magnit.ru","magnit.ru.invalid")),
                         (SYNTHETIC_TOYS.replace("-30%","до 30%"),TOYS),
                         (SYNTHETIC_TOYS.replace("2026 г.",""),TOYS),
                         (SYNTHETIC_TOYS.replace("и Магнит Экстра",""),TOYS)):
            self.assertIsNone(parse_magnit(text,url))

    def test_source_allowlist_blocks_refetch_and_hides_uncertain(self):
        offers={INDEX:f'<a href="{PILOT[1]}">coupon</a>',
                MAGNIT_INDEX:f'<a href="{TOYS}">toy</a><a href="{TOYS.replace("detskie-igrushki","vodka")}">vodka</a>',
                TOYS:SYNTHETIC_TOYS, PILOT[1]:SYNTHETIC_COUPON}
        checked=[]
        def download(url,_):
            checked.append(url)
            return offers.get(url,"unrelated").encode(),"text/html","utf-8"
        denied=collect({},lambda url:(not url.startswith("https://fix-price.com/"),2),download,TextOnly,MOMENT)
        self.assertEqual(denied["sources"],{"fix":"blocked","magnit":"ok","vv":"review","metro":"review"})
        self.assertEqual(checked,[MAGNIT_INDEX,VV_PROMOS,METRO_PROMOS,TOYS])
        self.assertEqual([x.get("facts",{}).get("kind") for x in denied["entries"]], [None,None,None,None,"discount"])
        permitted=collect(denied,lambda u:(True,2),download,TextOnly,MOMENT)
        self.assertEqual([x["facts"]["kind"] for x in permitted["entries"] if x["status"]=="ok"],["coupon","discount"])
        end=collect(permitted,lambda u:(True,2),download,TextOnly,datetime(2026,12,20,tzinfo=timezone.utc))
        self.assertEqual(next(x for x in end["entries"] if x["url"]==TOYS)["status"],"closed")
        offers[TOYS]="New rules with unknown conditions."
        review=collect(permitted,lambda u:(True,2),download,TextOnly,MOMENT)
        self.assertNotIn("facts",next(x for x in review["entries"] if x["url"]==TOYS))

    @unittest.skipUnless(os.getenv("OFFICIAL_FIX_TEXT"),"optional official indexed text")
    def test_official_fix(self):
        self.assertEqual(parse_coupon(Path(os.environ["OFFICIAL_FIX_TEXT"]).read_text(),PILOT[1])["discount"],400)

    @unittest.skipUnless(os.getenv("OFFICIAL_MAGNIT_TEXT"),"optional official indexed text")
    def test_official_magnit(self):
        self.assertEqual(parse_magnit(Path(os.environ["OFFICIAL_MAGNIT_TEXT"]).read_text(),TOYS)["percent"],30)

if __name__=="__main__":
    unittest.main()
