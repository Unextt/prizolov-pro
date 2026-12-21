from datetime import datetime,timezone
from pathlib import Path
import os
import sys
import unittest
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from monitor import TextOnly
from restaurant_savings import INDEX, SET, SET_ZONE, PATI, UP_PROMOS, UP_ZONE, DELUXE_INDEX, DELUXE_ZONE, DELUXE_SECOND, PIROG_ZONE, PIROG_RULES, collect, parse

NOW=datetime(2026,12,19,17,0,tzinfo=timezone.utc)
HOURS=SET+"/promos/51"
PICKUP=SET+"/promos/31"
FIRST=SET+"/promos/16"
PATI_GIFT=PATI+"/actions/4328"
PATI_HOURS_URL=PATI+"/actions/3741"
SCOPE="<h1>Доставка и оплата в Котельниках</h1><h2>Адреса самовывоза</h2>"
HOURS_TEXT="""
Скидка на доставку или самовывоз — выбор ваш.
ПРОМОКОД 3️⃣0️⃣2️⃣0️⃣ - действует скидка на САМОВЫВОЗ 20%
ПРОМОКОД 3️⃣0️⃣4️⃣0️⃣ - действует скидка на ДОСТАВКУ 10%
Действует: Понедельник - Четверг. Время: с 12:00 до 15:00.
Не действует на предзаказы после 15:00. Действует только в приложении.
Действует на категории: Роллы, Запеченные роллы, Суши. Не суммируется с другими акциями.
"""
PICKUP_TEXT="""
Дарим Калифорнию в подарок за самовывоз при заказе от 1400₽.
Укажите промо-код при оформлении заказа 325 скопировать.
Промокод применяется только на сайте или приложении.
Промокод действует только на самовывоз. Не суммируется с другими промокодами.
К подарочному роллу не идет гарнир.
"""
FIRST_TEXT="""
Ролл Филадельфия в подарок для новых пользователей приложения.
Промокод «888». Действует только на первый заказ в приложении.
Действует только 1 раз на номер телефона.
Действует при заказе от 1799 рублей. Не суммируется с другими промокодами. Гарниры к роллу не идут.
"""
PATI_OK="""
Даём пиццу «Маргарита» в подарок при заказе от 3800 рублей через приложение «Суши Пати» по промокоду ПАТИ.
Акция действует в любой день недели. Только на заказы с доставкой, сделанные через приложение.
Получить подарок можно один раз. Не суммируется с другими акциями.
Шаги: заказ суммой не менее 3800 рублей; ввести промокод «ПАТИ».
"""

PATI_HOURS='''
Делая заказ любых блюд нашего меню в будние дни с 12:00 до 22:00, вы получаете скидку 10%!
Акция не действует в праздничные дни. Не суммируется с другими акциями, подарками и спецпредложениями.
Скидки не распространяются на сеты (наборы), роллы ,суши ,соусы и напитки.
Указанные акции действуют при заказе через сайт, по телефону, через мобильное приложение.
При заказе через сторонние сервисы указанные акции не действуют. Вернуться назад
'''
UP_BIRTHDAY='''
СКИДКА В ДЕНЬ РОЖДЕНИЯ. Скидка предоставляется 7 дней до дня рождения, и в течение 7 дней после дня рождения.
Скидка 15% действует только на заказы от 1790 ₽. Озвучьте администратору в ресторане.
Скидка сработает автоматически после заполнения даты рождения. Необходимо предоставить документ удостоверяющий личность.
Дата рождения указывается только 1 раз. Исправление невозможно. Не суммируется с другими акциями и промокодами.
'''
UP_PLACE='<title>Адреса ресторанов UP SUSHI в Котельниках</title><p>Сосновая, 1к4</p><p>ресторан с просторным залом</p>'

