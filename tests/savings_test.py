from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from monitor import TextOnly
from urllib.error import HTTPError
from da_savings import SHOPS as DA_SHOPS, CATALOG as DA_CATALOG, collect_da, parse_catalogue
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
        self.assertEqual(denied["sources"],{"fix":"blocked","magnit":"ok","vv":"review","metro":"review","da":"review"})
        self.assertEqual(checked,[MAGNIT_INDEX,VV_PROMOS,METRO_PROMOS,TOYS,DA_SHOPS])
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



def da_html(cards, period='с 17 декабря 2026 г. по 30 декабря 2026 г.'):
    return '<a class="catalog-sections__item" href="/actions/"><h3 class="catalog-sections__item-title">Еженедельные акции</h3>' \
           '<div class="catalog-sections__item-date">Предложение<br>'+period+'</div></a>' \
           '<ul class="catalog__list">'+''.join(cards)+'</ul>'


def da_item(i, name, desc, was=(49,'90'), offer=(44,'90*'), badge='-10 %'):
    return f'<article class="promotions-card" id="bx_328_{i}_00112233445566778899001122334455">' \
           f'<h3 class="promotions-card__name">{name}</h3><p class="promotions-card__description">{desc}</p>' \
           f'<div class="discount-price__badge">{badge}</div>' \
           f'<div class="discount-price__old-price"><del class="discount-price__old-price-value">{was[0]}</del><sup>{was[1]}</sup></div>' \
           f'<div class="discount-price__new-price"><span class="discount-price__new-price-value">{offer[0]}</span><sup>{offer[1]}</sup></div></article>'


DA_BRANCHES = '<article class="shop-card"><h3 class="shop-card__city">Котельники</h3><p class="shop-card__address">Полевой проезд, стр. 1</p></article>'
DA_BREAD = da_item(123, 'Хлеб Фермерский', '200 г. * С 17 по 23 декабря')
DA_HERRING = da_item(124, 'Филе сельди Русское море', '400 г', was=(229,'90'),offer=(199,'90'),badge='-13%')


class DaSavings(unittest.TestCase):
    def test_exact_pack_price_msk_dates(self):
        state, rows = parse_catalogue(da_html([DA_BREAD, DA_HERRING]),MOMENT)
        self.assertEqual(state,'ok')
        self.assertEqual(rows[0],dict(id='123', name='Хлеб Фермерский',pack='200 г',priceKop=4490,wasKop=4990,
                                    startAt='2026-12-16T21:00:00Z',endAt='2026-12-23T20:59:59Z'))
        self.assertEqual(rows[1]['endAt'],'2026-12-30T20:59:59Z')
        self.assertEqual([x['id'] for x in parse_catalogue(da_html([DA_BREAD, DA_HERRING]),datetime(2026,12,23,21,tzinfo=timezone.utc))[1]], ['124'])
        self.assertEqual(parse_catalogue(da_html([DA_BREAD, DA_HERRING]),datetime(2026,12,30,21,tzinfo=timezone.utc)),('closed',[]))

    def test_unknown_footnotes_restricted_multibuy_and_conflicts_are_omitted(self):
        html=da_html([
            DA_BREAD,
            DA_BREAD.replace('_123_','_125_').replace('>44<','>43<'),
            da_item(126,'Вино игристое','750 мл',offer=(44,'90')),
            da_item(127,'Сыр бри','300 г при покупке двух упаковок',offer=(44,'90')),
            da_item(128,'Сыр в вине','300 г',offer=(44,'90')),
            da_item(129,'Хлеб ржаной','* С 17 по 31 декабря'),
            da_item(130,'Хлеб тостовый','450 г. * Цена за 1 шт. при покупке двух'),
            da_item(131,'Яблоки красные','700 г',offer=(44,'90'),badge='Цена'),
            DA_HERRING,
        ])
        self.assertEqual([x['id'] for x in parse_catalogue(html,MOMENT)[1]],['124'])
        self.assertEqual(parse_catalogue(da_html([DA_BREAD], 'с 17 по 30 декабря'),MOMENT),('review',[]))

    def test_cross_year_star_uses_only_years_inside_catalogue(self):
        state,rows=parse_catalogue(da_html([da_item(123,'Хлеб ржаной','200 г. * С 30 декабря по 2 января')],
            'с 30 декабря 2026 г. по 12 января 2027 г.'),MOMENT)
        self.assertEqual((state,rows[0]['startAt'],rows[0]['endAt']),('ok','2026-12-29T21:00:00Z','2027-01-02T20:59:59Z'))

    def test_location_gate_robot_denial_and_transient_fallback(self):
        moment2=datetime(2026,12,19,21,tzinfo=timezone.utc)
        checked=[]
        def read(u):
            checked.append(u)
            return ('ok', DA_BRANCHES if u==DA_SHOPS else da_html([DA_BREAD,DA_HERRING]))
        fresh=collect_da({},read,MOMENT)
        self.assertEqual(checked,[DA_SHOPS,DA_CATALOG])
        self.assertEqual(fresh['shops'],['Полевой проезд, стр. 1'])
        self.assertEqual(collect_da({}, lambda u: ('ok',DA_BRANCHES.replace('Котельники','Люберцы')),MOMENT)['status'],'review')
        kept=collect_da(fresh,lambda u: ('blocked',''),moment2)
        self.assertEqual((kept['offers'],kept['verifiedAt']),(fresh['offers'],fresh['verifiedAt']))
        self.assertNotIn('offers',collect_da(fresh,lambda u: ('unavailable',''),datetime(2026,12,20,17,tzinfo=timezone.utc)))
        self.assertNotIn('offers',collect_da(fresh,lambda u: ('closed',''),moment2))

    @unittest.skipUnless(os.getenv('DA_ACTIONS_HTML') and os.getenv('DA_SHOPS_HTML'), 'optional official 200 HTML pair')
    def test_both_real_public_da_bodies(self):
        shop,catalog=(Path(os.environ[k]).read_text() for k in ('DA_SHOPS_HTML','DA_ACTIONS_HTML'))
        result=collect_da({},lambda u: ('ok',shop if u==DA_SHOPS else catalog),MOMENT)
        self.assertEqual(result['status'],'ok')
        self.assertEqual(result['region'],'Котельники')
        self.assertTrue(any('Полевой' in s for s in result['shops']))
        rows={x['id']:x for x in result['offers']}
        self.assertEqual((rows['6905']['priceKop'],rows['6905']['endAt']),(4490,'2026-12-23T20:59:59Z'))
        self.assertEqual((rows['6811']['priceKop'],rows['6811']['endAt']),(19990,'2026-12-30T20:59:59Z'))

if __name__=="__main__":
    unittest.main()