DELUXE_TEXT="""Скидка 40% на вторую пиццу 32 см 222 Пицца? С воскресенья по четверг добавьте любые две и более пиццы в корзину (одна из них должна быть 32 см) примените промокод 222 скидка 40% на вторую пиццу 32 см Ваша! Пиццы XXL в акции не участвуют. Действует через сайт и мобильное приложение, не суммируется с другими акциями. Скидка действует на одну пиццу 32 см в заказе, не действует на половинки пицц. Применить Меню"""
PIROG_TEXT="""Акции пекарни. Получите пирог с капустой или яблоком в подарок!* * При покупке 5 пирогов. Скидки и акции не суммируются! Наши контакты:"""
PIROG_TILE=f"""<title>Осетинские пироги Котельники</title><p>Получите сладкий пирог в подарок!* * При покупке 5 пирогов. Скидки и акции не суммируются!</p><a href="{PIROG_RULES}">Смотреть все акции</a><p>В корзину</p>Осетинские пироги с доставкой в район м. Котельники в пекарне."""

class Restaurants(unittest.TestCase):
    def test_local_pizzeria_and_bakery_strict_scope(self):
        self.assertEqual(parse(DELUXE_SECOND, DELUXE_TEXT),[dict(type="deluxe-second",mode="unknown",percent=40,size=32,code="222",quantity=2)])
        self.assertIsNone(parse(DELUXE_SECOND,DELUXE_TEXT.replace("примените промокод 222","примените промокод 444")))
        self.assertIsNone(parse(DELUXE_SECOND,DELUXE_TEXT.replace("Применить Меню","только на самовывоз. Применить Меню")))
        self.assertIsNone(parse(DELUXE_SECOND,DELUXE_TEXT.replace("Применить Меню","Акция действует по 18.12. Применить Меню")))
        self.assertEqual(parse(PIROG_RULES,PIROG_TEXT)[0]["quantity"],5)
        pages={PIROG_ZONE:PIROG_TILE,PIROG_RULES:PIROG_TEXT,DELUXE_INDEX:f'<a href="{DELUXE_SECOND}">Акции</a>',
               DELUXE_ZONE:"Пицца «Делюкс» районы для доставки (города: Люберцы, Котельники)",DELUXE_SECOND:DELUXE_TEXT}
        def mock(u,_):return pages[u].encode(),"text/html","utf-8"
        def run():
            o=collect({},lambda u:(True,2),mock,TextOnly,NOW)
            return {r["url"]:r for r in o["entries"]}
        self.assertEqual(run()[PIROG_RULES]["status"],"ok")
        self.assertEqual(run()[DELUXE_SECOND]["status"],"ok")
        pages[PIROG_RULES]=PIROG_TEXT.replace("5 пирогов","6 пирогов")
        pages[DELUXE_ZONE]=pages[DELUXE_ZONE].replace("Котельники","Томилино")
        for url in (PIROG_RULES,DELUXE_SECOND):
            self.assertEqual(run()[url]["status"],"review")
            self.assertNotIn("facts",run()[url])

    @unittest.skipUnless(os.getenv("LOCAL_R12_HTTP"),"optional actual official HTML bodies")
    def test_recent_public_non_sushi_offers(self):
        base=Path(os.environ["LOCAL_R12_HTTP"])
        paths={PIROG_ZONE:"pirog-city",PIROG_RULES:"pirog-rules",DELUXE_INDEX:"deluxe-promos",
               DELUXE_ZONE:"deluxe-about",DELUXE_SECOND:"skidka-40"}
        def read(url,_):return (base/(paths[url]+".html")).read_bytes(),"text/html","utf-8"
        feed=collect({},lambda u:(True,2),read,TextOnly,NOW)
        found={row["url"]:row["facts"][0] for row in feed["entries"] if row["status"]=="ok"}
        self.assertEqual(found[PIROG_RULES]["quantity"],5)
        self.assertEqual(found[DELUXE_SECOND]["code"],"222")

    def test_explicit_filters_first_order_and_conflicts(self):
        self.assertEqual([(e['mode'],e['percent'],e['code']) for e in parse(HOURS,HOURS_TEXT)],
                         [('delivery',10,'3040'),('pickup',20,'3020')])
        self.assertEqual(parse(PICKUP,PICKUP_TEXT)[0]['min'],1400)
        self.assertEqual(parse(FIRST,FIRST_TEXT)[0]['mode'],'unknown')
        self.assertEqual(parse(PATI_GIFT,PATI_OK)[0]['min'],3800)
        self.assertIsNone(parse(PATI_GIFT,PATI_OK.replace("не менее 3800","не менее 3500")))
        self.assertIsNone(parse(HOURS,HOURS_TEXT.replace("12:00","62:00")))
        self.assertIsNone(parse(HOURS,HOURS_TEXT.replace("только в приложении","персональный промокод")))
        self.assertIsNone(parse(PICKUP,PICKUP_TEXT+" Акция действует до 1 декабря."))
        self.assertIsNone(parse("https://fake.example/promos/31",PICKUP_TEXT))

    def test_fetch_gating_scope_unlisted_and_cached_failure(self):
        pages={
            INDEX["setsushi"]: f'<a href="{HOURS}">Выгода</a><a href="{PICKUP}">Самовывоз</a><a href="https://fake.example/">Чужой сайт</a>',
            SET_ZONE:SCOPE, HOURS:HOURS_TEXT, PICKUP:PICKUP_TEXT,
            INDEX["sushipati"]:f'<title>Доставка в Люберцах и Котельники</title><a href="{PATI_GIFT}">Пицца</a>',
            PATI_GIFT:PATI_OK.replace("не менее 3800","не менее 3500"),
        }
        fetched=[]
        def read(url,d):
            fetched.append(url)
            return pages[url].encode(),"text/html","utf-8"
        fresh=collect({},lambda url:(True,2),read,TextOnly,NOW)
        got={r['url']:r for r in fresh['entries']}
        self.assertEqual(got[HOURS]['status'],'ok')
        self.assertEqual(got[PICKUP]['status'],'ok')
        self.assertEqual(got[FIRST]['status'],'closed')
        self.assertEqual(got[PATI_GIFT]['status'],'review')
        self.assertNotIn("https://fake.example/",fetched)
        fetched.clear()
        denied=collect(fresh,lambda url:(False,2),read,TextOnly,NOW)
        self.assertFalse(fetched)
        self.assertEqual(next(r for r in denied['entries'] if r["url"]==HOURS)["status"],"blocked")
        self.assertTrue(next(r for r in denied['entries'] if r["url"]==HOURS)["facts"])
        pages[SET_ZONE]=SCOPE.replace("Котельниках","Москве")
        wrong=collect(fresh,lambda url:(True,2),read,TextOnly,NOW)
        self.assertFalse(next(r for r in wrong['entries'] if r['url']==HOURS).get('facts'))

    def test_new_sources_have_local_scope_and_no_speculation(self):
        self.assertEqual(parse(PATI_HOURS_URL,PATI_HOURS),[dict(type="pati-hours",mode="delivery",percent=10,**{"from":"12:00","until":"22:00"})])
        self.assertEqual(parse(UP_PROMOS,UP_BIRTHDAY),[dict(type="up-birthday",mode="venue",percent=15,min=1790,before=7,after=7)])
        self.assertIsNone(parse(PATI_HOURS_URL,PATI_HOURS.replace("скидку 10%!","скидку 10%! Скидка 20%.")))
        self.assertIsNone(parse(PATI_HOURS_URL,PATI_HOURS.replace("в будние дни","со вторника по воскресенье")))
        self.assertIsNone(parse(UP_PROMOS,UP_BIRTHDAY.replace("в ресторане","только по телефону")))
        self.assertIsNone(parse(UP_PROMOS,UP_BIRTHDAY.replace("Озвучьте", "Персональная скидка. Озвучьте")))
        self.assertIsNone(parse(UP_PROMOS,UP_BIRTHDAY+" Акция действует до 18 декабря."))
        self.assertIsNone(parse(PATI_HOURS_URL,PATI_HOURS.replace("Вернуться назад","Акция действует по 18.12. Вернуться назад")))
        self.assertIsNone(parse(PATI_HOURS_URL,PATI_HOURS.replace("Вернуться назад","В Котельниках скидка 20%. Вернуться назад")))

    def test_disappearance_is_different_from_network_failure(self):
        pages={PATI_HOURS_URL:PATI_HOURS, INDEX["sushipati"]:f'<title>Доставка в Люберцах и Котельники</title><a href="{PATI_HOURS_URL}">Акции</a>',UP_PROMOS:UP_BIRTHDAY,UP_ZONE:UP_PLACE}
        def receive(url,d):
            result=pages[url]
            if isinstance(result,int):
                raise HTTPError(url,result,"fixture",None,None)
            return result.encode(),"text/html","utf-8"
        permit=lambda url:(True,2)
        def by_url(value, url):
            return next(x for x in value["entries"] if x["url"]==url)
        seed=collect({},permit,receive,TextOnly,NOW)
        self.assertEqual(by_url(seed,PATI_HOURS_URL)["status"],"ok")
        self.assertEqual(by_url(seed,UP_PROMOS)["status"],"ok")
        pages[PATI_HOURS_URL]=503
        pages[UP_PROMOS]=404
        retry=collect(seed,permit,receive,TextOnly,NOW.replace(hour=20))
        self.assertEqual(by_url(retry,PATI_HOURS_URL)["status"],"unavailable")
        self.assertEqual(by_url(retry,PATI_HOURS_URL)["verifiedAt"],by_url(seed,PATI_HOURS_URL)["verifiedAt"])
        self.assertEqual(by_url(retry,UP_PROMOS)["status"],"closed")
        self.assertNotIn("verifiedAt",by_url(retry,UP_PROMOS))
        pages[PATI_HOURS_URL]=PATI_HOURS
        pages[INDEX["sushipati"]]=pages[INDEX["sushipati"]].replace('Котельники','Жулебино')
        pages[UP_PROMOS]=UP_BIRTHDAY.replace("СКИДКА В ДЕНЬ РОЖДЕНИЯ","АРХИВ")
        unknown=collect(seed,permit,receive,TextOnly,NOW)
        for item in (PATI_HOURS_URL,UP_PROMOS):
            self.assertEqual(by_url(unknown,item)["status"],"review")
            self.assertNotIn("facts",by_url(unknown,item))

    @unittest.skipUnless(os.getenv("RESTAURANT_REAL_HTML"), "optional actual HTML fetched from official public pages")
    def test_public_new_restaurant_html(self):
        base=Path(os.environ["RESTAURANT_REAL_HTML"])
        urls={PATI_HOURS_URL:"pati-hours", INDEX["sushipati"]:"pati-index", UP_PROMOS:"up-index", UP_ZONE:"up-venue"}
        def read(url, _):
            return (base/(urls[url]+".html")).read_bytes(),"text/html","utf-8"
        result=collect({},lambda url:(True,2),read,TextOnly,NOW)
        facts={r["url"]:r["facts"][0] for r in result["entries"] if r["status"]=="ok"}
        self.assertEqual(facts[PATI_HOURS_URL]["percent"],10)
        self.assertEqual(facts[UP_PROMOS]["min"],1790)

    @unittest.skipUnless(os.getenv("SET_INDEXED_DIR"),"optional official indexed fixtures")
    def test_public_setsushi_text(self):
        base=Path(os.environ["SET_INDEXED_DIR"])
        self.assertEqual(parse(HOURS,(base/"hours.txt").read_text())[0]["code"],"3040")
        self.assertEqual(parse(PICKUP,(base/"pickup.txt").read_text())[0]["min"],1400)
        self.assertEqual(parse(FIRST,(base/"first.txt").read_text())[0]["min"],1799)

    @unittest.skipUnless(os.getenv("PATI_HTTP_HTML"),"optional ordinary 200 HTTP exact source")
    def test_live_pati_offer_conflict_is_not_published(self):
        page=TextOnly()
        page.feed(Path(os.environ["PATI_HTTP_HTML"]).read_text())
        self.assertIsNone(parse(PATI_GIFT," ".join(page.parts)))

class NearbyRestaurantSources(unittest.TestCase):
    def test_exact_pickup_and_verified_venue_and_delivery(self):
        from datetime import datetime, timezone
        from monitor import TextOnly
        from restaurant_savings import (collect,NIYAMA_PICKUP,NIYAMA_BRANCH,NIYAMA_ORDER,
            SAD,SAD_DELIVERY,SAD_BIRTHDAY,SAD_ORDER)
        pages={
            NIYAMA_PICKUP:'<h3>Скидка 15% на самовывоз</h3><p>Постоянная скидка 15% при заказе самовывоза</p><h3>Скидка на день рождения</h3>',
            NIYAMA_BRANCH:'<title>Японский ресторан Нияма в Люберцах</title><p>Люберцы, Новорязанское шоссе, 7</p><p>метро Котельники, далее пешком</p>',
            NIYAMA_ORDER:'<h3>Самовывоз со скидкой 15%</h3><p>Выберите удобный ресторан и сделайте заказ «самовывоз»</p>',
            SAD+'/':f'<p>м. Котельники, микрорайон Белая Дача д.2</p><a href="{SAD_DELIVERY}">Доставка</a><a href="{SAD_BIRTHDAY}">День рождения</a>',
            SAD_ORDER:'<p>м. Котельники, микрорайон Белая Дача д.2</p><p>Сегодня у нас доступна услуга доставки еды</p>',
            SAD_DELIVERY:'<h1>Бесплатная доставка еды</h1><p>26.07.2023 Бесплатная доставка еды по районам: Котельники, Жулебино, Дзержинский. С кидку на доставку от 3000 руб. составляет 10% Ресторан Белый сад - </p>',
            SAD_BIRTHDAY:'<h1>Скидка в день рождения</h1><p>26.07.2023 Скидка 10% в ресторане Белый сад, имениннику ко дню рождения! Скидка распространяется на компанию до 9 человек. Ресторан Белый сад - </p>',
        }
        def run(pages):
            moment=datetime(2026,12,21,15,tzinfo=timezone.utc)
            r=collect({},lambda u:(u in pages,2),lambda u,d:(pages[u].encode(),"text/html","utf-8"),TextOnly,moment)
            return {k['url']:k.get('facts') for k in r['entries']}
        facts=run(pages)
        self.assertEqual(facts[NIYAMA_PICKUP],[dict(type="niyama-pickup",mode="pickup",percent=15)])
        self.assertEqual(facts[SAD_DELIVERY],[dict(type="sad-delivery",mode="delivery",percent=10,min=3000)])
        self.assertEqual(facts[SAD_BIRTHDAY],[dict(type="sad-birthday",mode="venue",percent=10,maxPeople=9)])
        for page,before,after,remove in [
            (NIYAMA_BRANCH,"Котельники","Выхино",NIYAMA_PICKUP),(NIYAMA_ORDER,"15%","20%",NIYAMA_PICKUP),
            (SAD_ORDER,"доступна услуга доставки еды","доставка прекращена",SAD_DELIVERY),
            (SAD_DELIVERY,"Котельники, ","",SAD_DELIVERY),(SAD+'/',f'<a href="{SAD_BIRTHDAY}">День рождения</a>',"",SAD_BIRTHDAY),
        ]:
            self.assertIsNone(run({**pages,page:pages[page].replace(before,after)})[remove])


class NiyamaFirstDelivery(unittest.TestCase):
    def test_delivery_needs_active_detail_and_matching_official_conditions(self):
        from datetime import datetime, timezone
        from monitor import TextOnly
        from restaurant_savings import collect, NIYAMA_FIRST, NIYAMA_PROMOS, NIYAMA_PICKUP
        detail=("Скидка 20% на ваш первый заказ в мобильном приложении по промокоду SMART20! "
                "Введите в корзине промокод SMART20 "
                "Акция не суммируется между собой, а также с другими скидками и спецпредложениями. "
                "Распространяется только на первый заказ из мобильного приложения! Применить промокод")
        pages={NIYAMA_FIRST:detail, NIYAMA_PROMOS:f'<a href="{NIYAMA_FIRST}">20% на первый заказ через мобильное приложение!</a>',
               NIYAMA_PICKUP:"20% скидка на заказы доставки по промокоду SMART20"}
        def run(pages):
            out=collect({},lambda u:(u in pages,2),lambda u,d:(pages[u].encode(),"text/html","utf-8"),
                        TextOnly,datetime(2026,12,21,15,tzinfo=timezone.utc))
            return next(x for x in out["entries"] if x["url"]==NIYAMA_FIRST)
        self.assertEqual(run(pages)["facts"],[dict(type="niyama-first",mode="delivery",percent=20,code="SMART20")])
        for url,change in ((NIYAMA_PICKUP,"15% скидка на заказы доставки по промокоду SMART20"),
                           (NIYAMA_FIRST,detail.replace("Введите в корзине промокод SMART20","Введите в корзине промокод SMART10")),
                           (NIYAMA_PROMOS,"<p>Новых предложений нет</p>")):
            self.assertNotIn("facts",run({**pages,url:change}))


if __name__=="__main__":
    unittest.main()
