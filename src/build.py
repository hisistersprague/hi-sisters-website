# -*- coding: utf-8 -*-
"""Генератор сайта Hi Sisters.

Один проход: content/*.json → site/<язык>/<город>/<раздел>/index.html
Никаких слоёв патчей: весь текст приходит из content/, вся разметка — отсюда.
Страницу рисует генератор, а не яваскрипт: текст виден сразу.

Структура сайта (шесть разделов в шапке):
  /<lang>/<city>/            главная — коротко и с записью
  /<lang>/<city>/services/   все услуги и прайс
  /<lang>/<city>/training/   обучение специалистов
  /<lang>/<city>/cosmetics/  косметика для дома
  /<lang>/<city>/about/      о клинике, принципы, команда
  /<lang>/<city>/contacts/   обе студии
  /<lang>/<city>/<service>/  отдельная услуга
"""
import unicodedata
import json, io, os, html, shutil, hashlib, re
from urllib.parse import quote

ROOT = os.path.dirname(os.path.abspath(__file__))
C = os.path.join(ROOT, 'content')
OUT = os.path.join(ROOT, 'site')

L = lambda f: json.load(io.open(os.path.join(C, f), encoding='utf-8'))
ui, prices, services = L('ui.json'), L('prices.json'), L('services.json')
studios, reviews, team = L('studios.json'), L('reviews.json'), L('team.json')
courses, cosm = L('courses.json'), L('cosmetics.json')
equip = L('equipment.json')
compare = L('compare.json')
results = L('results.json')
advant = L('advantages.json')
svcblocks = L('service-blocks.json')
articles = L('articles.json')
shop_names = L('shop-names.json').get('names', {})
VOL_UNITS = {'uk': {' г': ' г', ' капс.': ' капс.'},
             'cs': {' г': ' g', ' капс.': ' kapslí'},
             'en': {' г': ' g', ' капс.': ' caps'},
             'es': {' г': ' g', ' капс.': ' cáps.'}}
shop_items = L('shop.json')
# «pro»: товар для работы кабинета, пробник или подарок — на витрину не идёт
shop_items = [it for it in shop_items if not it.get('pro')]
# DMK в договоре с поставщиком запрещает публиковать цены домашних препаратов
# и продавать их через сайт: показываем товар, но зовём на консультацию
PRICE_HIDDEN_BRANDS = {'dmk'}
top_cfg = L('top.json')


def _is_top(it):
    """Хиты продаж: сколько продано за год по СРМ, плюс правила по брендам."""
    b = (it.get('brand') or '').lower()
    nm = re.sub(r'[^a-z0-9а-яё]', '', it['name'].lower())
    for r in top_cfg.get('names', []):
        if b == r['brand'].lower() and nm == re.sub(r'[^a-z0-9а-яё]', '', r['name'].lower()):
            return r.get('sold', 1)
    for r in top_cfg.get('rules', []):
        if b == r['brand'].lower() and it.get('cat') in r['cat'] and it.get('stock') != 'pre':
            return 1
    return 0
# каталог поставщиков: всё идёт как «под заказ», цены из СРМ имеют приоритет
def _key(it):
    brand = (it.get('brand') or '').lower().split()
    b = re.sub(r'[^a-z0-9]', '', brand[0] if brand else '')
    # в СРМ название идёт с приставкой бренда, в каталоге — без неё
    name = re.sub(r'[^a-z0-9]', '', it['name'].lower())
    if b and name.startswith(b):
        name = name[len(b):]
    vol = re.sub(r'[^a-z0-9]', '', (it.get('volume') or '').lower())
    vol = vol.replace('г', 'g').replace('мл', 'ml')
    return (b, name, vol)


_have = {_key(it) for it in shop_items}
shop_catalog, _extra = [], {}
for it in L('shop-catalog.json'):
    if it.get('pro'):                         # не для продажи: кабинет, пробник, подарок
        continue
    it = dict(it, brand='DSD' if it['brand'] == 'DSD de Luxe' else it['brand'])
    k = _key(it)
    if it.pop('dupe', False) or k in _have:   # товар уже в СРМ: там цена и наличие,
        _extra.setdefault(k, it)              # из каталога берём только состав и фото
        continue
    _have.add(k)
    shop_catalog.append(it)
# состав и фото из каталога поставщика переносим на карточки СРМ
shop_items = [dict(it, **{f: _extra[_key(it)][f]
                          for f in ('ing', 'img')
                          if _extra.get(_key(it), {}).get(f) and not it.get(f)})
              for it in shop_items]
shop_items = [dict(it, priceHidden=True)
              if it.get('brand', '').lower() in PRICE_HIDDEN_BRANDS else it
              for it in shop_items + shop_catalog]
shop_items = [dict(it, top=_is_top(it)) if _is_top(it) else it for it in shop_items]
# Сортировка витрины «сначала дешевле» работала по атрибуту data-price, куда
# уходила настоящая цена — в том числе у брендов, чью цену публиковать нельзя.
# В разметке и в тексте карточки её не было, а в коде страницы она лежала.
# Вместо цены кладём её порядковый номер: порядок тот же, числа нет.
_prank = {id(it): n for n, it in
          enumerate(sorted(shop_items, key=lambda x: x.get('price') or 0), 1)}
shop_items = [dict(it, prank=_prank[id(it)]) for it in shop_items]
zones = L('zones.json')
promo = L('promo.json')
gift = L('gift.json')
journal = L('journal.json')
terms = L('terms.json')
privacy = L('privacy.json')
svc_reviews = L('service-reviews.json')
procs = L('procedures.json')
PROC_UI, PROC_SUBS, PROC_ITEMS = procs['ui'], procs['subs'], procs['items']
# строка прайса → процедура, чтобы название в прайсе стало ссылкой
PROC_BY_ROW = {}
for _it in PROC_ITEMS:
    for _r in _it['rows']:
        PROC_BY_ROW[(_it['group'], _r)] = _it

LANGS = ['ru', 'uk', 'cs', 'en', 'es']
CITIES = ['prague', 'valencia']
e = lambda s: html.escape(s if isinstance(s, str) else ('' if s is None else str(s)), quote=True)


def pick(block, lang, fallback='ru'):
    """Значение блока на нужном языке, иначе на запасном."""
    if not isinstance(block, dict):
        return block
    return block.get(lang) or block.get(fallback) or {}


# ──────────────────────────── разделы и навигация ────────────────────────────
NAV_ORDER = ['home', 'services', 'training', 'cosmetics', 'about', 'contacts']
REL = {'home': '', 'services': 'services/', 'training': 'training/',
       'cosmetics': 'cosmetics/', 'about': 'about/', 'contacts': 'contacts/',
       'booking': 'booking/',
       'faq': 'faq/', 'prices': 'prices/',
       'compare': 'laser-or-electro/',
       'package': 'package/',
       'gift': 'gift/',
       'cart': 'cosmetics/cart/',
       'terms': 'cosmetics/terms/',
       'privacy': 'privacy/',
       'journal': 'journal/'}
NAV_EXTRA = {   # чего нет в старом ui.nav
 'prices': {'ru': 'Цены', 'uk': 'Ціни', 'cs': 'Ceník', 'en': 'Prices', 'es': 'Precios'},
 'cosmetics': {'ru': 'Косметика', 'uk': 'Косметика', 'cs': 'Kosmetika',
               'en': 'Cosmetics', 'es': 'Cosmética'},
 'faq': {'ru': 'Вопросы и ответы', 'uk': 'Запитання та відповіді',
         'cs': 'Otázky a odpovědi', 'en': 'Questions and answers',
         'es': 'Preguntas y respuestas'},
 'gift': {l: gift['ui'][l]['nav'] for l in LANGS},
 'journal': {l: journal['ui'][l]['nav'] for l in LANGS},
 'package': {'ru': 'Собрать пакет', 'uk': 'Зібрати пакет',
             'cs': 'Sestavit balíček', 'en': 'Build a package',
             'es': 'Arma tu paquete'},
}


def jr_arts(city):
    """Статьи, доступные городу. Порядок — как в файле, сверху свежие."""
    return [a for a in journal['articles'] if city in (a.get('cities') or [])]


def jr_text(art, lang):
    return art.get(lang) or art.get('ru')


def jr_card(art, lang, city):
    """Карточка статьи в списке."""
    a = jr_text(art, lang)
    u = journal['ui'][lang]
    return ('<a class="jr-card" href="/%s/%s/%s%s/">'
            '<h3>%s</h3><p>%s</p><span class="jr-more">%s</span></a>'
            % (lang, city, REL['journal'], art['slug'],
               e(a['title']), e(a['lead'][:160].rsplit(' ', 1)[0] + '…'),
               e(u['readMore'])))


def svc_on(key, city, lang):
    """Есть ли у города раздел услуги на этом языке."""
    s = services.get(key) or {}
    return bool(city in (s.get('cities') or []) and (s.get('page') or {}).get(lang))


def proc_on(key, slug, city, lang):
    """Страница процедуры, если она реально строится для города и языка."""
    if not svc_on(key, city, lang):
        return None
    for it in proc_list(key, city, lang):
        if it['slug'] == slug and (it.get('title') or {}).get(lang):
            return it
    return None


def jr_links(art, lang, city):
    """Куда статья уводит: разделы и процедуры, о которых она говорит.
    Чего в этом городе нет — молча пропускаем, битых ссылок быть не должно."""
    out = []
    for ref in (art.get('links') or []):
        if '/' in ref:
            k, sl = ref.split('/', 1)
            it = proc_on(k, sl, city, lang)
            if it:
                out.append(('/%s/%s/%s' % (lang, city, proc_rel(it)), it['title'][lang]))
        elif svc_on(ref, city, lang):
            card = services[ref]['card'].get(lang) or services[ref]['card']['ru']
            out.append(('/%s/%s/%s/' % (lang, city, ref), card['title']))
    return out


# Обратная сторона той же карты: какие статьи ведут на эту процедуру.
JR_BY_REF = {}
for _a in journal['articles']:
    for _r in (_a.get('links') or []):
        JR_BY_REF.setdefault(_r, []).append(_a)


def build_journal(lang, city):
    """Список статей."""
    arts = jr_arts(city)
    if not arts:
        return None
    u = journal['ui'][lang]
    cards = ''.join(jr_card(a, lang, city) for a in arts)
    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <h1>{e(u['h1'])}</h1>
  <p class="lead">{e(u['lead'])}</p>
</div></section>

<section class="alt"><div class="wrap">
  <div class="jr-grid">{cards}</div>
</div></section>
"""
    return doc(lang, city, REL['journal'], 'services',
               u['seoTitle'], u['seoDesc'], main,
               crumb=[(u['h1'], REL['journal'])])


def build_article(lang, city, art):
    """Отдельная статья: разъяснение, без продажи."""
    a = jr_text(art, lang)
    u = journal['ui'][lang]
    secs = ''.join(
        '<section class="jr-sec"><h2>%s</h2>%s</section>'
        % (e(s['h']), ''.join('<p>%s</p>' % e(p) for p in s['p']))
        for s in a['sections'])
    qa = a.get('faq') or []
    faq = ''
    if qa:
        faq = ('<section class="jr-sec jr-faq"><h2>%s</h2>%s</section>'
               % (e(NAV_EXTRA['faq'][lang]),
                  ''.join('<div class="jr-q"><h3>%s</h3><p>%s</p></div>'
                          % (e(x['q']), e(x['a'])) for x in qa)))
    # Дочитал — и дальше идти некуда: до этого в тексте статьи не было ни одной
    # ссылки на услуги и на запись. Поэтому в конце даём дорожку к тому, о чём
    # статья говорила, и кнопку записи. Без новых обещаний: только названия
    # разделов и процедур, как они названы на своих страницах.
    nxt = jr_links(art, lang, city)
    tail = ''
    if nxt:
        tail = ('<section class="jr-sec jr-next"><h2>%s</h2>'
                '<div class="more-list">%s</div>'
                '<p class="jr-book"><a class="btn btn-gold" href="%s" data-book>%s</a></p>'
                '</section>'
                % (e(u['next']),
                   ''.join('<a href="%s">%s</a>' % (h, e(t)) for h, t in nxt),
                   book_href(lang, city), e(HERO[lang]['cta'])))
    tail += ('<p class="jr-back"><a href="/%s/%s/%s">%s</a></p>'
             % (lang, city, REL['journal'], e(u['back'])))
    # Перелинковка статей между собой: каждая следующая подхватывает три
    # соседние по кругу, поэтому у всех появляются входящие ссылки, а не
    # только у верхней в списке.
    _all = jr_arts(city)
    _i = next((n for n, x in enumerate(_all) if x['slug'] == art['slug']), 0)
    _sibs = (_all[_i + 1:] + _all[:_i])[:3]
    if _sibs:
        tail = ('<div class="more-list">%s</div>' % ''.join(
            '<a href="/%s/%s/%s%s/">%s</a>'
            % (lang, city, REL['journal'], x['slug'], e(jr_text(x, lang)['title']))
            for x in _sibs)) + tail
    main = f"""
<article class="jr"><div class="wrap wrap-narrow">
  <h1>{e(a['title'])}</h1>
  <p class="jr-lead">{e(a['lead'])}</p>
  <p class="jr-date">{e(UPDATED[lang])} {e(fmt_date(art['date'], lang))}</p>
  {secs}
  {faq}
  {tail}
</div></article>
"""
    sch = jld({
        '@context': 'https://schema.org', '@type': 'Article',
        'headline': a['title'],
        'description': a['seoDesc'],
        'inLanguage': lang,
        'datePublished': art['date'],
        'dateModified': art['date'],
        'mainEntityOfPage': '%s/%s/%s/%s%s/' % (BASE, lang, city, REL['journal'], art['slug']),
        'author': {'@type': 'Organization', 'name': 'Hi Sisters Clinic',
                   'url': '%s/%s/%s/' % (BASE, lang, city)},
        'publisher': {'@type': 'Organization', 'name': 'Hi Sisters Clinic',
                      'url': BASE},
    }) + faq_schema(qa)
    # Статья может жить не во всех городах: косметология есть только в Праге.
    # Тогда переключатель города ведёт не на несуществующую статью, а на
    # журнал другого города — иначе получаем битую ссылку на каждом языке.
    _oc = 'valencia' if city == 'prague' else 'prague'
    _or = (REL['journal'] + art['slug'] + '/') if _oc in (art.get('cities') or []) \
        else (REL['journal'] if jr_arts(_oc) else '')
    return doc(lang, city, REL['journal'] + art['slug'] + '/', 'services',
               a['seoTitle'], a['seoDesc'], main, schema=sch, other_rel=_or,
               crumb=[(u['h1'], REL['journal']), (a['title'], REL['journal'] + art['slug'] + '/')])


def gift_on(city):
    """Сертификат живёт не везде: города перечислены в gift.json."""
    return bool(gift.get('active')) and city in (gift.get('cities') or [])


def nav_order(city):
    """Пункт «Сертификат» появляется только там, где он действует."""
    if not gift_on(city):
        return NAV_ORDER
    i = NAV_ORDER.index('cosmetics') + 1
    return NAV_ORDER[:i] + ['gift'] + NAV_ORDER[i:]


def nav_label(key, lang):
    if key in NAV_EXTRA:
        return NAV_EXTRA[key][lang]
    return pick(ui['nav'], lang).get(key) or key



# ───────────────────────────── онлайн-запись ─────────────────────────────
# Запись должна происходить на hi-sisters.clinic, а не уводить на чужой домен.
# Обе системы проверены на встраивание 17.11.2026: iframe не блокируют.
DIKIDI_LOCALE = {'ru': 'ru', 'uk': 'ru', 'cs': 'en', 'en': 'en', 'es': 'es'}
BOOKPAGE = {
 'ru': {'h1': 'Онлайн-запись', 'lead': 'Выберите услугу, специалистку и время — прямо здесь, без перехода на другие сайты.',
        'fallback': 'Если форма не открылась, позвоните или напишите в Instagram — запишем вручную.',
        'newtab': 'Открыть форму в новом окне', 'frame': 'Форма онлайн-записи'},
 'uk': {'h1': 'Онлайн-запис', 'lead': 'Оберіть послугу, спеціалістку та час — просто тут, без переходу на інші сайти.',
        'fallback': 'Якщо форма не відкрилася, зателефонуйте або напишіть в Instagram — запишемо вручну.',
        'newtab': 'Відкрити форму в новому вікні', 'frame': 'Форма онлайн-запису'},
 'cs': {'h1': 'Online rezervace', 'lead': 'Vyberte službu, specialistku a termín — přímo tady, bez přesměrování jinam.',
        'fallback': 'Pokud se formulář nenačte, zavolejte nebo napište na Instagram — objednáme vás ručně.',
        'newtab': 'Otevřít formulář v novém okně', 'frame': 'Formulář online rezervace'},
 'en': {'h1': 'Online booking', 'lead': 'Pick a service, a specialist and a time — right here, with no redirects.',
        'fallback': 'If the form does not load, call us or write on Instagram and we will book you in.',
        'newtab': 'Open the form in a new window', 'frame': 'Online booking form'},
 'es': {'h1': 'Reserva online', 'lead': 'Elige el servicio, la especialista y la hora — aquí mismo, sin salir de la web.',
        'fallback': 'Si el formulario no carga, llámanos o escríbenos por Instagram y te damos cita.',
        'newtab': 'Abrir el formulario en una ventana nueva', 'frame': 'Formulario de reserva online'},
}


# CleverBox открывает саму форму, минуя свою заставку, если в адресе
# пустой третий сегмент пути и параметры cdn + open (найдено в его tags.js).
CBOX_DIRECT = 'https://cbox.mobi/go/?cdn=hi-sisters&open=1'
UTM = '&utm_source=website&utm_medium=site&utm_content=online_booking'


# Форма CleverBox говорит на одном языке — чешском: параметра языка у неё нет
# (проверено на lang/locale/l/language/hl). Пока это так, гостя на другом языке
# честнее предупредить и сразу дать канал, где ответят на его языке.
BOOK_LANGNOTE = {
 'ru': 'Сама форма — на чешском: так настроена программа клиники. Если удобнее по-русски, напишите в WhatsApp — запишем вручную.',
 'uk': 'Сама форма — чеською: так налаштована програма клініки. Якщо зручніше українською, напишіть у WhatsApp — запишемо вручну.',
 'en': 'The form itself is in Czech — that is how the clinic system is set up. If you prefer English, message us on WhatsApp and we will book you in.',
 'es': 'El formulario está en checo: así está configurado el sistema de la clínica. Si prefieres español, escríbenos por WhatsApp y te damos cita.',
}


def widget_url(city, lang):
    """Адрес формы записи. DiKiDi умеет язык в пути, CleverBox — нет."""
    if city == 'valencia':
        return 'https://dikidi.app/%s/1743011' % DIKIDI_LOCALE[lang]
    return CBOX_DIRECT + UTM


def book_href(lang, city):
    """Все кнопки «Записаться» ведут на свою страницу, а не на чужой домен."""
    return '/%s/%s/%s' % (lang, city, REL['booking'])




# Начало слогана выделяем золотом — остальное остаётся белым.
SLOGAN_GOLD = {'ru': 'Гладкая и здоровая кожа', 'uk': 'Гладенька і здорова шкіра', 'cs': 'Hladká a zdravá pleť', 'en': 'Smooth, healthy skin', 'es': 'Una piel suave y sana'}


def slogan_html(lang):
    full = HERO[lang]['h1']
    head_ = SLOGAN_GOLD[lang]
    if full.startswith(head_):
        return '<span class="g">%s</span>%s' % (e(head_), e(full[len(head_):]))
    return e(full)


# Город в предложном падеже — для заголовков «… в Праге».
# Прага — клиника, Валенсия — студия: так их называет владелица, так они
# подписаны в Google и в реестрах. Слово зависит от ГОРОДА страницы, не от языка.
VENUE_WORD = {
 'prague':   {'ru': 'Клиника', 'uk': 'Клініка', 'cs': 'Klinika',
              'en': 'Clinic', 'es': 'Clínica'},
 'valencia': {'ru': 'Студия', 'uk': 'Студія', 'cs': 'Studio',
              'en': 'Studio', 'es': 'Estudio'},
}

IN_CITY = {
 'prague':   {'ru':'в Праге','uk':'у Празі','cs':'v Praze','en':'in Prague','es':'en Praga'},
 'valencia': {'ru':'в Валенсии','uk':'у Валенсії','cs':'ve Valencii','en':'in Valencia','es':'en Valencia'},
}
# Главный заголовок главной: то, что реально набирают в поиске.
H1_SEO = {
 'prague': {
  'ru':'Лазерная эпиляция и косметология в Праге',
  'uk':'Лазерна епіляція та косметологія у Празі',
  'cs':'Laserová epilace a kosmetologie v Praze',
  'en':'Laser hair removal and skincare in Prague',
  'es':'Depilación láser y cosmetología en Praga'},
 'valencia': {
  'ru':'Лазерная и электроэпиляция в Валенсии',
  'uk':'Лазерна та електроепіляція у Валенсії',
  'cs':'Laserová epilace a elektroepilace ve Valencii',
  'en':'Laser hair removal and electrolysis in Valencia',
  'es':'Depilación láser y eléctrica en Valencia'},
}


# ────────────────────────── тексты первого экрана ──────────────────────────
HERO = {
 'ru': {'kicker':'Эпиляция и косметология', 'h1':'Гладкая и здоровая кожа — не временный эффект, а результат, на который можно положиться',
        'lead':'Волосы уходят за курс и не возвращаются. Уход за лицом подбираем по состоянию кожи, а не по прайсу.',
        'cta':'Записаться','cta2':'Услуги и цены','free':'Первая консультация бесплатно'},
 'uk': {'kicker':'Епіляція та косметологія', 'h1':'Гладенька і здорова шкіра — не тимчасовий ефект, а результат, на який можна покластися',
        'lead':'Волосся йде за курс і не повертається. Догляд за обличчям добираємо за станом шкіри, а не за прайсом.',
        'cta':'Записатися','cta2':'Послуги та ціни','free':'Перша консультація безкоштовна'},
 'cs': {'kicker':'Epilace a kosmetologie', 'h1':'Hladká a zdravá pleť není dočasný efekt, ale výsledek, na který se dá spolehnout',
        'lead':'Chloupky zmizí během kúry a nevrátí se. Péči o pleť volíme podle jejího stavu, ne podle ceníku.',
        'cta':'Objednat se','cta2':'Služby a ceník','free':'První konzultace zdarma'},
 'en': {'kicker':'Hair removal & skincare', 'h1':'Smooth, healthy skin is not a temporary effect — it is a result you can rely on',
        'lead':'The hair is gone within one course and does not come back. Facial care is chosen for your skin, not from a price list.',
        'cta':'Book now','cta2':'Services & prices','free':'First consultation free'},
 'es': {'kicker':'Depilación y cosmetología', 'h1':'Una piel suave y sana no es un efecto pasajero, sino un resultado en el que puedes confiar',
        'lead':'El vello desaparece en un curso y no vuelve. El cuidado facial se elige según tu piel, no según la tarifa.',
        'cta':'Reservar','cta2':'Servicios y precios','free':'Primera consulta gratuita'},
}
# Какие направления показывать и из какой группы брать «от» — зависит от города
DIR_GROUPS = {
 'prague':   [('epil', 'laserWomen'), ('cosm', 'cosmetologyItems')],
 'valencia': [('epil', 'laserWomenEs'), ('electro', 'electroEs')],
}
DIR_TEXT = {
 'ru': {'epil':('Эпиляция','Лазерная эпиляция и электроэпиляция'),
        'cosm':('Косметология','Эстетическая и инъекционная косметология, лечение акне'),
        'electro':('Электроэпиляция','Любой волос, включая светлый и седой')},
 'uk': {'epil':('Епіляція','Лазерна епіляція та електроепіляція'),
        'cosm':('Косметологія','Естетична та ін’єкційна косметологія, лікування акне'),
        'electro':('Електроепіляція','Будь-яке волосся, зокрема світле та сиве')},
 'cs': {'epil':('Epilace','Laserová epilace a elektroepilace'),
        'cosm':('Kosmetologie','Estetická kosmetologie a léčba akné'),
        'electro':('Elektroepilace','Jakýkoli chloupek, i světlý a šedivý')},
 'en': {'epil':('Hair removal','Laser hair removal and electrolysis'),
        'cosm':('Skincare','Aesthetic and injectable skincare, acne treatment'),
        'electro':('Electrolysis','Any hair, including light and grey')},
 'es': {'epil':('Depilación','Depilación láser y electrólisis'),
        'cosm':('Cosmetología','Cosmetología estética e inyectable, tratamiento del acné'),
        'electro':('Electrólisis','Cualquier vello, incluso claro y canoso')},
}

PROOF = {
 'ru': {'reviews': 'отзыва в Google', 'clients': 'довольных клиентов', 'years': 'лет в эпиляции'},
 'uk': {'reviews': 'відгуки в Google', 'clients': 'задоволених клієнток', 'years': 'років в епіляції'},
 'cs': {'reviews': 'recenzí na Google', 'clients': 'spokojených klientek', 'years': 'let v epilaci'},
 'en': {'reviews': 'Google reviews', 'clients': 'happy clients', 'years': 'years in epilation'},
 'es': {'reviews': 'reseñas en Google', 'clients': 'clientas satisfechas', 'years': 'años en depilación'},
}

SECTIONS = {
 'ru': {'prices': 'Цены', 'pricesNote': 'Частые зоны. Полный прайс — на консультации.',
        'revs': 'Что говорят клиентки', 'revsLink': 'Все отзывы в Google',
        'contacts': 'Где мы находимся', 'services': 'Что мы делаем',
        'why': 'Почему к нам возвращаются', 'team': 'Наша команда',
        'allPrices': 'Полный прайс', 'other': 'Другие услуги'},
 'uk': {'prices': 'Ціни', 'pricesNote': 'Часті зони. Повний прайс — на консультації.',
        'revs': 'Що кажуть клієнтки', 'revsLink': 'Усі відгуки в Google',
        'contacts': 'Де ми знаходимось', 'services': 'Що ми робимо',
        'why': 'Чому до нас повертаються', 'team': 'Наша команда',
        'allPrices': 'Повний прайс', 'other': 'Інші послуги'},
 'cs': {'prices': 'Ceník', 'pricesNote': 'Nejčastější zóny. Celý ceník na konzultaci.',
        'revs': 'Co říkají klientky', 'revsLink': 'Všechny recenze na Google',
        'contacts': 'Kde nás najdete', 'services': 'Co děláme',
        'why': 'Proč se k nám klientky vracejí', 'team': 'Náš tým',
        'allPrices': 'Celý ceník', 'other': 'Další služby'},
 'en': {'prices': 'Prices', 'pricesNote': 'Most requested areas. Full price list at the consultation.',
        'revs': 'What clients say', 'revsLink': 'All reviews on Google',
        'contacts': 'Where to find us', 'services': 'What we do',
        'why': 'Why clients come back', 'team': 'Our team',
        'allPrices': 'Full price list', 'other': 'Other services'},
 'es': {'prices': 'Precios', 'pricesNote': 'Zonas más habituales. Precio completo en la consulta.',
        'revs': 'Lo que dicen las clientas', 'revsLink': 'Todas las reseñas en Google',
        'contacts': 'Dónde estamos', 'services': 'Qué hacemos',
        'why': 'Por qué nuestras clientas vuelven', 'team': 'Nuestro equipo',
        'allPrices': 'Precio completo', 'other': 'Otros servicios'},
}

# Блок записи в конце каждой страницы. Без выдуманной спешки — только то, что правда.
CTABAND = {
 'ru': {'h':'Запишитесь сегодня',
        'p':'Первая консультация бесплатная: до начала курса вы знаете число сеансов, стоимость и результат.',
        'p2':'На консультации смотрим кожу и волос, считаем курс под ваши параметры и называем точную сумму — до того, как вы что-то оплатите.',
        'cta':'Записаться на бесплатную консультацию'},
 'uk': {'h':'Запишіться сьогодні',
        'p':'Перша консультація безкоштовна: до початку курсу ви знаєте кількість сеансів, вартість і результат.',
        'p2':'На консультації дивимося шкіру й волосся, рахуємо курс під ваші параметри й називаємо точну суму — до того, як ви щось сплатите.',
        'cta':'Записатися на безкоштовну консультацію'},
 'cs': {'h':'Objednejte se dnes',
        'p':'První konzultace je zdarma: ještě před kúrou víte počet sezení, cenu i výsledek.',
        'p2':'Na konzultaci se podíváme na pleť i chloupky, spočítáme kúru podle vašich parametrů a řekneme přesnou částku — dřív, než cokoli zaplatíte.',
        'cta':'Objednat se na konzultaci zdarma'},
 'en': {'h':'Book your visit today',
        'p':'The first consultation is free: before the course starts you know the number of sessions, the price and the result.',
        'p2':'At the consultation we look at your skin and hair, work out the course for your parameters and name the exact figure — before you pay for anything.',
        'cta':'Book a free consultation'},
 'es': {'h':'Reserva hoy mismo',
        'p':'La primera consulta es gratuita: antes de empezar sabes cuántas sesiones, cuánto cuesta y qué resultado tendrás.',
        'p2':'En la consulta valoramos tu piel y tu vello, calculamos el tratamiento según tus parámetros y te damos la cifra exacta, antes de que pagues nada.',
        'cta':'Reservar consulta gratuita'},
}

# Подсказка переключателя называет ТУ точку, куда ведёт ссылка.
OTHER_CITY = {
 'prague': {
  'ru':'Перейти в клинику в Праге', 'uk':'Перейти до клініки у Празі',
  'cs':'Přejít na kliniku v Praze', 'en':'Go to our Prague clinic',
  'es':'Ir a la clínica de Praga'},
 'valencia': {
  'ru':'Перейти в студию в Валенсии', 'uk':'Перейти до студії у Валенсії',
  'cs':'Přejít na studio ve Valencii', 'en':'Go to our Valencia studio',
  'es':'Ir al estudio de Valencia'},
}
# В подвале перечислены обе точки сразу — одним словом их не назвать.
FOOT = {'ru':'Наши адреса','uk':'Наші адреси','cs':'Naše adresy','en':'Where we are','es':'Dónde estamos'}
MORE_LABEL = {'ru':'Подробнее','uk':'Детальніше','cs':'Více','en':'Details','es':'Más info'}
BACK = {'ru':'На главную','uk':'На головну','cs':'Zpět na hlavní','en':'Back to home','es':'Volver al inicio'}
UP_LABEL = {'ru':'Наверх','uk':'Нагору','cs':'Nahoru','en':'Back to top','es':'Arriba'}
# Подпись в переключателе — код языка, а не страны: чешский это CS (ISO 639-1),
# как в адресах /cs/ и в hreflang. Подсказка при наведении называет язык словом.
LANGNAME = {'ru': 'RU', 'uk': 'UA', 'cs': 'CS', 'en': 'EN', 'es': 'ES'}
LANGFULL = {'ru': 'Русский', 'uk': 'Українська', 'cs': 'Čeština',
            'en': 'English', 'es': 'Español'}

KICKER = {
 'prague':   {'ru':'Эпиляция и косметология','uk':'Епіляція та косметологія','cs':'Epilace a kosmetologie',
              'en':'Hair removal & skincare','es':'Depilación y cosmetología'},
 'valencia': {'ru':'Лазерная и электроэпиляция','uk':'Лазерна та електроепіляція','cs':'Laserová a elektroepilace',
              'en':'Laser & electrolysis','es':'Depilación láser y eléctrica'},
}

# Заголовок и описание главной страницы города для выдачи Google.
#
# Search Console, 28 дней: на `/` и `/cs/prague/` приходится 2113 показов из 3256,
# средняя позиция 3,3–3,7 — и CTR 1,6–2%. Люди ищут «laserová epilace praha»,
# «laserová epilace podpaží», «trvalé odstranění chloupků», а в выдаче видят
# «Epilace a kosmetologie Praha»: запрос в заголовке не повторяется, подсветки нет,
# и по нам не кликают. Поэтому заголовок главной собран из тех слов, которые
# реально набирают, а в описании — зоны, цена и бесплатная консультация.
HOME_SEO = {
 'prague': {
  'ru': ('Лазерная эпиляция в Праге — курс и цены от 550 Kč',
         'Подмышки, ноги, руки, бикини — курс 6–10 сеансов, без поддерживающих. '
         'Лицо у женщин — только электроэпиляция. От 550 Kč за зону. Прага 8-Либень.'),
  'uk': ('Лазерна епіляція у Празі — курс і ціни від 550 Kč',
         'Пахви, ноги, руки, бікіні — курс 6–10 сеансів, без підтримувальних. '
         'Обличчя в жінок — лише електроепіляція. Від 550 Kč за зону. Прага 8-Лібень.'),
  'cs': ('Laserová epilace Praha — kúra 6–10 sezení, od 550 Kč',
         'Podpaží, nohy, ruce i bikini — kúra 6–10 sezení a žádná udržovací sezení. '
         'Obličej u žen jen elektroepilací. Zóna od 550 Kč. Praha 8-Libeň.'),
  'en': ('Laser hair removal Prague — course and prices from 550 Kč',
         'Armpits, legs, arms and bikini — a course of 6–10 sessions, no top-ups after it. '
         'A woman’s face only by electrolysis. From 550 Kč per area. Prague 8-Libeň.'),
  'es': ('Depilación láser en Praga — pauta y precios desde 550 Kč',
         'Axilas, piernas, brazos y bikini: pauta de 6–10 sesiones, sin mantenimiento. '
         'La cara de la mujer, solo con electrólisis. Desde 550 Kč por zona. Praga 8.'),
 },
 'valencia': {
  'ru': ('Лазерная эпиляция и электроэпиляция в Валенсии',
         'Подмышки, ноги, руки, бикини — лазер от 20 € за зону. Лицо у женщин — '
         'только электроэпиляция, от 45 € за 30 минут. Валенсия, Pere Aleixandre, 34.'),
  'uk': ('Лазерна епіляція та електроепіляція у Валенсії',
         'Пахви, ноги, руки, бікіні — лазер від 20 € за зону. Обличчя в жінок — '
         'лише електроепіляція, від 45 € за 30 хвилин. Валенсія, Pere Aleixandre, 34.'),
  'cs': ('Laserová epilace a elektroepilace ve Valencii',
         'Podpaží, nohy, ruce i bikini — laser od 20 € za zónu. Obličej u žen jen '
         'elektroepilací, od 45 € za 30 minut. Valencie, Carrer de Pere Aleixandre, 34.'),
  'en': ('Laser hair removal and electrolysis in Valencia',
         'Armpits, legs, arms and bikini — laser from €20 per area. A woman’s face only '
         'by electrolysis, from €45 per 30 minutes. Valencia, Pere Aleixandre, 34.'),
  'es': ('Depilación láser y electrólisis en Valencia — precios',
         'Axilas, piernas, brazos y bikini: láser desde 20 € por zona. La cara de la mujer, '
         'solo con electrólisis, desde 45 € por 30 min. Valencia, Pere Aleixandre, 34.'),
 },
}
PRICE_SOURCE = {'prague': 'laserWomen', 'valencia': 'laserWomenEs'}
SERVICE_GROUP = {
 'prague': {'laser':'laserWomen','electro':'electroPackages','cosmetology':'cosmetologyItems',
            # у инъекций прайса на сайте нет — ни таблицы, ни «от … Kč» в карточке
            'massage':'faceMassageSessions','microcurrent':'microcurrentSessions',
            'trichology':'trichologyItems'},
 'valencia': {'laser':'laserWomenEs','electro':'electroEs'},
}
# Полный прайс города: заголовок группы берётся из DIR_TEXT либо из PGROUP
# что показываем на странице услуги дополнительными таблицами
SERVICE_EXTRA = {'cosmetology': ['faceMassageSessions', 'microcurrentSessions']}

PGROUPS = {
 'prague': ['laserWomen','laserMen','complexes','electroPackages','intimateWhitening',
            'cosmetologyItems','injections','faceMassageSessions','microcurrentSessions',
            'menFaceItems','menFacePackages','trichologyItems','botox','homeCare'],
 'valencia': ['laserWomenEs','laserMenEs','laserPackagesEs','electroEs','electroExtrasEs',
              'intimatePeelingEs','homeCareEs'],
}
# Инъекции по-чешски не публикуем — такой договорённости держимся во всём прайсе
LANG_SKIP = {'cs': {'injections', 'botox'},
             'en': {'injections', 'botox'},
             'es': {'injections', 'botox'}}

# Цены на инъекции не публикуем ни на одном языке, включая русский и украинский:
# про сами услуги на странице рассказываем, но без сумм и без названий препаратов.
# Данные в prices.json остаются — они нужны для сверки с CRM, просто не выводятся.
PRICE_HIDDEN = {'injections', 'botox'}


def pgroups(city, lang):
    skip = LANG_SKIP.get(lang, set()) | PRICE_HIDDEN
    return [g for g in PGROUPS[city] if g not in skip]
PGROUP_TITLE = {
 'intimateWhitening': {'ru':'Отбеливание интимных зон','uk':'Відбілювання інтимних зон','cs':'Bělení intimních partií','en':'Intimate area whitening','es':'Blanqueamiento íntimo'},
 'intimatePeelingEs': {'ru':'Интимный пилинг','uk':'Інтимний пілінг','cs':'Intimní peeling','en':'Intimate peel','es':'Peeling íntimo'},
 'botox': {'ru':'Ботулинотерапия','uk':'Ботулінотерапія','cs':'—','en':'—','es':'—'},
 'injections': {'ru':'Инъекционная косметология','uk':'Ін’єкційна косметологія','cs':'—','en':'Injectables','es':'Cosmetología inyectable'},
 'laserWomen': {'ru':'Лазерная эпиляция · женщины','uk':'Лазерна епіляція · жінки','cs':'Laserová epilace · ženy','en':'Laser hair removal · women','es':'Depilación láser · mujeres'},
 'laserMen': {'ru':'Лазерная эпиляция · мужчины','uk':'Лазерна епіляція · чоловіки','cs':'Laserová epilace · muži','en':'Laser hair removal · men','es':'Depilación láser · hombres'},
 'complexes': {'ru':'Комплексы зон','uk':'Комплекси зон','cs':'Balíčky zón','en':'Area packages','es':'Combos de zonas'},
 'electroPackages': {'ru':'Электроэпиляция','uk':'Електроепіляція','cs':'Elektroepilace','en':'Electrolysis','es':'Electrólisis'},
 'cosmetologyItems': {'ru':'Косметология','uk':'Косметологія','cs':'Kosmetologie','en':'Skincare','es':'Cosmetología'},
 'faceMassageSessions': {'ru':'Массаж лица','uk':'Масаж обличчя','cs':'Masáž tváře','en':'Facial massage','es':'Masaje facial'},
 'microcurrentSessions': {'ru':'Микротоки','uk':'Мікроструми','cs':'Mikroproudy','en':'Microcurrent','es':'Microcorrientes'},
 'menFaceItems': {'ru':'Уход за лицом · мужчины','uk':'Догляд за обличчям · чоловіки','cs':'Péče o tvář · muži','en':'Facial care · men','es':'Cuidado facial · hombres'},
 'menFacePackages': {'ru':'Курсы для мужчин','uk':'Курси для чоловіків','cs':'Kúry pro muže','en':'Courses for men','es':'Cursos para hombres'},
 'massageSessions': {'ru':'Лимфодренажный массаж','uk':'Лімфодренажний масаж','cs':'Lymfodrenážní masáž','en':'Lymphatic drainage massage','es':'Drenaje linfático'},
 'trichologyItems': {'ru':'Трихология','uk':'Трихологія','cs':'Trichologie','en':'Trichology','es':'Tricología'},
 'homeCare': {'ru':'Профессиональная косметика','uk':'Професійна косметика','cs':'Profesionální kosmetika','en':'Professional cosmetics','es':'Cosmética profesional'},
 'homeCareEs': {'ru':'Профессиональная косметика','uk':'Професійна косметика','cs':'Profesionální kosmetika','en':'Professional cosmetics','es':'Cosmética profesional'},
 'laserWomenEs': {'ru':'Лазерная эпиляция · женщины','uk':'Лазерна епіляція · жінки','cs':'Laserová epilace · ženy','en':'Laser hair removal · women','es':'Depilación láser · mujeres'},
 'laserMenEs': {'ru':'Лазерная эпиляция · мужчины','uk':'Лазерна епіляція · чоловіки','cs':'Laserová epilace · muži','en':'Laser hair removal · men','es':'Depilación láser · hombres'},
 'laserPackagesEs': {'ru':'Комплексы зон','uk':'Комплекси зон','cs':'Balíčky zón','en':'Area packages','es':'Combos de zonas'},
 'electroEs': {'ru':'Электроэпиляция','uk':'Електроепіляція','cs':'Elektroepilace','en':'Electrolysis','es':'Electrólisis'},
 'electroExtrasEs': {'ru':'Расходные материалы','uk':'Витратні матеріали','cs':'Spotřební materiál','en':'Consumables','es':'Material desechable'},
}
PRICE_FROM = {'ru':'от','uk':'від','cs':'od','en':'from','es':'desde'}
PRICE_UNIT = {'ru':'за зону','uk':'за зону','cs':'za zónu','en':'per area','es':'por zona'}


# ──────────────────────────────── о клинике ────────────────────────────────
ABOUT = {
 'ru': {'h1':'Мы делаем эпиляцию иначе',
        'lead':'Клиника в Праге, студия в Валенсии, два метода эпиляции и одно правило: курс заканчивается результатом, а не продлением абонемента.',
        'paras':[
          'Hi Sisters начинались в 2019 году как студия эпиляции Анны Ничипорук. Сегодня это клиника в Праге и студия в Валенсии, команда из семи специалистов и больше 8000 клиентов.',
          'Мы работаем двумя методами сразу. Лазер быстро снимает основную массу волос, а электроэпиляция закрывает то, что лазер не берёт: светлый, седой и пушковый волос. Именно поэтому курс можно закончить, а не продлевать бесконечно.',
          'На больших и сложных зонах с клиентом работают сразу несколько специалистов — от 4 до 10 рук одновременно. Зона, на которую в одиночку уходит несколько часов, закрывается в разы быстрее.',
          'Кроме приёма мы учим специалистов: курсы лазерной эпиляции и электроэпиляции с практикой на моделях, европейским диплом и поддержкой после обучения.'],
        'stats':[('7+','лет в эпиляции'),('8000+','клиентов'),('2','адреса в Европе')]},
 'uk': {'h1':'Ми робимо епіляцію інакше',
        'lead':'Клініка у Празі, студія у Валенсії, два методи епіляції та одне правило: курс завершується результатом, а не продовженням абонемента.',
        'paras':[
          'Hi Sisters почалися 2019 року як студія епіляції Анни Ничипорук. Сьогодні це клініка у Празі та студія у Валенсії, команда із семи спеціалістів і понад 8000 клієнтів.',
          'Ми працюємо двома методами одразу. Лазер швидко знімає основну масу волосся, а електроепіляція закриває те, чого лазер не бере: світле, сиве й пушкове волосся. Саме тому курс можна завершити, а не продовжувати безкінечно.',
          'На великих і складних зонах із клієнтом працюють одразу кілька спеціалістів — від 4 до 10 рук одночасно. Зона, на яку поодинці йде кілька годин, закривається значно швидше.',
          'Крім прийому ми навчаємо спеціалістів: курси лазерної епіляції та електроепіляції з практикою на моделях, європейським дипломом і підтримкою після навчання.'],
        'stats':[('7+','років в епіляції'),('8000+','клієнтів'),('2','адреси в Європі')]},
 'cs': {'h1':'Epilaci děláme jinak',
        'lead':'Klinika v Praze, studio ve Valencii, dvě metody epilace a jedno pravidlo: kúra končí výsledkem, ne prodloužením předplatného.',
        'paras':[
          'Hi Sisters začaly v roce 2019 jako epilační studio Anny Nichyporuk. Dnes je to klinika v Praze a studio ve Valencii, tým sedmi specialistek a více než 8000 klientek.',
          'Pracujeme oběma metodami zároveň. Laser rychle odstraní hlavní množství chloupků, elektroepilace pak dokončí to, na co laser nestačí: světlé, šedivé a jemné chloupky. Právě proto se kúra dá dokončit, a ne jen prodlužovat.',
          'Na velkých a náročných zónách pracuje s klientkou několik specialistek současně — 4 až 10 rukou najednou. Zóna, která by jedné trvala několik hodin, je hotová mnohem rychleji.',
          'Kromě ošetření také školíme: kurzy laserové epilace a elektroepilace s praxí na modelech, evropským diplomem a podporou i po kurzu.'],
        'stats':[('7+','let v epilaci'),('8000+','klientek'),('2','adresy v Evropě')]},
 'en': {'h1':'We do hair removal differently',
        'lead':'A clinic in Prague, a studio in Valencia, two hair-removal methods and one rule: a course ends with a result, not with another subscription.',
        'paras':[
          'Hi Sisters started in 2019 as Anna Nichyporuk’s hair-removal studio. Today it is a clinic in Prague and a studio in Valencia, a team of seven specialists and more than 8,000 clients.',
          'We use both methods together. The laser quickly clears the bulk of the hair, while electrolysis finishes what the laser cannot take: light, grey and fine hair. That is why a course can actually be completed instead of endlessly extended.',
          'On large and difficult areas several specialists work on you at once — 4 to 10 hands at the same time. An area that takes hours with one specialist is finished far faster.',
          'Besides treatments we also train: laser and electrolysis courses with hands-on practice on models, a European diploma and support after the course.'],
        'stats':[('7+','years in epilation'),('8,000+','clients'),('2','locations in Europe')]},
 'es': {'h1':'Hacemos la depilación de otra manera',
        'lead':'Una clínica en Praga, un estudio en Valencia, dos métodos de depilación y una regla: el curso termina con un resultado, no con otro bono.',
        'paras':[
          'Hi Sisters nació en 2019 como el estudio de depilación de Anna Nichyporuk. Hoy son una clínica en Praga y un estudio en Valencia, un equipo de siete especialistas y más de 8000 clientas.',
          'Trabajamos con los dos métodos a la vez. El láser retira rápido la mayor parte del vello y la electrólisis termina lo que el láser no puede: el vello claro, canoso y fino. Por eso un curso se puede terminar en lugar de alargarlo sin fin.',
          'En las zonas grandes y difíciles trabajan varias especialistas a la vez — de 4 a 10 manos al mismo tiempo. Una zona que con una sola especialista llevaría horas se termina mucho más rápido.',
          'Además de atender, formamos: cursos de depilación láser y electrólisis con práctica en modelos, diploma europeo y apoyo después del curso.'],
        'stats':[('7+','años en depilación'),('8000+','clientas'),('2','direcciones en Europa')]},
}

MAIL_LBL = {'ru':'Почта','uk':'Пошта','cs':'E-mail','en':'Email','es':'Correo'}

CONTACTS_PAGE = {
 'ru': {'h1':'Контакты','lead':'Клиника в Праге и студия в Валенсии. Записаться можно онлайн, по телефону или в Instagram.',
        'book':'Записаться онлайн','route':'Проложить маршрут','hours':'Часы работы'},
 'uk': {'h1':'Контакти','lead':'Клініка у Празі та студія у Валенсії. Записатися можна онлайн, телефоном або в Instagram.',
        'book':'Записатися онлайн','route':'Прокласти маршрут','hours':'Години роботи'},
 'cs': {'h1':'Kontakty','lead':'Klinika v Praze a studio ve Valencii. Objednat se můžete online, telefonicky nebo na Instagramu.',
        'book':'Objednat se online','route':'Navigovat','hours':'Otevírací doba'},
 'en': {'h1':'Contacts','lead':'A clinic in Prague and a studio in Valencia. Book online, by phone or on Instagram.',
        'book':'Book online','route':'Get directions','hours':'Opening hours'},
 'es': {'h1':'Contacto','lead':'Una clínica en Praga y un estudio en Valencia. Reserva online, por teléfono o por Instagram.',
        'book':'Reservar online','route':'Cómo llegar','hours':'Horario'},
}

SERVICES_PAGE = {
 'ru': {'h1':'Услуги и цены','lead':'Эпиляция, косметология и уход. Ниже — все наши услуги и полный прайс.'},
 'uk': {'h1':'Послуги та ціни','lead':'Епіляція, косметологія та догляд. Нижче — усі наші послуги та повний прайс.'},
 'cs': {'h1':'Služby a ceník','lead':'Epilace, kosmetologie a péče. Níže najdete všechny naše služby a celý ceník.'},
 'en': {'h1':'Services & prices','lead':'Hair removal, skincare and treatments. Below are all our services and the full price list.'},
 'es': {'h1':'Servicios y precios','lead':'Depilación, cosmetología y cuidados. Abajo están todos los servicios y la tarifa completa.'},
}

TEASER = {'ru': ('Для специалистов', 'Обучаем лазерной и электроэпиляции: практика на моделях, европейский диплом, поддержка после курса.', 'Смотреть курсы'), 'uk': ('Для спеціалістів', 'Навчаємо лазерної та електроепіляції: практика на моделях, європейський диплом, підтримка після курсу.', 'Дивитися курси'), 'cs': ('Pro specialistky', 'Školíme laserovou epilaci a elektroepilaci: praxe na modelech, evropský diplom, podpora i po kurzu.', 'Zobrazit kurzy'), 'en': ('For specialists', 'We train laser and electrolysis: hands-on practice, a European diploma and support after the course.', 'See the courses'), 'es': ('Para profesionales', 'Formamos en depilación láser y electrólisis: práctica con modelos, diploma europeo y apoyo tras el curso.', 'Ver los cursos')}

TRAIN = {
 'ru': {'kicker':'Обучение','h1':'Обучаем один раз и на всю жизнь',
        'lead':'Курсы лазерной эпиляции и электроэпиляции: теория, практика на моделях, европейский диплом и поддержка после обучения.',
        'cta':'Записаться на курс'},
 'uk': {'kicker':'Навчання','h1':'Навчаємо один раз і на все життя',
        'lead':'Курси лазерної епіляції та електроепіляції: теорія, практика на моделях, європейський диплом і підтримка після навчання.',
        'cta':'Записатися на курс'},
 'cs': {'kicker':'Školení','h1':'Naučíme vás jednou a na celý život',
        'lead':'Kurzy laserové epilace a elektroepilace: teorie, praxe na modelech, evropský diplom a podpora i po kurzu.',
        'cta':'Přihlásit se na kurz'},
 'en': {'kicker':'Training','h1':'We teach you once, for good',
        'lead':'Laser and electrolysis courses: theory, hands-on practice on models, a European diploma and support after the course.',
        'cta':'Apply for a course'},
 'es': {'kicker':'Formación','h1':'Te enseñamos una vez, para siempre',
        'lead':'Cursos de depilación láser y electrólisis: teoría, práctica con modelos, diploma europeo y apoyo tras el curso.',
        'cta':'Solicitar plaza'},
}



# ───────────────────── отзывы Google: цифры берём из studios.json ─────────────────────
REVFORMS = {
 'ru': ('отзыв', 'отзыва', 'отзывов'),
 'uk': ('відгук', 'відгуки', 'відгуків'),
 'cs': ('recenze', 'recenze', 'recenzí'),
 'en': ('review', 'reviews', 'reviews'),
 'es': ('reseña', 'reseñas', 'reseñas'),
}
GOOGLE_IN = {'ru': 'в Google', 'uk': 'в Google', 'cs': 'na Google', 'en': 'on Google', 'es': 'en Google'}
RATING_LINE = {   # скобки, а не «из N», — иначе число не согласуется по падежу
 'ru': 'Оценка в Google: {pc} — {pr} ({pn} {pw}), {vc} — {vr} ({vn} {vw}).',
 'uk': 'Оцінка в Google: {pc} — {pr} ({pn} {pw}), {vc} — {vr} ({vn} {vw}).',
 'cs': 'Hodnocení na Google: {pc} — {pr} ({pn} {pw}), {vc} — {vr} ({vn} {vw}).',
 'en': 'Google rating: {pc} — {pr} ({pn} {pw}), {vc} — {vr} ({vn} {vw}).',
 'es': 'Valoración en Google: {pc} — {pr} ({pn} {pw}), {vc} — {vr} ({vn} {vw}).',
}


def rev_word(n, lang):
    f = REVFORMS[lang]
    if lang in ('ru', 'uk'):
        if n % 10 == 1 and n % 100 != 11:
            return f[0]
        if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            return f[1]
        return f[2]
    if lang == 'cs':
        return f[0] if n == 1 else (f[1] if 2 <= n <= 4 else f[2])
    return f[0] if n == 1 else f[1]


def rating(city, lang):
    """Английский пишет 5.0, остальные — 5,0."""
    r = studios[city].get('rating', '')
    return r.replace(',', '.') if lang == 'en' else r


def reviews_line(city, lang):
    n = studios[city].get('reviews', 0)
    return '%d %s %s' % (n, rev_word(n, lang), GOOGLE_IN[lang])


def rating_sentence(lang):
    """Одна честная фраза про обе студии — цифры разные, прятать их незачем."""
    pr, vl = studios['prague'], studios['valencia']
    return RATING_LINE[lang].format(
        pc=pr['city'].get(lang, pr['city']['en']), pr=rating('prague', lang),
        pn=pr['reviews'], pw=rev_word(pr['reviews'], lang),
        vc=vl['city'].get(lang, vl['city']['en']), vr=rating('valencia', lang),
        vn=vl['reviews'], vw=rev_word(vl['reviews'], lang))


# ───────────────────────────── цены: помощники ─────────────────────────────
def _num(r):
    v = r.get('now') or r.get('price')
    if isinstance(v, str):
        d = ''.join(ch for ch in v if ch.isdigit())
        return int(d) if d else None
    return int(v) if isinstance(v, (int, float)) else None


def group_from(group, city, lang):
    """«от N валюта» по группе цен; None, если по городу данных нет."""
    grp = prices['groups'].get(group) or {}
    vals = [n for n in (_num(r) for r in (grp.get(lang) or grp.get('ru') or [])) if n]
    if not vals:
        return None
    return '%s %d %s' % (PRICE_FROM[lang], min(vals), studios[city]['currency'])


def hero_price(city, lang):
    """Минимальная цена по городу. Если данных нет — не выдумываем."""
    grp = prices['groups'].get(PRICE_SOURCE.get(city))
    if not grp:
        return None
    vals = [n for n in (_num(r) for r in (grp.get(lang) or grp.get('ru') or [])) if n]
    if not vals:
        return None
    return '%s %d %s %s' % (PRICE_FROM[lang], min(vals), studios[city]['currency'], PRICE_UNIT[lang])


def _vis(r):
    """Строка прайса показывается: есть цена или помечена «на консультации»."""
    return _num(r) is not None or bool(r.get('ask'))


def row_val(r, city, lang='ru'):
    if r.get('ask'):
        return PRICE_ASK.get(lang, PRICE_ASK['ru'])
    v = r.get('now') or r.get('price')
    return v if isinstance(v, str) else '%s %s' % (v, studios[city]['currency'])


def price_rows(group, city, lang, limit=None, order=True, link=None):
    """Готовые строки прайса <div class="prow">.

    link='anchor' — название ведёт к описанию на этой же странице,
    link='page'   — на отдельную страницу процедуры."""
    g = prices['groups'].get(group) or {}
    rr = [(i, r) for i, r in enumerate(g.get(lang) or g.get('ru') or []) if _vis(r)]
    if order:
        rr = sorted(rr, key=lambda ir: _num(ir[1]) or 10 ** 9)
    if limit:
        rr = rr[:limit]
    return ''.join('<div class="prow"><span>%s</span><span>%s</span></div>'
                   % (row_label(group, i, r, city, lang, link), e(row_val(r, city, lang)))
                   for i, r in rr)


def zone_group(key, city):
    """Группа прайса, из которой зона берёт свои строки."""
    return (zones[key].get('group') or {}).get(city) or ZONE_GROUP.get(city)


def zone_for(group, i, city):
    """Зона лазера для строки прайса — у зоны есть своя страница.

    Номера строк у каждой зоны свои внутри её группы прайса: у мужских зон
    это мужской прайс. Без сверки группы женская строка попадала на страницу
    с тем же номером из мужского списка."""
    for zk, z in zones.items():
        if group != zone_group(zk, city):
            continue
        if i in (z['rows'].get(city) or []):
            return zk
    return None


def nbsp_num(t):
    """Неразрывный пробел внутри числа: «180 00» не должно рваться на две строки."""
    return re.sub(r'(?<=\d) (?=\d)', '\u00a0', t)


def row_label(group, i, r, city, lang, link=None):
    """Название строки прайса: ссылкой, если у процедуры есть описание."""
    t = e(r['label'])
    it = PROC_BY_ROW.get((group, i))
    if link and not it:
        zk = zone_for(group, i, city)
        if zk:
            return '<a class="prow-a" href="/%s/%s/laser/%s/">%s</a>' % (lang, city, zk, t)
    if not link or not it or not (it.get('title') or {}).get(lang):
        return t
    if link == 'anchor':
        href = '#p-' + it['slug']
    else:
        if not any(x['slug'] == it['slug'] for x in proc_list(it['service'], city, lang)):
            return t
        href = '/%s/%s/%s' % (lang, city, proc_rel(it))
    return '<a class="prow-a" href="%s">%s</a>' % (href, t)


def proc_rel(it):
    return '%s/%s/' % (it['service'], it['slug'])


def proc_price(it, city, lang):
    """Цена процедуры: точная для одной строки, «от» — если строк несколько."""
    if it['group'] in PRICE_HIDDEN:
        return None
    g = prices['groups'].get(it['group']) or {}
    rr = g.get(lang) or g.get('ru') or []
    vals = [_num(rr[i]) for i in it['rows'] if i < len(rr) and _num(rr[i]) is not None]
    if not vals:
        return None
    cur = studios[city]['currency']
    return ('%d %s' % (vals[0], cur) if len(vals) == 1
            else '%s %d %s' % (PRICE_FROM[lang], min(vals), cur))


def proc_list(service, city, lang):
    """Процедуры раздела, у которых есть описание на этом языке и цена в городе."""
    out = []
    for it in PROC_ITEMS:
        if it.get('service') != service or not (it.get('title') or {}).get(lang):
            continue
        if it['group'] in LANG_SKIP.get(lang, set()):
            continue
        g = prices['groups'].get(it['group']) or {}
        if not (g.get(lang) or g.get('ru')):
            continue
        # у инъекций цены нет по договорённости — но саму процедуру
        # из списка не убираем, рассказ о ней остаётся
        if it['group'] not in PRICE_HIDDEN and proc_price(it, city, lang) is None:
            continue
        out.append(it)
    order = { s['key']: n for n, s in enumerate(PROC_SUBS)}
    return sorted(out, key=lambda it: (order.get(it['sub'], 99), it['rows'][0]))


def service_groups(key, city, lang):
    """Все группы прайса, которые показываем на странице услуги."""
    gg = [SERVICE_GROUP.get(city, {}).get(key, '')] + list(SERVICE_EXTRA.get(key) or [])
    skip = LANG_SKIP.get(lang, set()) | PRICE_HIDDEN
    return [g for g in gg if g and g not in skip and prices['groups'].get(g)]


def proc_price_tables(key, city, lang):
    """Прайс раздела по подразделам ТЗ; строки без описания остаются в своей группе."""
    groups = service_groups(key, city, lang)
    mine = {g: [(i, r) for i, r in enumerate(prices['groups'][g].get(lang)
                                             or prices['groups'][g].get('ru') or [])
                if _vis(r)] for g in groups}
    used = set()
    out = ''
    u = PROC_UI[lang]
    for sub in PROC_SUBS:
        title = (sub.get('title') or {}).get(lang)
        if not title:
            continue
        body = ''
        for it in proc_list(key, city, lang):
            if it['sub'] != sub['key'] or it['group'] not in mine:
                continue
            rows = [(i, r) for i, r in mine[it['group']] if i in it['rows']]
            if not rows:
                continue
            for i, _r in rows:
                used.add((it['group'], i))
            multi = len(rows) > 1
            has_text = bool((it.get('title') or {}).get(lang)) and (
                (it.get('body') or {}).get(lang) or (it.get('how') or {}).get(lang)
                or (it.get('who') or {}).get(lang) or (it.get('lead') or {}).get(lang))
            # цена в строке: одна — как есть, несколько — «от N»
            if multi:
                vals = [n for n in (_num(r) for _i, r in rows) if n]
                price = ('%s %d %s' % (PRICE_FROM[lang], min(vals), studios[city]['currency'])
                         if vals else PRICE_ASK.get(lang, PRICE_ASK['ru']))
            else:
                price = row_val(rows[0][1], city, lang)
            if not has_text:
                for i, r in rows:
                    body += ('<div class="prow"><span>%s</span><span>%s</span></div>'
                             % (e(r['label']) if multi else
                                row_label(it['group'], i, r, city, lang),
                                e(row_val(r, city, lang))))
                continue
            # цена и описание в одной строке: нажал — раскрылось
            variants = ''
            if multi:
                variants = ('<div class="ptable ptable-in">%s</div>'
                            % ''.join('<div class="prow"><span>%s</span><span>%s</span></div>'
                                      % (e(r['label']), e(row_val(r, city, lang)))
                                      for _i, r in rows))
            meta = proc_meta_dur(it, lang)
            body += ('<details class="prow-d proc" id="p-%s">'
                     '<summary class="prow prow-sum">'
                     '<span class="prow-name">%s%s</span>'
                     '<span class="prow-price">%s</span></summary>'
                     '<div class="prow-body">%s<p class="lead">%s</p>%s'
                     '<div class="more-list"><a href="%s" data-book>%s</a>'
                     '<a href="%s" target="_blank" rel="noopener" data-wa>%s</a>'
                     '<a href="/%s/%s/%s">%s</a></div></div></details>'
                     % (it['slug'], e(it['title'][lang]),
                        ('<span class="prow-dur">%s</span>' % e(meta)) if meta else '',
                        e(price), variants,
                        e((it.get('lead') or {}).get(lang, '')), proc_body(it, lang),
                        book_href(lang, city), e(HERO[lang]['cta']),
                        wa_book(lang, city, it['title'][lang]), e(WA_BOOK[lang]['btn']),
                        lang, city, proc_rel(it), e(u['own'])))
        if body:
            out += '<h3 class="ptab-h">%s</h3><div class="ptable">%s</div>' % (e(title), body)
    # остальное — как было, под названием своей группы
    for g in groups:
        rest = [(i, r) for i, r in mine[g] if (g, i) not in used]
        if not rest:
            continue
        body = ''.join('<div class="prow"><span>%s</span><span>%s</span></div>'
                       % (row_label(g, i, r, city, lang, 'page'), e(row_val(r, city, lang)))
                       for i, r in rest)
        out += ('<h3 class="ptab-h">%s</h3><div class="ptable">%s</div>'
                % (e((PGROUP_TITLE.get(g) or {}).get(lang, g)), body))
    return out


def proc_body(it, lang, h='h3'):
    """Текст процедуры по смыслу: рассказ — абзацами, ход приёма — схемой шагов,
    «кому подходит» и «после» — карточками, частота — сноской."""
    u = PROC_UI[lang]
    out = ''.join('<p>%s</p>' % e(x) for x in (it.get('body') or {}).get(lang, []))

    how = (it.get('how') or {}).get(lang) or []
    if how:
        out += ('<%s>%s</%s><ol class="steps steps-sm">%s</ol>'
                % (h, e(u['how']), h,
                   ''.join('<li>%s</li>' % e(x) for x in how)))

    # Таблицу препаратов по инъекциям на сайте не показываем: названия и составы
    # остаются в procedures.json для внутренней сверки, но не публикуются.
    prep = None if it.get('group') in PRICE_HIDDEN else (it.get('prep') or {}).get(lang)
    if prep:
        head = ''.join('<th>%s</th>' % e(x) for x in prep['head'])
        body = ''.join('<tr><th scope="row">%s</th>%s</tr>'
                       % (e(r[0]), ''.join('<td>%s</td>' % e(c) for c in r[1:]))
                       for r in prep['rows'])
        out += ('<%s>%s</%s><div class="cmp-wrap"><table class="cmp cmp-sm">'
                '<thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>'
                % (h, e(prep['title']), h, head, body))
        if prep.get('note'):
            out += '<p class="note">%s</p>' % e(prep['note'])

    cards = ''
    for fld, kind in (('who', 'fits'), ('after', 'after')):
        xs = (it.get(fld) or {}).get(lang) or []
        if xs:
            cards += ('<article class="infocard ic-%s"><h2>%s%s</h2><ul>%s</ul></article>'
                      % (kind, ic_icon(kind), e(u[fld]),
                         ''.join('<li>%s</li>' % e(x) for x in xs)))
    if cards:
        out += '<div class="infogrid infogrid-sm">%s</div>' % cards

    fr = (it.get('freq') or {}).get(lang)
    if fr:
        out += '<p class="note"><b>%s.</b> %s</p>' % (e(u['freq']), e(fr))
    return out


def proc_meta_dur(it, lang):
    """Только длительность — цена в прайсе стоит рядом отдельной колонкой."""
    if not it.get('duration'):
        return ''
    return '%d %s' % (it['duration'], PROC_UI[lang]['min'])


def proc_meta(it, city, lang):
    u = PROC_UI[lang]
    bits = []
    if it.get('duration'):
        bits.append('%d %s' % (it['duration'], u['min']))
    pr = proc_price(it, city, lang)
    if pr:
        bits.append(pr)
    return ' · '.join(bits)


IC_SVG = {
 'fits': '<path d="M20 6 9 17l-5-5"/>',
 'prep': '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 'after': '<path d="M12 3s6 6.4 6 10a6 6 0 0 1-12 0c0-3.6 6-10 6-10Z"/>',
 'contra': '<path d="M12 3 2.5 20h19L12 3Z"/><path d="M12 9.5v4.5"/><path d="M12 17.2h.01"/>',
}


def ic_icon(kind):
    """Значок у карточки: галочка, часы, капля или знак внимания."""
    d = IC_SVG.get(kind)
    if not d:
        return ''
    return ('<span class="ic-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" '
            'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" '
            'stroke-linejoin="round">%s</svg></span>' % d)


SEC_SURFACE = {'steps': 'tint', 'info': ''}


FOLLICLE_ALT = {
 'laser': {
  'ru': 'Схема: манипула лазера проходит над кожей, импульс доходит до корня волоса в активной фазе роста, волос удаляется вместе с фолликулом.',
  'uk': 'Схема: маніпула лазера проходить над шкірою, імпульс доходить до кореня волосини в активній фазі росту, волосина видаляється разом із фолікулом.',
  'cs': 'Schéma: laserová hlavice přejede nad kůží, impuls dojde ke kořeni chloupku v aktivní fázi růstu a chloupek se odstraní i s folikulem.',
  'en': 'Diagram: the laser handpiece passes over the skin, the pulse reaches the root of a hair in its active growth phase and the hair is removed along with the follicle.',
  'es': 'Esquema: el cabezal del láser pasa sobre la piel, el impulso llega a la raíz del vello en fase activa de crecimiento y el vello se elimina junto con el folículo.',
 },
 'electro': {
  'ru': 'Схема: тонкая игла входит в фолликул вдоль волоса, разряд разрушает корень, волос выходит — и так с каждым волоском по очереди.',
  'uk': 'Схема: тонка голка входить у фолікул уздовж волосини, розряд руйнує корінь, волосина виходить — і так із кожною по черзі.',
  'cs': 'Schéma: tenká jehla vstoupí do folikulu podél chloupku, výboj zničí kořen a chloupek vyjde ven — a tak postupně s každým chloupkem.',
  'en': 'Diagram: a fine needle enters the follicle alongside the hair, a discharge destroys the root and the hair comes out — one hair at a time.',
  'es': 'Esquema: una aguja fina entra en el folículo junto al vello, la descarga destruye la raíz y el vello sale — uno por uno.',
 },
}

# Наш срез кожи: фолликулы наклонные, как они и растут, волоски лежат в одну
# сторону, и их четыре — у соседей по рынку картинка другая, и пусть будет другая.
SKIN_D = 'M0 150 C 60 143, 110 158, 170 151 C 230 144, 300 157, 360 150'
FOLLICLE_UNITS = (
  ('M72 151 C 66 177, 60 204, 57 223 C 55 238, 73 238, 71 223 C 70 204, 78 177, 88 151',
   'M64 229 C 66 204, 72 178, 80 151 C 88 132, 104 114, 128 100',
   'M128 100 C 104 114, 88 132, 80 151 C 72 178, 66 204, 64 229', 64, 229, 13),
  ('M142 150 C 136 180, 128 211, 125 237 C 123 253, 141 253, 139 237 C 138 211, 148 180, 158 150',
   'M132 243 C 134 214, 140 181, 150 150 C 159 130, 178 110, 206 96',
   'M206 96 C 178 110, 159 130, 150 150 C 140 181, 134 214, 132 243', 132, 243, 15),
  ('M214 151 C 209 173, 203 193, 201 209 C 199 223, 215 223, 213 209 C 212 193, 220 173, 230 151',
   'M208 214 C 210 194, 215 172, 222 151 C 229 134, 243 118, 262 108',
   'M262 108 C 243 118, 229 134, 222 151 C 215 172, 210 194, 208 214', 208, 214, 12),
  ('M284 150 C 278 177, 271 205, 268 227 C 266 242, 284 242, 282 227 C 281 205, 290 177, 300 150',
   'M276 234 C 278 208, 284 179, 292 150 C 300 129, 316 111, 338 100',
   'M338 100 C 316 111, 300 129, 292 150 C 284 179, 278 208, 276 234', 276, 234, 14),
)
# лазер накрывает зону целиком — волоски отзываются почти разом
LASER_DELAYS = ('.95s', '1.05s', '1.15s', '1.25s')
# игла идёт по одному волоску: каждый ждёт своей очереди
ELECTRO_DELAYS = ('.7s', '1.85s', '3s', '4.15s')

SKIN_ALT = {
 'renew': {
  'ru': 'Схема: отмершие чешуйки сходят с поверхности, рельеф выравнивается, кожа удерживает влагу.',
  'uk': 'Схема: відмерлі лусочки сходять із поверхні, рельєф вирівнюється, шкіра утримує вологу.',
  'cs': 'Schéma: odumřelé šupinky odcházejí z povrchu, reliéf se vyrovnává a pleť drží vláhu.',
  'en': 'Diagram: dead cells come away from the surface, the texture evens out and the skin holds moisture.',
  'es': 'Esquema: las células muertas se desprenden, la textura se iguala y la piel retiene la humedad.',
 },
 'growth': {
  'ru': 'Схема: питание доходит до луковиц, спящие фолликулы просыпаются, волосы отрастают и становятся толще — на это уходят месяцы.',
  'uk': 'Схема: живлення доходить до цибулин, сплячі фолікули прокидаються, волосся відростає й товщає — на це йдуть місяці.',
  'cs': 'Schéma: výživa dojde ke kořínkům, spící folikuly se probouzejí a vlasy dorůstají a sílí — trvá to měsíce.',
  'en': 'Diagram: nutrients reach the bulbs, dormant follicles wake up and hairs grow back thicker — it takes months.',
  'es': 'Esquema: los nutrientes llegan a los bulbos, los folículos dormidos despiertan y el pelo crece más grueso — lleva meses.',
 },
 'volume': {
  'ru': 'Схема: тонкая игла вводит препарат в глубокий слой кожи под складкой, объём восполняется, складка разглаживается.',
  'uk': 'Схема: тонка голка вводить препарат у глибокий шар шкіри під складкою, об’єм відновлюється, складка розгладжується.',
  'cs': 'Schéma: tenká jehla zavede přípravek do hluboké vrstvy kůže pod vráskou, objem se doplní a vráska se vyhladí.',
  'en': 'Diagram: a fine needle places the product in the deep layer of skin under the crease, volume is restored and the crease smooths out.',
  'es': 'Esquema: una aguja fina coloca el producto en la capa profunda bajo el pliegue, se repone el volumen y el pliegue se alisa.',
 },
}

# косметология: чешуйки на поверхности, которые сходят
RENEW_FLAKES = (
  ('M62 140 l9 -3 l3 4 l-8 4 z', '.92s'),
  ('M92 144 l8 -4 l4 3 l-7 5 z', '1.11s'),
  ('M122 147 l10 -2 l2 4 l-9 3 z', '1.3s'),
  ('M152 146 l8 -4 l4 4 l-8 4 z', '1.48s'),
  ('M182 144 l9 -3 l3 4 l-8 4 z', '1.67s'),
  ('M212 142 l8 -3 l4 4 l-8 4 z', '1.86s'),
  ('M242 143 l10 -3 l2 4 l-9 3 z', '2.05s'),
  ('M272 146 l8 -4 l4 4 l-8 4 z', '2.24s'),
  ('M302 147 l9 -3 l3 4 l-8 4 z', '2.43s'),
)
RENEW_DEW = ((95, 174, 2.6), (150, 182, 2.1), (215, 171, 2.6), (275, 180, 2.1))
# трихология: волосы отрастают не разом, а по очереди и долго
GROWTH_DELAYS = ('.6s', '1.1s', '1.6s', '2.1s')
# инъекции: складка до и после
VOLUME_CREASE = ('M0 150 C 60 146, 120 150, 160 152 C 172 153, 176 169, 182 169 '
                 'C 188 169, 192 153, 204 152 C 250 150, 310 153, 360 150')
VOLUME_SMOOTH = 'M0 150 C 60 146, 120 151, 180 152 C 240 153, 310 152, 360 150'


def _renew_art(uid):
    flakes = ''.join('<path class="flake" style="--d:%s" d="%s"/>' % (d, p)
                     for p, d in RENEW_FLAKES)
    dew = ''.join('<circle class="dew" style="--d:%ss" cx="%d" cy="%d" r="%s"/>'
                  % (1.9 + i * .12, x, y, r) for i, (x, y, r) in enumerate(RENEW_DEW))
    return ('<rect class="wave" x="-150" y="94" width="132" height="132" fill="url(#%sw)"/>'
            '%s%s' % (uid, flakes, dew))


def _growth_art():
    gs = ''
    for (foll, hair, _en, cx, cy, _r), d in zip(FOLLICLE_UNITS, GROWTH_DELAYS):
        gs += ('<g class="unit" style="--d:%s">'
               '<path class="follicle" d="%s"/>'
               '<circle class="feed" cx="%d" cy="%d" r="9"/>'
               '<path class="sprout" d="%s" pathLength="100"/>'
               '</g>' % (d, foll, cx, cy, hair))
    return gs


def _volume_art():
    return ('<path class="crease" d="%s"/>'
            '<path class="smooth" d="%s"/>'
            '<ellipse class="fill-vol" cx="182" cy="161" rx="27" ry="11"/>'
            '<g class="syringe">'
            '<path class="probe-arm" d="M56 199 L162 170"/>'
            '<path class="probe-tip" d="M160 170 L181 164"/>'
            '</g>' % (VOLUME_CREASE, VOLUME_SMOOTH))


_follicle_n = [0]


def follicles_svg(lang, mode='laser'):
    """Срез кожи: волосок в фолликуле, импульс к корню, волос выходит.

    Чистый SVG и CSS, без библиотек и без расчётов на каждый кадр: двигаются
    только opacity, transform и stroke-dashoffset. Старт не при загрузке, а
    когда блок доехал до экрана (класс is-on) — схемы лежат в середине
    страницы, иначе бы всё отыгралось без зрителя.
    """
    _follicle_n[0] += 1
    uid = 'hs-derm%d' % _follicle_n[0]
    delays = LASER_DELAYS if mode == 'laser' else ELECTRO_DELAYS
    tool, gs = '', ''
    for (foll, hair, energy, cx, cy, r), d in (
            zip(FOLLICLE_UNITS, delays) if mode in ('laser', 'electro') else ()):
        gs += ('<g class="unit" style="--d:%s">'
               '<path class="follicle" d="%s"/>'
               '<circle class="bloom" cx="%d" cy="%d" r="%d"/>'
               '<g class="hair-g"><path class="hair" d="%s"/></g>'
               '<path class="energy" d="%s" pathLength="100"/>'
               '<circle class="root" cx="%d" cy="%d" r="3.2"/>'
               '</g>' % (d, foll, cx, cy, r, hair, energy, cx, cy))

    if mode == 'laser':
        # манипула: корпус с золотым окном, из него на всю зону падает импульс
        tool = ('<g class="laser-head">'
                '<path class="beam" d="M170 79 L222 79 L296 147 L76 147 Z"/>'
                '<rect class="head-grip" x="176" y="10" width="40" height="28" rx="9"/>'
                '<rect class="head-body" x="156" y="34" width="80" height="44" rx="12"/>'
                '<rect class="head-win" x="168" y="68" width="56" height="11" rx="5.5"/>'
                '</g>')
    elif mode == 'electro':
        # игла входит в фолликул вдоль волоса, у корня — разряд
        tool = ('<g class="probe">'
                '<path class="probe-arm" d="M146 36 L82 192"/>'
                '<path class="probe-tip" d="M84 185 L66 226"/>'
                '<g class="spark">'
                '<path d="M64 229 L64 214"/><path d="M64 229 L64 244"/>'
                '<path d="M64 229 L51 229"/><path d="M64 229 L77 229"/>'
                '<path d="M64 229 L55 220"/><path d="M64 229 L73 238"/>'
                '<path d="M64 229 L73 220"/><path d="M64 229 L55 238"/>'
                '</g></g>')
    elif mode == 'renew':
        tool, gs = _renew_art(uid), ''
    elif mode == 'growth':
        tool, gs = '', _growth_art()
    elif mode == 'volume':
        tool, gs = _volume_art(), ''

    alt = (FOLLICLE_ALT.get(mode) or SKIN_ALT.get(mode) or {})
    box = {'renew': '40 98 312 122', 'volume': '16 116 348 122'}.get(mode, '40 6 312 262')
    # у режима с объёмом своя линия кожи: она со складкой и разглаживается
    skin = '' if mode == 'volume' else '<path class="skin" d="%s"/>' % SKIN_D
    wave = ('<linearGradient id="%sw" x1="0" y1="0" x2="1" y2="0">'
            '<stop offset="0" stop-color="var(--gold)" stop-opacity="0"/>'
            '<stop offset=".5" stop-color="var(--gold)" stop-opacity=".3"/>'
            '<stop offset="1" stop-color="var(--gold)" stop-opacity="0"/>'
            '</linearGradient>' % uid) if mode == 'renew' else ''
    return ('<figure class="art-anim"><svg class="follicles fol-%s" viewBox="%s" '
            'role="img" aria-label="%s" data-anim>'
            '<defs><linearGradient id="%s" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" stop-color="var(--cream-deep)"/>'
            '<stop offset="1" stop-color="var(--cream-deep)" stop-opacity="0"/>'
            '</linearGradient>%s</defs>'
            '<path d="%s L 360 300 L 0 300 Z" fill="url(#%s)"/>'
            '%s%s%s</svg></figure>'
            % (mode, box, e(alt.get(lang) or alt.get('en') or ''),
               uid, wave, SKIN_D, uid, skin, tool, gs))


_sec_lang = ['ru']


def sections_html(secs, lang='ru'):
    _sec_lang[0] = lang
    """Текст услуги по смыслу: рассказ — абзацами, порядок действий — схемой шагов,
    списки «кому подходит», «подготовка», «после» и «противопоказания» — карточками."""
    def art(s_):
        t_ = s_.get('title') or s_.get('h')
        body = ''
        if s_.get('p'):
            body += '<p>%s</p>' % e(s_['p'])
        for x in s_.get('paras', []) or []:
            body += '<p>%s</p>' % e(x)
        if s_.get('list'):
            body += '<ul>%s</ul>' % ''.join('<li>%s</li>' % e(x) for x in s_['list'])
        if s_.get('note'):
            body += '<p class="note">%s</p>' % e(s_['note'])
        if not (t_ or body):
            return ''
        # у текстового раздела может быть своя иллюстрация — тогда текст и
        # снимок встают в две колонки, а не картинкой отдельной полосой
        art_kind = s_.get('art')
        if art_kind in ('laser', 'electro', 'renew', 'growth', 'volume'):
            mode = art_kind
            return ('<div class="art art-img"><h2>%s</h2><div class="art-row">'
                    '<div class="art-tx">%s</div>%s</div></div>'
                    % (e(t_ or ''), body, follicles_svg(_sec_lang[0], mode)))
        img = s_.get('img')
        if img:
            pic = ('<figure class="art-pic"><picture>'
                   '<source srcset="%s" type="image/webp">'
                   '<img src="%s" alt="%s" width="760" height="760" '
                   'loading="lazy" decoding="async"></picture></figure>'
                   % (e(img.replace('.jpg', '.webp')), e(img), e(s_.get('imgAlt', ''))))
            return ('<div class="art art-img"><h2>%s</h2><div class="art-row">'
                    '<div class="art-tx">%s</div>%s</div></div>'
                    % (e(t_ or ''), body, pic))
        return '<div class="art"><h2>%s</h2>%s</div>' % (e(t_ or ''), body)

    def steps_sec(s_):
        lead = ('<p class="lead">%s</p>' % e(s_['p'])) if s_.get('p') else ''
        items = ''.join('<li>%s</li>' % e(x) for x in s_.get('steps', []))
        note = ('<p class="note">%s</p>' % e(s_['note'])) if s_.get('note') else ''
        return ('<section class="dark"><div class="wrap">'
                '<div class="sec-head"><h2>%s</h2></div>%s<ol class="steps">%s</ol>%s'
                '</div></section>'
                % (e(s_.get('title') or s_.get('h') or ''), lead, items, note))

    def info_card(s_):
        kind = s_.get('kind')
        lead = ('<p>%s</p>' % e(s_['p'])) if s_.get('p') else ''
        for x in s_.get('paras', []) or []:
            lead += '<p>%s</p>' % e(x)
        items = ''.join('<li>%s</li>' % e(x) for x in s_.get('list', []) or [])
        note = ('<p class="ic-note">%s</p>' % e(s_['note'])) if s_.get('note') else ''
        return ('<article class="infocard ic-%s"><h2>%s%s</h2>%s%s%s</article>'
                % (kind, ic_icon(kind), e(s_.get('title') or s_.get('h') or ''), lead,
                   ('<ul>%s</ul>' % items) if items else '', note))

    parts, buf, cards = [], '', []

    def flush_text():
        nonlocal buf
        if buf:
            parts.append('<section><div class="wrap arts">%s</div></section>' % buf)
            buf = ''

    def flush_cards():
        if cards:
            parts.append('<section class="alt"><div class="wrap"><div class="infogrid">%s</div></div></section>'
                         % ''.join(cards))
            cards.clear()

    for s_ in secs:
        kind = s_.get('kind') or ('steps' if s_.get('steps') else 'text')
        if kind in ('fits', 'prep', 'after', 'contra'):
            flush_text()
            cards.append(info_card(s_))
            continue
        flush_cards()
        if kind == 'steps':
            flush_text()
            parts.append(steps_sec(s_))
        else:
            buf += art(s_)
    flush_text()
    flush_cards()
    return '\n'.join(parts)


def compare_block(key, lang):
    """Таблица «лазер или электроэпиляция»: на обеих страницах одна и та же."""
    if key not in compare.get('services', []):
        return ''
    cols = compare['cols'][lang]
    head = ''.join('<th%s>%s</th>' % (' class="cmp-k"' if i == 0 else '', e(c))
                   for i, c in enumerate(cols))
    body = ''
    for r in compare['rows']:
        cells = r[lang]
        body += ('<tr><th scope="row">%s</th><td%s>%s</td><td%s>%s</td></tr>'
                 % (e(cells[0]),
                    ' class="is-this"' if key == 'laser' else '', e(cells[1]),
                    ' class="is-this"' if key == 'electro' else '', e(cells[2])))
    return ('\n<section class="dark"><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2><p>%s</p></div>'
            '<div class="cmp-wrap"><table class="cmp"><thead><tr>%s</tr></thead>'
            '<tbody>%s</tbody></table></div></div></section>'
            % (e(compare['title'][lang]), e(compare['lead'][lang]), head, body))


# высота блока с фотографиями в карточке и границы её ширины
BA_H, BA_WMIN, BA_WMAX = 340, 260, 560

BA_NAV = {'ru': ('Предыдущие фото', 'Следующие фото'),
          'uk': ('Попередні фото', 'Наступні фото'),
          'cs': ('Předchozí fotky', 'Další fotky'),
          'en': ('Previous photos', 'Next photos'),
          'es': ('Fotos anteriores', 'Fotos siguientes')}


def results_block(key, lang):
    """Фотографии «до и после» по этой услуге — каруселью.

    Кадры сняты в разных пропорциях: у каждой карточки своя, иначе браузер
    подрезал бы снимок под общий формат и срезал часть зоны. Пропорция лежит
    в results.json рядом с самой фотографией.
    """
    items = [x for x in results['items'] if x['service'] == key]
    if not items:
        return ''
    u = results['ui']
    cards = ''
    note = (results.get('notes', {}).get(key) or u['note'])[lang]
    for it in items:
        cap = (it['cap'][lang] if it.get('cap')
               else u['pattern'][lang] % (results['zones'][it['zone']][lang], it['sessions']))
        ar = it.get('ar') or '4/3'
        try:
            iw, ih = (int(n) for n in ar.split('/'))
        except ValueError:
            iw, ih = 4, 3
        # Кадры сняты в разных пропорциях. Чтобы ряд не прыгал по высоте,
        # высоту блока с фотографиями держим одинаковой, а ширину карточки
        # считаем под пропорцию кадра — тогда снимок почти не подрезается.
        # Широкую пару ставим друг под другом: рядом она выродилась бы в полоску.
        side = 2.0 * BA_H * iw / ih
        stack = side > BA_WMAX
        ipx = (BA_H // 2 - 1) if stack else BA_H
        w = int(max(BA_WMIN, min(BA_WMAX, round(ipx * iw / ih if stack else side))))
        pair = ''
        for suf, lab in (('before', u['before'][lang]), ('after', u['after'][lang])):
            src = '/assets/results/%s-%s.jpg' % (it['base'], suf)
            pair += ('<figure><picture><source srcset="%s" type="image/webp">'
                     '<img src="%s" alt="%s — %s" loading="lazy" width="%d" height="%d">'
                     '</picture><figcaption>%s</figcaption></figure>'
                     % (e(src.replace('.jpg', '.webp')), e(src), e(cap), e(lab),
                        iw, ih, e(lab)))
        cards += ('<article class="ba-card%s" style="--w:%dpx;--ih:%dpx">'
                  '<div class="ba-pair">%s</div><p>%s</p></article>'
                  % (' ba-stack' if stack else '', w, ipx, pair, e(cap)))
    prev_, next_ = BA_NAV[lang]
    # Листать нечего, когда снимок один: кнопки в этом случае не рисуем.
    nav = len(items) > 1
    car = ('<div class="ba-car" data-car>'
           '<button class="rc-btn rc-prev" type="button" aria-label="%s">\u2039</button>'
           '<div class="rc-track ba-rail">%s</div>'
           '<button class="rc-btn rc-next" type="button" aria-label="%s">\u203a</button></div>'
           % (e(prev_), cards, e(next_))) if nav else (
           '<div class="ba-car"><div class="ba-rail">%s</div></div>' % cards)
    return ('\n<section class="alt"><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2><p>%s</p></div>%s</div></section>'
            % (e(u['title'][lang]), e(note), car))


# Блок бесплатной консультации на странице лазера. Главный аргумент студии:
# лазер берёт не всякий волос, и честнее сказать это до курса, а не после.
CONSULT = {
 'ru': {'kicker':'Бесплатно', 'h':'Сначала консультация — потом курс',
        'p':'Лазер быстро снимает тёмный волос. Светлый, седой и пушковый он не берёт — с ним работает электроэпиляция. На консультации смотрим ваш волос и кожу и говорим прямо, каким методом волос уйдёт навсегда, за сколько сеансов и за какие деньги.',
        'li':['Смотрим тип волоса и кожи, считаем курс под ваши параметры',
              'Называем число сеансов и точную сумму — до того, как вы что-то оплатите',
              'Если лазер вам не подойдёт, скажем честно и предложим то, что сработает'],
        'p_electro':'Электроэпиляция снимает волос любого цвета и типа — светлый, седой, пушковый, которые лазер не видит. Но нужна она не каждой зоне: где-то быстрее и дешевле отработает лазер. На консультации смотрим ваш волос и кожу и говорим прямо, каким методом волос уйдёт навсегда, за сколько сеансов и за какие деньги.',
        'fly':'Бесплатная консультация'},
 'uk': {'kicker':'Безкоштовно', 'h':'Спочатку консультація — потім курс',
        'p':'Лазер швидко прибирає темне волосся. Світле, сиве й пушкове він не бере — з ним працює електроепіляція. На консультації дивимося ваше волосся і шкіру й кажемо прямо, яким методом волосся піде назавжди, за скільки сеансів і за які гроші.',
        'li':['Дивимося тип волосся і шкіри, рахуємо курс під ваші параметри',
              'Називаємо кількість сеансів і точну суму — до того, як ви щось сплатите',
              'Якщо лазер вам не підійде, скажемо чесно й запропонуємо те, що спрацює'],
        'p_electro':'Електроепіляція прибирає волосся будь-якого кольору й типу — світле, сиве, пушкове, яких лазер не бачить. Але потрібна вона не кожній зоні: десь швидше й дешевше спрацює лазер. На консультації дивимося ваше волосся і шкіру й кажемо прямо, яким методом волосся піде назавжди, за скільки сеансів і за які гроші.',
        'fly':'Безкоштовна консультація'},
 'cs': {'kicker':'Zdarma', 'h':'Nejdřív konzultace, až potom kúra',
        'p':'Laser rychle odstraní tmavé chloupky. Na světlé, šedivé a chmýří nestačí — ty řeší elektroepilace. Na konzultaci se podíváme na vaše chloupky i pleť a řekneme na rovinu, kterou metodou chloupky zmizí natrvalo, za kolik sezení a za kolik peněz.',
        'li':['Posoudíme typ chloupků i pleti a spočítáme kúru podle vašich parametrů',
              'Řekneme počet sezení a přesnou částku — dřív, než cokoli zaplatíte',
              'Pokud se pro laser nehodíte, řekneme to na rovinu a nabídneme, co zabere'],
        'p_electro':'Elektroepilace odstraní chloupky jakékoli barvy a typu — světlé, šedivé i chmýří, na které laser nestačí. Nepotřebuje ji ale každá partie: někde zabere rychleji a levněji laser. Na konzultaci se podíváme na vaše chloupky i pleť a řekneme na rovinu, kterou metodou chloupky zmizí natrvalo, za kolik sezení a za kolik peněz.',
        'fly':'Konzultace zdarma'},
 'en': {'kicker':'Free', 'h':'Consultation first, course second',
        'p':'Laser clears dark hair fast. It cannot see light, grey or vellus hair — that is what electrolysis is for. At the consultation we look at your hair and skin and tell you straight which method will remove the hair for good, how many sessions it takes and what it costs.',
        'li':['We assess your hair and skin type and work out the course for your parameters',
              'We name the number of sessions and the exact sum — before you pay for anything',
              'If laser is not right for you, we say so and offer what will actually work'],
        'p_electro':'Electrolysis removes hair of any colour and type — light, grey and vellus hair that laser cannot see. Not every area needs it, though: in some places laser works faster and costs less. At the consultation we look at your hair and skin and tell you straight which method will remove the hair for good, how many sessions it takes and what it costs.',
        'fly':'Free consultation'},
 'es': {'kicker':'Gratis', 'h':'Primero la consulta, después el tratamiento',
        'p':'El láser retira rápido el vello oscuro. El vello rubio, canoso y fino no lo ve: de eso se ocupa la electrólisis. En la consulta valoramos tu vello y tu piel y te decimos con claridad con qué método el vello se va para siempre, en cuántas sesiones y por cuánto dinero.',
        'li':['Valoramos el tipo de vello y de piel y calculamos el tratamiento según tus parámetros',
              'Te damos el número de sesiones y la cifra exacta, antes de que pagues nada',
              'Si el láser no te conviene, te lo decimos y te proponemos lo que sí funciona'],
        'p_electro':'La electrólisis elimina vello de cualquier color y tipo: rubio, canoso y fino, el que el láser no ve. Pero no todas las zonas la necesitan: en algunas el láser funciona más rápido y sale más barato. En la consulta valoramos tu vello y tu piel y te decimos con claridad con qué método el vello se va para siempre, en cuántas sesiones y por cuánto dinero.',
        'fly':'Consulta gratuita'},
}


def consult_block(lang, city, key='laser'):
    """Заметный блок про бесплатную консультацию: подбираем метод до курса."""
    c = CONSULT[lang]
    para = c['p_electro'] if key == 'electro' else c['p']
    return ('\n<section class="conscta"><div class="wrap"><div class="cons-in">'
            '<span class="cons-kicker">%s</span><h2>%s</h2><p>%s</p>'
            '<ul class="cons-list">%s</ul>'
            '<div class="cta-row">'
            '<a class="btn btn-gold" href="%s" data-book>%s</a>%s</div>'
            '</div></div></section>'
            % (e(c['kicker']), e(c['h']), e(para),
               ''.join('<li>%s</li>' % e(x) for x in c['li']),
               book_href(lang, city), e(CTABAND[lang]['cta']), wa_btn(lang, city)))


def gallery_block(svc, lang, alt=''):
    """Несколько кадров услуги в ряд — чтобы страница не была только текстом.

    В списке могут стоять и фотографии, и короткие видео (.mp4): видео
    подгружается и запускается само, когда ряд подъезжает к экрану.
    """
    gs = svc.get('gallery') or []
    if not gs:
        return ''
    pics = ''
    has_video = False
    for g in gs:
        src = g.get('src', '') if isinstance(g, dict) else g
        poster = g.get('poster', '') if isinstance(g, dict) else ''
        if not src:
            continue
        if src.endswith('.mp4'):
            has_video = True
            pics += ('<figure><video muted loop playsinline preload="none" aria-hidden="true"'
                     ' tabindex="-1" data-vband="%s"%s></video></figure>'
                     % (e(src), (' poster="%s"' % e(poster)) if poster else ''))
        else:
            pics += ('<figure><picture><source srcset="%s" type="image/webp">'
                     '<img src="%s" alt="%s" loading="lazy" width="760" height="760">'
                     '</picture></figure>'
                     % (e(src.replace('.jpg', '.webp')), e(src), e(alt)))
    if not pics:
        return ''
    return ('\n<section class="tint"><div class="wrap"><div class="gal%s">%s</div></div></section>'
            % (' gal-v' if has_video else '', pics))


def proc_blocks(key, city, lang):
    """Описания процедур раздела — с собственными ссылками на каждую."""
    u = PROC_UI[lang]
    items = proc_list(key, city, lang)
    if not items:
        return ''
    out = ''
    for sub in PROC_SUBS:
        part = [it for it in items if it['sub'] == sub['key']]
        title = (sub.get('title') or {}).get(lang)
        if not part or not title:
            continue
        out += '<h3 class="proc-sub">%s</h3>' % e(title)
        for it in part:
            # каждая процедура раскрывается по клику: список читается, а не сливается в полотно
            out += ('<details class="proc" id="p-%s">'
                    '<summary><span class="proc-name">%s</span>'
                    '<span class="proc-meta">%s</span></summary>'
                    '<div class="proc-in"><p class="lead">%s</p>%s'
                    '<div class="more-list"><a href="%s" data-book>%s</a>'
                    '<a href="%s" target="_blank" rel="noopener" data-wa>%s</a>'
                    '<a href="/%s/%s/%s">%s</a></div></div></details>'
                    % (it['slug'], e(it['title'][lang]), e(proc_meta(it, city, lang)),
                       e((it.get('lead') or {}).get(lang, '')), proc_body(it, lang),
                       book_href(lang, city), e(HERO[lang]['cta']),
                       wa_book(lang, city, it['title'][lang]), e(WA_BOOK[lang]['btn']),
                       lang, city, proc_rel(it), e(u['own'])))
    return ('<section class="alt"><div class="wrap procs">'
            '<div class="sec-head"><h2>%s</h2></div>%s</div></section>'
            % (e(u['descTitle']), out))


def css():
    return """
:root{
  --navy:#101B52; --navy-deep:#0B1340; --navy-light:#18275F;
  --gold:#D6B57D; --gold-light:#F2DDD0; --gold-dark:#7F6031;
  /* логотип планшета: золото с бликом, а не плоская заливка */
  --gold-grad:linear-gradient(90deg,#AE9675 0%,#C4A77C 8%,#D6B57D 16%,#E5C895 33%,#F3DAB0 49%,#DBBF92 66%,#CCAF80 74%,#D6B57D 91%,#DEBB7C 100%);
  --accent:#F2B5E8;            /* розовый из сторис — на кнопках и активных элементах */
  --accent-ink:#0B1340;
  --cta:#E8C6B0; --cta-ink:#0B1340;   /* кнопка записи: один цвет на всём сайте */
  --accent-10:rgba(242,181,232,.12); --accent-20:rgba(242,181,232,.2);
  --accent-30:rgba(242,181,232,.32);
  --gold-ui:#E8C6B0;           /* розовое золото: тёплое, но без желтизны */
  --blush:#F8EDE6;             /* тот же фон, что на главной: чередование секций */
  --lilac:#FFFFFF;             /* второй фон чередования — белый */
  --rose:#F8EDE6;              /* фон секций главной */
  --rose-line:rgba(212,184,150,.48);
  --cream:#FAF6EF; --cream-deep:#F1EADC;
  --ink:#080F30; --muted:#3D4762; --line:#E4DCCB;
  --line-gold:rgba(212,184,150,.55);
  --max:1120px;
  --surface:#fff; --sblur:none;
}
*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
body{font-family:'Jost',system-ui,sans-serif;color:var(--ink);background:var(--cream);
     font-size:17px;line-height:1.55;-webkit-font-smoothing:antialiased}
h1,h2,h3{font-family:'Cormorant Garamond',Georgia,serif;font-weight:600;line-height:1.12;letter-spacing:-.01em}
a{color:inherit}
img{max-width:100%}
.wrap{max-width:var(--max);margin:0 auto;padding:0 20px}

/* ─── шапка: верхняя строка + строка навигации ─── */
.top{position:sticky;top:0;z-index:50;background:var(--navy);color:#fff;
     border-bottom:1px solid rgba(226,193,120,.4)}
/* панель из планшета: размытие и светлая фаска по краю; без поддержки — сплошной синий */
@supports ((-webkit-backdrop-filter:blur(1px)) or (backdrop-filter:blur(1px))){
  .top{background:rgba(11,19,64,.72);
       -webkit-backdrop-filter:blur(34px) saturate(1.6);
       backdrop-filter:blur(34px) saturate(1.6);
       box-shadow:inset 0 1px 1px -1px rgba(255,255,255,.62),
                  inset 0 22px 40px -34px rgba(255,255,255,.35),
                  0 24px 60px -30px rgba(2,5,22,.55)}
}
.top-in{display:flex;align-items:center;gap:14px;height:62px}
/* логотип рисуем двумя слоями одной маски: имя золотом, подпись белым */
.brand{position:relative;display:block;width:100px;height:47px;flex-shrink:0;text-decoration:none}
.brand span{position:absolute;left:0;width:100%;
            -webkit-mask:url(/assets/logo.svg) no-repeat 0 0/100% auto;
            mask:url(/assets/logo.svg) no-repeat 0 0/100% auto}
.brand .brand-top{top:0;height:35px;background:var(--gold-grad)}
.brand .brand-sub{top:35px;height:12px;background:#fff;
           -webkit-mask-position:0 -35px;mask-position:0 -35px}
.top-sp{flex:1}
.langs{display:flex;gap:2px}
.langs a{display:block;padding:5px 8px;font-size:12.5px;letter-spacing:.06em;
         text-decoration:none;color:#CFC9E6;border-radius:999px}
.langs a[aria-current]{background:var(--gold-ui);color:var(--navy-deep)}
.socs{display:flex;align-items:center;gap:3px}
.soc{display:flex;align-items:center;justify-content:center;width:30px;height:30px;
   border-radius:999px;color:var(--gold-ui);transition:.15s}
.soc svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.6;
   stroke-linecap:round;stroke-linejoin:round}
.soc:hover{background:rgba(255,255,255,.12);color:#fff}
.soc-whatsapp:hover{color:#5BD066}
.soc-viber:hover{color:#B49CE6}
.soc-telegram:hover{color:#5CC2F0}
.soc-instagram:hover{color:var(--accent)}
@media(max-width:860px){.soc{width:27px;height:27px}.soc svg{width:17px;height:17px}}
.top-tel{font-size:14.5px;text-decoration:none;white-space:nowrap;color:#fff}
/* планшет: телефон и кнопка записи вместе в шапку не влезали — страница ехала вбок.
   Телефон убираем, он остаётся в подвале и на странице контактов, кнопка важнее */
@media(min-width:721px) and (max-width:900px){.top-tel{display:none}.top-in{gap:10px}}
.nav-row{border-top:1px solid rgba(226,193,120,.35)}
.mainnav{display:flex;flex-wrap:wrap;gap:2px}
.mainnav::-webkit-scrollbar{display:none}
/* видно, где находится фокус при переходе по Tab — иначе клавиатурой не сориентироваться */
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,
textarea:focus-visible,summary:focus-visible,[tabindex]:focus-visible{
   outline:2px solid var(--gold-ui);outline-offset:2px;border-radius:3px}
.skip{position:absolute;left:-9999px;top:0;z-index:140;background:#fff;color:var(--navy-deep);
   padding:11px 18px;border-radius:0 0 10px 0;font-size:15px;text-decoration:none;
   box-shadow:0 6px 18px rgba(16,27,82,.18)}
.skip:focus{left:0}
.crumb{background:var(--surface);border-bottom:1px solid var(--line)}
.reviewed{background:var(--cream);border-top:1px solid var(--line)}
.reviewed p{margin:0;padding:14px 0;font-size:14px;color:var(--muted)}
.reviewed a{color:var(--gold-dark)}
.crumb ol{display:flex;flex-wrap:wrap;align-items:center;gap:7px;list-style:none;
   margin:0;padding:10px 0;font-size:13.5px;color:var(--muted)}
.crumb li{display:flex;align-items:center;gap:7px}
.crumb li+li::before{content:"\203A";opacity:.55}
.crumb a{color:inherit;text-decoration:none}
.crumb a:hover{color:var(--gold-dark)}
.crumb [aria-current]{color:var(--ink)}
@media(max-width:560px){/* длинная цепочка на телефоне едет в строку, а не в три этажа */
  .crumb ol{font-size:12.5px;gap:5px;flex-wrap:nowrap;overflow-x:auto;
     scrollbar-width:none;-webkit-overflow-scrolling:touch}
  .crumb ol::-webkit-scrollbar{display:none}
  .crumb li{white-space:nowrap}.crumb li+li::before{opacity:.45}}
.mainnav a{padding:12px 14px;font-size:15.5px;text-decoration:none;white-space:nowrap;
           color:#fff;border-bottom:2px solid transparent;transition:color .15s}
.mainnav a:hover{color:var(--gold-ui)}
.mainnav a[aria-current]{border-bottom-color:var(--gold-ui);font-weight:500}
.city-sw{padding:5px 11px;border:1px solid var(--gold-ui);border-radius:999px;
         font-size:13px;text-decoration:none;white-space:nowrap;background:transparent;
         color:var(--gold-ui)}
.city-sw span{color:var(--gold)}

.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;
     padding:13px 24px;border-radius:7px;border:1.5px solid var(--navy);background:var(--navy);
     color:#fff;font:inherit;font-size:15.5px;text-decoration:none;cursor:pointer;
     transition:opacity .15s}
.btn:hover{opacity:.87}
.btn-sm{padding:9px 16px;font-size:14px}
.btn-ghost{background:transparent;color:var(--navy);border-color:var(--accent)}
.hero .btn-ghost{border-color:var(--gold-ui)}
.btn-ghost:hover{border-color:var(--navy);opacity:1}
.btn-gold{background:var(--cta);border-color:var(--cta);color:var(--cta-ink)}
.top .btn{background:var(--gold-ui);border-color:var(--gold-ui);color:var(--navy-deep)}
.dark .btn-gold{background:var(--cta);border-color:var(--cta);
                                color:var(--cta-ink)}
.band .btn-gold:hover,.top .btn:hover{opacity:.9}

/* ─── первый экран: тёмный, в цвет логотипа ─── */
.hero{position:relative;overflow:hidden;padding:56px 0 46px;color:#fff;
      background-color:var(--navy);
      background-image:linear-gradient(168deg,rgba(30,22,112,.62) 0%,rgba(16,27,82,.72) 46%,
        rgba(11,19,64,.90) 100%),url(/assets/photos/hero-bg.jpg);
      background-image:linear-gradient(168deg,rgba(30,22,112,.62) 0%,rgba(16,27,82,.72) 46%,
        rgba(11,19,64,.90) 100%),
        image-set(url(/assets/photos/hero-bg.webp) type("image/webp"),
                  url(/assets/photos/hero-bg.jpg) type("image/jpeg"));
      background-size:cover,cover;background-position:center,58% 34%;
      background-repeat:no-repeat,no-repeat}
@media(max-width:430px){
  .top-in{padding-left:14px;padding-right:14px;gap:7px 8px}
  .langs a{padding:5px 4px;font-size:11px}
  .socs{gap:6px}
  .soc{width:29px;height:29px;border-radius:9px}
  .soc svg{width:16px;height:16px}
  .city-sw{font-size:11.5px;padding:5px 8px}
  /* на узком экране языки и мессенджеры не помещаются в одну строку —
     мессенджеры уводим в свою строку по центру */
  .socs{flex:1 0 100%;justify-content:center;border-top:0;padding-top:2px}
  .mainnav a.nav-a{font-size:13.5px;padding:11px 2px}
}
@media(max-width:720px){
  .hero{background-image:linear-gradient(176deg,rgba(16,27,82,.80) 0%,rgba(16,27,82,.72) 34%,
          rgba(11,19,64,.52) 72%,rgba(11,19,64,.60) 100%),url(/assets/photos/hero-bg-m.jpg);
        background-image:linear-gradient(176deg,rgba(16,27,82,.80) 0%,rgba(16,27,82,.72) 34%,
          rgba(11,19,64,.52) 72%,rgba(11,19,64,.60) 100%),
          image-set(url(/assets/photos/hero-bg-m.webp) type("image/webp"),
                    url(/assets/photos/hero-bg-m.jpg) type("image/jpeg"));
        background-position:center,center 28%}
}
.hero::before{content:'';position:absolute;top:-240px;right:-180px;width:620px;height:620px;
      border-radius:50%;pointer-events:none;
      background:radial-gradient(circle,rgba(212,184,150,.26) 0%,rgba(212,184,150,0) 68%)}
.hero::after{content:'';position:absolute;left:0;right:0;bottom:0;height:2px;background:var(--gold)}
.hero .wrap{position:relative;z-index:1}
.hero-grid{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:clamp(24px,4vw,48px);
   align-items:center}
.hero-pic{margin:0;position:relative;display:flex;flex-direction:column;align-items:center;
   justify-content:center;gap:18px;padding:clamp(18px,3vw,30px) 8px}
.hero-mark{position:relative;width:260px;height:123px}
.hero-mark span{position:absolute;left:0;width:100%;
   -webkit-mask:url(/assets/logo.svg) no-repeat 0 0/100% auto;
   mask:url(/assets/logo.svg) no-repeat 0 0/100% auto}
.hero-mark .m-top{top:0;height:91px;background:var(--gold-grad)}
.hero-mark .m-sub{top:91px;height:32px;background:#fff;
   -webkit-mask-position:0 -91px;mask-position:0 -91px}
.hero-pic figcaption{font-size:13.5px;letter-spacing:.18em;text-transform:uppercase;
   color:var(--gold-ui);text-align:center}
@media(max-width:980px){.hero-grid{grid-template-columns:1fr}
   .hero-pic{max-width:420px;margin-inline:auto;order:2}}
@media(min-width:981px){
  .hero-grid{grid-template-columns:1fr;justify-items:center;text-align:center;gap:10px}
  .hero-pic{order:-1;padding:0 0 6px}
  .hero-mark{width:208px;height:98px}
  .hero-mark .m-top{height:73px}
  .hero-mark .m-sub{top:73px;height:25px;-webkit-mask-position:0 -73px;mask-position:0 -73px}
  .hero-grid>div{max-width:50em;width:100%}
  .hero .h1-seo,.hero .slogan,.hero .lead{margin-inline:auto}
  .hero .cta-row,.hero .proof,.hero .where{justify-content:center;text-align:center}
  .hero .proof{flex-direction:column;gap:12px}
}
@media(max-width:420px){.hero-mark{width:200px;height:95px}
   .hero-mark .m-top{height:70px}
   .hero-mark .m-sub{top:70px;height:25px;-webkit-mask-position:0 -70px;mask-position:0 -70px}}
.hero-sm{padding:42px 0 30px}
.kicker{font-size:12.5px;letter-spacing:.16em;text-transform:uppercase;color:var(--gold-ui);
        margin-bottom:14px}
.kicker a{color:var(--gold-ui)}
.hero h1{font-size:clamp(30px,6vw,52px);margin-bottom:18px;max-width:17em;color:#fff}
.hero-sm h1{font-size:clamp(36px,7.2vw,60px);letter-spacing:-.02em}
.hero .h1-seo{font-family:'Jost',sans-serif;font-size:15px;font-weight:500;letter-spacing:.14em;
        text-transform:uppercase;color:var(--gold-ui);margin-bottom:16px;max-width:30em;
        line-height:1.55}
.hero .slogan{font-family:'Cormorant Garamond',Georgia,serif;font-weight:600;line-height:1.14;
        letter-spacing:-.01em;font-size:clamp(27px,4.2vw,40px);margin-bottom:18px;max-width:20em;color:#fff}
.hero .slogan .g{color:var(--gold-ui)}
.hero .lead{font-size:clamp(17px,2.4vw,20px);color:#CFC9E6;max-width:32em;margin-bottom:26px}
.hero .free{color:var(--gold-ui);border-color:rgba(232,198,176,.45);background:rgba(255,255,255,.06)}
.hero .btn-gold{background:var(--gold-ui);border-color:var(--gold-ui);color:var(--navy-deep)}
.hero .btn-ghost{background:transparent;color:var(--gold-ui);border-color:var(--gold-ui)}
.hero .btn-ghost:hover{background:rgba(212,184,150,.14)}
.fact{display:flex;align-items:baseline;gap:7px;padding:9px 15px;background:var(--surface);
      color:var(--ink);border:1px solid var(--line);border-radius:999px;font-size:14.5px}
.fact b{font-family:'Cormorant Garamond',serif;font-size:19px;font-weight:600}
.cta-row{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin-bottom:26px}
/* бесплатная консультация — главный аргумент, поэтому не серая строка, а плашка */
.free{display:inline-flex;align-items:center;gap:7px;font-size:14px;color:var(--muted);
      border:1px solid var(--line-gold);border-radius:999px;padding:5px 14px}
.free::before{content:'';flex:0 0 auto;width:15px;height:15px;border-radius:50%;
      background:var(--gold-ui);
      -webkit-mask:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><path d='M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z'/></svg>") center/13px no-repeat;
      mask:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><path d='M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z'/></svg>") center/13px no-repeat}
.band-p2{color:#CFC9E6;max-width:40em;margin-top:-10px;margin-bottom:22px;font-size:15px}
.proof{display:flex;flex-wrap:wrap;align-items:center;gap:18px 26px;
       padding-top:22px;border-top:1px solid rgba(212,184,150,.3)}
.stars{color:#7F6031;letter-spacing:.08em}
.hero-badge{display:inline-flex;align-items:center;gap:13px;padding:10px 22px 10px 12px;
            background:rgba(255,255,255,.1);backdrop-filter:blur(12px);
            border:1px solid var(--gold-ui);border-radius:60px;
            box-shadow:0 10px 30px -13px rgba(2,5,22,.35)}
.hero-badge-avatars{display:flex;flex-shrink:0}
.hero-badge-avatars img{width:38px;height:38px;border-radius:50%;object-fit:cover;
            border:2px solid var(--gold-light);margin-left:-12px;background:var(--navy-light)}
.hero-badge-avatars img:first-child{margin-left:0}
.hero-badge-text{line-height:1.12}
.hero-badge-num{display:block;font-family:'Cormorant Garamond',serif;font-size:30px;
            font-weight:600;color:var(--gold-ui)}
.hero-badge-lbl{display:block;font-size:12.5px;color:#E7E2FB;letter-spacing:.02em}
.proof-side{display:flex;flex-direction:column;gap:7px}
.proof-years{font-size:14px;color:#CFC9E6}
.proof-years b{font-family:'Cormorant Garamond',serif;font-size:21px;color:var(--gold-ui)}
.rev-trust{display:inline-flex;align-items:center;gap:10px;text-decoration:none}
.rev-trust-stars{color:#7F6031;letter-spacing:2px;font-size:17px}
.rev-trust-text{color:var(--navy);font-size:14.5px;font-weight:500;
            border-bottom:1px solid var(--navy)}
.hero .rev-trust-text{color:#fff;border-bottom-color:var(--gold-ui)}
.hero .rev-trust-stars{color:var(--gold)}
.sec-head+.rev-trust{margin:-14px 0 22px}
.alt .rev-trust-text{color:var(--navy)}
.where{margin-top:20px;font-size:14.5px;color:#CFC9E6}
.where a{color:var(--gold-ui);text-underline-offset:3px}
.dirs{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin-bottom:26px}
.dir{padding:16px 18px;background:rgba(255,255,255,.07);border:1px solid rgba(212,184,150,.45);
     border-radius:16px;text-decoration:none;display:block;transition:border-color .15s,background .15s}
.dir:hover{border-color:var(--gold);background:rgba(255,255,255,.12)}
.dir b{display:block;font-family:'Cormorant Garamond',serif;font-size:24px;font-weight:600;color:#fff}
.dir span{display:block;font-size:14px;color:#CFC9E6;margin:3px 0 8px}
.dir em{font-style:normal;font-size:15.5px;color:var(--gold)}

/* ─── секции ─── */
section{padding:50px 0}
.sec-head{margin-bottom:30px}
.sec-head h2{font-size:clamp(32px,5.4vw,48px);margin-bottom:10px;letter-spacing:-.015em}
.sec-head h2::before{content:'';display:block;width:54px;height:3px;border-radius:2px;
                     background:var(--accent);margin-bottom:16px}
.dark .sec-head h2::before{background:var(--accent)}
.band h2::before{background:var(--gold-ui)}
.sec-head p{color:var(--muted);max-width:34em}
.alt{background:var(--surface);border-block:1px solid var(--line)}
.tint{background:var(--blush);border-block:1px solid var(--line)}
.tint .card,.tint .ptable,.tint .studio,.tint .prod,.tint .mate,.tint .svc-card,
.tint .offer,.tint .course{background:var(--surface)}
.lilac{background:var(--lilac);border-block:1px solid var(--line)}
.rose{background:var(--rose);border-block:1px solid var(--rose-line)}
.rose .card,.rose .offer,.rose .rev,.rose .studio{background:var(--surface)}
.rose .rev{border-color:var(--rose-line)}
.rose .btn-gold{background:var(--cta);border-color:var(--cta);color:var(--cta-ink)}
.rose .btn-ghost{color:var(--navy);border-color:var(--navy)}
.rose-photo{position:relative;background-color:var(--rose)}
.rose-photo::before{content:'';position:absolute;inset:0;pointer-events:none;
   background-image:linear-gradient(180deg,rgba(248,237,230,.88),rgba(248,237,230,.93)),
     url(/assets/photos/why-bg.jpg);
   background-image:linear-gradient(180deg,rgba(248,237,230,.88),rgba(248,237,230,.93)),
     image-set(url(/assets/photos/why-bg.webp) type("image/webp"),
               url(/assets/photos/why-bg.jpg) type("image/jpeg"));
   background-size:cover,cover;background-position:center,center center;
   background-repeat:no-repeat,no-repeat}
.rose-photo>.wrap{position:relative;z-index:1}
.lilac .card,.lilac .ptable,.lilac .studio,.lilac .prod,.lilac .mate,.lilac .svc-card,
.lilac .offer,.lilac .course{background:var(--surface)}

/* шаги */
.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:16px}
.step{padding:22px;background:var(--cream);border:1px solid var(--line);border-radius:16px}
.step-n{font-family:'Cormorant Garamond',serif;font-size:30px;color:var(--gold-dark);line-height:1}
.step h3{font-size:19px;margin:10px 0 7px}
.step p{font-size:14.5px;color:var(--muted)}

/* услуги */
.svc{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px}
.svc-card{background:var(--surface);border:1px solid var(--line);border-radius:18px;overflow:hidden;
          display:flex;flex-direction:column}
.alt .svc-card{background:var(--cream)}
.svc-card img{width:100%;aspect-ratio:4/3;object-fit:cover;display:block;background:var(--navy-light)}
.svc-body{padding:20px;display:flex;flex-direction:column;flex:1}
.svc-body h3{font-size:22px;margin-bottom:8px}
.svc-body p{font-size:14.5px;color:var(--muted);flex:1}
.svc-foot{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:16px}
.svc-price{font-family:'Cormorant Garamond',serif;font-size:21px}
.more-list{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}
.more-list span.more-flat{padding:8px 15px;background:var(--surface);border:1px solid var(--line);
   border-radius:999px;font-size:14.5px;color:var(--muted)}
.more-list a{padding:8px 15px;background:var(--surface);border:1px solid var(--line);border-radius:999px;
             font-size:14.5px;text-decoration:none}

/* цены */
.ptable{background:var(--surface);border:1px solid var(--line-gold);border-radius:18px;overflow:hidden}
.alt .ptable{background:var(--cream)}
.prow{display:flex;justify-content:space-between;gap:16px;padding:13px 18px;
      border-bottom:1px solid var(--cream-deep);font-size:15.5px}
.prow:last-child{border-bottom:0}
.prow span:last-child{font-family:'Cormorant Garamond',serif;font-size:19px;white-space:nowrap}

/* на телефоне карточка услуги — строка со значком, а не экран на каждую */
@media(max-width:720px){
  .svc{gap:10px}
  .svc-card{flex-direction:row;align-items:stretch;border-radius:16px}
  .svc-card img{width:104px;min-width:104px;height:auto;aspect-ratio:auto;align-self:stretch}
  .svc-body{padding:13px 14px}
  .svc-body h3{font-size:18.5px;margin-bottom:4px;line-height:1.15}
  .svc-body p{font-size:13.5px;line-height:1.45;flex:none;display:-webkit-box;
     -webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
  .svc-body{justify-content:center}
  .svc-foot{margin-top:10px;gap:8px}
  .svc-price{font-size:18px}
  .svc-foot .btn-sm{padding:7px 12px;font-size:13px}
}
.pcols{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px}
.pcol h3{font-size:22px;margin-bottom:12px}

/* отзывы */
.smap{margin:14px 0 4px;border-radius:16px;overflow:hidden;border:1px solid var(--line)}
.smap iframe{display:block;width:100%;height:220px;border:0}
.rev-car{position:relative}
.rc-track{display:flex;gap:16px;overflow-x:auto;scroll-snap-type:x mandatory;
  scroll-behavior:smooth;padding:2px 2px 10px;scrollbar-width:none;-ms-overflow-style:none}
.rc-track::-webkit-scrollbar{display:none}
.rc-track .rev{flex:0 0 320px;scroll-snap-align:start;margin:0;display:flex;flex-direction:column}
.rc-track .rev p{flex:1}
.rc-btn{position:absolute;top:50%;transform:translateY(-50%);width:40px;height:40px;
  border-radius:50%;border:1px solid var(--line-gold);background:#fff;color:var(--navy);
  font-size:22px;line-height:1;cursor:pointer;display:flex;align-items:center;
  justify-content:center;box-shadow:0 4px 14px rgba(16,27,82,.08);z-index:2}
.rc-btn:hover{border-color:var(--accent);background:var(--rose)}
.rc-btn[disabled]{opacity:.35;cursor:default}
.rc-prev{left:-14px}
.rc-next{right:-14px}
@media(max-width:900px){.rc-btn{display:none}.rc-track .rev{flex-basis:82vw}}
.revs{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px}
.rev{padding:22px;background:var(--cream);border:1px solid var(--line);border-radius:16px}
.rev p{font-size:15.5px;margin:10px 0 12px}
.rev cite{font-style:normal;font-size:13.5px;color:var(--muted)}

/* FAQ */
.faq{max-width:760px}
.faq details{border-bottom:1px solid var(--line)}
.faq summary{padding:17px 0;cursor:pointer;font-size:17px;list-style:none;
             display:flex;justify-content:space-between;gap:16px;align-items:center}
.faq summary::-webkit-details-marker{display:none}
.faq summary::after{content:'+';color:var(--gold-dark);font-size:22px;line-height:1}
.faq details[open] summary::after{content:'–'}
.faq .ans{padding:0 0 17px;color:var(--muted);font-size:15.5px}

/* контакты */
.studios{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px}
.studio{background:var(--surface);border:1px solid var(--line-gold);border-radius:18px;padding:26px}
.alt .studio{background:var(--cream)}
.studio h2{font-size:24px;margin:0 0 14px}
.studio dl{display:grid;grid-template-columns:auto 1fr;gap:9px 16px;font-size:15px;margin-bottom:20px}
.studio dt{color:var(--muted)}
.studio a{text-underline-offset:3px}
@media(max-width:720px){
  /* телефон, почта и Instagram — это то, по чему реально тыкают пальцем */
  .studio dd a,.foot-studio a,.shop-brands a{display:inline-block;padding:6px 0;min-height:30px;line-height:1.5}
  .shop-brands a{padding:6px 2px}
}
.studio-cta{display:flex;flex-wrap:wrap;gap:10px}

/* блок записи */
.band{background:var(--navy);color:#fff;border:0}
.band h2{font-size:clamp(28px,5vw,42px);margin-bottom:10px}
.band p{color:#CFC9E6;max-width:34em;margin-bottom:22px}
.band .btn-gold{background:var(--cta);border-color:var(--cta);color:var(--cta-ink)}
.band .btn-ghost{color:var(--cta);border-color:var(--cta)}
.band h2{color:var(--gold-light)}
.band .b-meta{margin-top:20px;font-size:14.5px;color:#CFC9E6;line-height:1.9}
.band .b-meta a{color:var(--gold-ui)}

/* фото-полоса: студийный кадр под навью, золото сверху текста */
.photo-band{position:relative;background:var(--navy-deep);color:#fff;border:0;overflow:hidden}
.photo-band::before{content:"";position:absolute;inset:0;background-image:var(--pb-img);
   background-image:image-set(var(--pb-img-w) type("image/webp"),var(--pb-img) type("image/jpeg"));
   background-size:cover;background-position:center 28%;
   filter:grayscale(.2) contrast(1.06) brightness(.72) saturate(.92);opacity:.62}
.photo-band::after{content:"";position:absolute;inset:0;
   background:linear-gradient(104deg,var(--navy-deep) 6%,rgba(11,19,64,.88) 42%,rgba(11,19,64,.30) 100%)}
.photo-band>.wrap{position:relative;z-index:2;padding-block:clamp(58px,8vw,92px)}
.pb-in{max-width:34em}
.pb-kicker{font-size:12.5px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;
   color:var(--gold-ui);margin-bottom:12px}
.photo-band h2{font-family:'Cormorant Garamond',serif;font-weight:600;
   font-size:clamp(28px,4.6vw,42px);line-height:1.12;color:#fff;margin-bottom:12px}
.photo-band p{color:#E4DFF3;margin-bottom:22px}
.photo-band .btn-gold{background:var(--cta);border-color:var(--cta);color:var(--cta-ink)}
.photo-band .free{color:#CFC9E6}
@media(max-width:700px){.photo-band::before{background-position:62% 22%;opacity:.5}
   .photo-band::after{background:linear-gradient(180deg,rgba(11,19,64,.80),rgba(11,19,64,.94))}}

/* текст + фото в две колонки */
.split{display:grid;grid-template-columns:1.02fr .98fr;gap:clamp(24px,4vw,44px);align-items:center}
.split-rev .split-txt{order:2}
.split-img{margin:0}
.split-img img{display:block;width:100%;height:auto;max-height:540px;object-fit:cover;
   border-radius:18px;border:1px solid var(--line-gold);box-shadow:0 18px 46px -19px rgba(16,27,82,.14)}
.split-txt h2{font-family:'Cormorant Garamond',serif;font-weight:600;
   font-size:clamp(25px,3.6vw,34px);line-height:1.15;margin-bottom:12px}
.split-txt p{margin-bottom:12px}
.split-txt ul{list-style:none;margin:16px 0 0;padding:0}
.split-txt li{position:relative;padding-left:20px;margin-bottom:9px;line-height:1.6}
.split-txt li::before{content:"";position:absolute;left:0;top:10px;width:8px;height:8px;
   border-radius:50%;background:var(--accent)}
.dark .split-txt h2{color:#fff}
.dark .split-txt p,.dark .split-txt li{color:#E4DFF3}
.dark .split-txt li::before{background:var(--gold-ui)}
@media(max-width:820px){.split{grid-template-columns:1fr}.split-rev .split-txt{order:0}}

/* перечень услуг на главной */
.svc-list{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}
@media(min-width:1024px){.svc-list{grid-template-columns:none;grid-auto-flow:column;
   grid-auto-columns:minmax(0,1fr);gap:10px}
  .svc-list b{font-size:19px}
  .svc-list a,.svc-list div{padding:14px 15px}}
.dark-photo{position:relative;background-color:var(--navy)}
.dark-photo::before{content:'';position:absolute;inset:0;pointer-events:none;
   background-image:linear-gradient(170deg,rgba(16,27,82,.84),rgba(11,19,64,.90)),
     url(/assets/photos/what-bg.jpg);
   background-image:linear-gradient(170deg,rgba(16,27,82,.84),rgba(11,19,64,.90)),
     image-set(url(/assets/photos/what-bg.webp) type("image/webp"),
               url(/assets/photos/what-bg.jpg) type("image/jpeg"));
   background-size:cover,cover;background-position:center,30% 32%;
   background-repeat:no-repeat,no-repeat}
.dark-photo>.wrap{position:relative;z-index:1}
.svc-list a,.svc-list div{display:block;padding:16px 18px;background:var(--surface);border:1px solid var(--line-gold);
   border-radius:16px;text-decoration:none;transition:border-color .15s}
.svc-list a:hover{border-color:var(--navy)}
.svc-list b{display:block;font-family:'Cormorant Garamond',serif;font-size:21px;font-weight:600;
   margin-bottom:4px}
.svc-list span{display:block;font-size:14px;color:var(--muted);line-height:1.45}
/* на синем: названия белым, подписи сиреневым, рамки розовым */
.dark .svc-list a,.dark .svc-list div{background:rgba(255,255,255,.06);
   border-color:var(--accent-30)}
.dark .svc-list a:hover{border-color:var(--accent);background:rgba(255,255,255,.11)}
.dark .svc-list b{color:#fff}
.dark .svc-list span{color:#CFC9E6}

/* выгодные предложения: розовое с синим */
.lilac .offer{border-top:3px solid var(--accent)}
.lilac .offer h3{color:var(--navy)}
.lilac .o-price b{color:var(--navy)}

/* тёмная секция в фирменном синем */
.dark{background:var(--navy);color:#fff;border:0}
.dark .sec-head h2{color:#fff}
.dark .sec-head p{color:#CFC9E6}
.dark .mini{background:rgba(255,255,255,.07);border-color:rgba(255,255,255,.16)}
.dark .mini h3{color:#fff}
.dark .mini .role{color:var(--gold-ui)}
.dark .ava{background:var(--navy-light)}
.dark .ava-let{background:var(--navy-light);color:var(--accent)}
.dark .more-list a{background:transparent;border-color:var(--accent);color:var(--accent)}
.dark .more-list a:hover{border-color:var(--gold);color:var(--gold)}

/* специалисты и аппараты на главной */
.team-mini{display:grid;grid-template-columns:repeat(auto-fit,minmax(172px,1fr));gap:12px}
.mini{background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.15);border-radius:18px;
   padding:0;overflow:hidden;display:flex;flex-direction:column;transition:border-color .15s}
.mini:hover{border-color:var(--accent)}
.alt .mini{background:var(--cream)}
.mini .ava{width:100%;height:auto;aspect-ratio:1/1;border-radius:0;object-fit:cover;
   display:block;margin:0}
.mini .ava-let{font-size:40px;aspect-ratio:1/1;width:100%;height:auto;border-radius:0}
.mini-body{padding:12px 13px 14px;display:flex;flex-direction:column;flex:1}
.mini h3{font-size:18px;margin-bottom:4px;line-height:1.15}
.mini .role{font-size:11px;letter-spacing:.08em;text-transform:uppercase;line-height:1.35;
   font-weight:600;color:var(--accent)}
.mini p{font-size:12.5px;line-height:1.45;margin-top:8px;color:#CFC9E6;
   display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
@media(max-width:520px){.team-mini{grid-template-columns:repeat(auto-fit,minmax(148px,1fr));gap:10px}
   .mini h3{font-size:16.5px}.mini p{-webkit-line-clamp:2}}
.eq .eq-tag{font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--gold-dark);margin-bottom:6px}
.eq h3{font-family:'Jost',sans-serif;font-weight:500;letter-spacing:.01em}
.eq-link{display:inline-block;margin-top:12px;font-size:14.5px;color:var(--navy);text-underline-offset:3px}

/* страница записи */
.bookwrap{display:flex;justify-content:center}
.bookframe{width:100%;max-width:540px;height:760px;border:1px solid var(--line);
           border-radius:18px;background:var(--surface);display:block;
           /* форма чужая, её цвета задаёт CleverBox/DiKiDi — уводим синий
              в наш индиго, не убивая читаемость */
           filter:hue-rotate(-24deg) saturate(.78) brightness(1.02)}
.booknote{margin:18px auto 0;max-width:680px;text-align:center}
.booklang{margin:0 auto 16px}
.booklang .btn{margin-top:10px}
.booknote a{color:var(--navy)}
@media(max-width:720px){.bookframe{height:640px;border-radius:16px}}

/* Новый год — ночное небо, снег, синий атлас */
.ny{--ny-ice:#CFE0F7;--ny-line:rgba(190,215,250,.26);
    position:relative;overflow:hidden;border:0;color:#fff;padding:0;
    background:radial-gradient(120% 90% at 84% 0%,rgba(66,98,160,.34) 0%,rgba(28,42,74,0) 64%),
               linear-gradient(100deg,#070D1A 0%,#0A1426 32%,#101B31 62%,#17213A 100%)}
/* снег: один тайл, двигаем transform — браузер считает это на видеокарте */
.proc-pix{padding:26px 0 0}
.proc-pix figure{margin:0}
.proc-pix img{display:block;width:100%;max-width:760px;height:auto;margin:0 auto;
  border-radius:18px;box-shadow:0 14px 34px rgba(8,15,48,.12)}
.ny-snow{position:absolute;inset:0;z-index:1;pointer-events:none;user-select:none;opacity:.95;
  background-repeat:repeat;background-size:320px 320px;
  background-image:
    radial-gradient(2.1px 2.1px at 28px 34px,#fff,transparent),
    radial-gradient(1.5px 1.5px at 148px 96px,rgba(255,255,255,.92),transparent),
    radial-gradient(1.2px 1.2px at 74px 188px,rgba(255,255,255,.8),transparent),
    radial-gradient(2.4px 2.4px at 236px 52px,rgba(255,255,255,.85),transparent),
    radial-gradient(1.3px 1.3px at 190px 254px,rgba(255,255,255,.78),transparent),
    radial-gradient(1.8px 1.8px at 292px 206px,rgba(255,255,255,.7),transparent),
    radial-gradient(1.1px 1.1px at 118px 290px,rgba(255,255,255,.75),transparent),
    radial-gradient(1.6px 1.6px at 12px 142px,rgba(255,255,255,.68),transparent),
    radial-gradient(1.4px 1.4px at 256px 132px,rgba(255,255,255,.6),transparent),
    radial-gradient(2px 2px at 96px 8px,rgba(255,255,255,.7),transparent);
  animation:ny-snow 19s linear infinite}
@keyframes ny-snow{from{transform:translate3d(0,0,0)}to{transform:translate3d(0,320px,0)}}
@media(prefers-reduced-motion:reduce){.ny-snow{animation:none}}
.ny-snow{top:-320px;bottom:auto;height:calc(100% + 320px)}
/* фотографии — отдельной колонкой во всю высоту секции, без рамок и без
   подложки под текстом: снимок остаётся снимком, текст лежит на чистом фоне */
.ny-grid{position:relative;z-index:2;display:grid;grid-template-columns:minmax(0,1fr)}
.ny-col{padding:50px 20px 56px;min-width:0}
.ny-in{max-width:680px}
.ny-pix{margin:0;display:grid;grid-template-columns:1fr 1fr;min-width:0}
.ny-pix picture{display:block;min-height:0;min-width:0}
.ny-pix img{display:block;width:100%;height:100%;object-fit:cover;min-height:0}
.ny-pix img:first-child,.ny-pix picture:first-child img{object-position:50% 26%}
.ny-pix picture:last-child img{object-position:50% 44%}
@media(max-width:979px){
  .ny-pix{height:clamp(220px,46vw,330px)}
}
@media(min-width:980px){
  .ny-grid{grid-template-columns:minmax(0,1fr) 38%}
  .ny-col{grid-column:1;grid-row:1;padding:58px 46px 62px;
          padding-left:max(20px,calc((100vw - var(--max)) / 2))}
  .ny-pix{grid-column:2;grid-row:1;grid-template-columns:1fr;grid-template-rows:1fr 1fr}
}
.ny-head{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin-bottom:20px}
.ny-label{font-family:'Jost',sans-serif;font-size:12.5px;letter-spacing:.28em;text-transform:uppercase;
          font-weight:600;color:#0A1736;padding:7px 16px;border-radius:999px;
          background:linear-gradient(100deg,#fff,#CFE0F7 55%,#9FC2F0)}
.ny-dates{font-size:14px;color:var(--ny-ice);border:1px solid var(--ny-line);
          padding:6px 15px;border-radius:999px;white-space:nowrap}
.ny-brand{margin-left:auto;font-style:italic;letter-spacing:.14em;font-size:13px;color:var(--ny-ice)}
.ny h2{font-family:'Jost',sans-serif;font-weight:500;text-transform:uppercase;line-height:1.18;
       font-size:clamp(23px,3.6vw,34px);letter-spacing:.01em;max-width:17em;color:#F2F7FF;
       background:linear-gradient(103deg,#fff 0%,#DCE9FB 38%,#9FC2F0 70%,#fff 100%);
       -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}
.ny h2::before{display:none}
.ny-lead{margin-top:14px;font-size:15.5px;color:var(--ny-ice);max-width:44em}
.ny-rows{margin-top:26px;border:1px solid var(--ny-line);border-radius:18px;padding:0 20px;
         background:rgba(8,18,46,.52);backdrop-filter:blur(3px)}
.ny-row{display:flex;flex-wrap:wrap;align-items:flex-start;justify-content:space-between;
        gap:14px 26px;padding:20px 0;border-bottom:1px solid var(--ny-line)}
.ny-row:last-child{border-bottom:0}
.ny-main{flex:1 1 250px;min-width:0}
.ny-row h3{font-family:'Jost',sans-serif;font-weight:500;text-transform:uppercase;font-size:16.5px;
           letter-spacing:.02em;color:#fff;margin-bottom:7px}
.ny-row h3 a{color:#fff;text-decoration:none;border-bottom:1px solid rgba(207,224,247,.45)}
.ny-row h3 a:hover{border-bottom-color:#fff}
.ny-row p{font-size:14.5px;color:var(--ny-ice);max-width:46em}
.ny-price{flex:0 0 auto;text-align:right;min-width:146px}
.ny-price b{display:block;font-family:'Jost',sans-serif;font-weight:600;line-height:1.1;color:#fff;
            font-size:clamp(23px,3.2vw,29px)}
.ny-price s{display:block;font-size:14px;color:rgba(207,224,247,.72);margin-top:2px}
.ny-save{display:inline-block;margin-top:7px;font-size:12.5px;font-weight:600;color:#0A1736;
         background:linear-gradient(100deg,#fff,#CFE0F7 60%,#A9CBF4);padding:2px 11px;border-radius:999px}
.ny-tiers{flex:1 1 340px;max-width:100%;margin:0;padding:0;list-style:none}
.ny-tiers li{display:flex;align-items:baseline;justify-content:space-between;gap:14px;
             padding:8px 0;border-top:1px dashed var(--ny-line)}
.ny-tiers li:first-child{border-top:0}
.ny-t-l{font-size:14px;color:var(--ny-ice)}
.ny-t-p{white-space:nowrap}
.ny-t-p b{font-family:'Jost',sans-serif;font-weight:600;font-size:18px;color:#fff}
.ny-t-p s{font-size:13px;color:rgba(207,224,247,.68);margin-left:7px}
.ny-terms{margin:22px 0;padding:16px 20px;border:1px solid var(--ny-line);border-radius:18px;
          background:rgba(255,255,255,.05)}
.ny-terms h3{font-family:'Jost',sans-serif;font-weight:500;text-transform:uppercase;font-size:12.5px;
             letter-spacing:.18em;color:var(--ny-ice);margin-bottom:9px}
.ny-terms ul{margin:0;padding-left:18px}
.ny-terms li{font-size:13.5px;color:var(--ny-ice);margin-bottom:5px}
.ny-cta{background:linear-gradient(100deg,#fff,#CFE0F7 58%,#A9CBF4);
        border-color:#CFE0F7;color:#0A1736;font-weight:600}
.ny-cta:hover{opacity:.9}
/* Сертификат под кнопкой акции: заполняет пустоту рядом с высоким фото. */
.ny-gift{display:block;margin-top:26px;padding:22px 24px 24px;
         border:1px solid var(--ny-line);border-radius:18px;
         background:rgba(255,255,255,.06)}
.ny-gift-tag{display:inline-block;padding:4px 12px;border-radius:999px;
             background:linear-gradient(100deg,#fff,#CFE0F7 58%,#A9CBF4);
             color:#0A1736;font-weight:600;font-size:13.5px;letter-spacing:.02em}
.ny-gift-kicker{display:block;margin-top:14px;font-size:12px;letter-spacing:.18em;text-transform:uppercase;color:var(--ny-ice)}
.ny-gift h3{font-family:'Cormorant Garamond',serif;font-weight:500;
            font-size:clamp(23px,2.6vw,29px);line-height:1.18;margin:6px 0 8px;color:#fff}
.ny-gift-rule{font-size:14.5px;line-height:1.6;color:var(--ny-ice);margin:0 0 16px}
.ny-gift-rows{list-style:none;margin:0 0 20px;padding:0;display:grid;gap:8px}
.ny-gift-rows li{display:flex;align-items:center;gap:10px;flex-wrap:wrap;
                 padding:10px 14px;border-radius:16px;background:rgba(255,255,255,.05);
                 font-size:15px;color:#fff}
.ny-gift-rows .gb-k{display:block;font-size:11.5px;letter-spacing:.14em;
                    text-transform:uppercase;color:var(--ny-ice);margin-bottom:2px}
.ny-gift-rows .gb-arrow{color:var(--ny-ice);font-size:17px}
.ny-gift-rows .gb-get{font-weight:600}
.ny-gift-cta{background:transparent;border-color:#CFE0F7;color:#fff}
.ny-gift-cta:hover{background:rgba(255,255,255,.1)}
@media(max-width:560px){.ny-gift{padding:18px 16px 20px}}
@media(max-width:720px){
  .ny{padding:46px 0 50px}
  .ny-rows{padding:0 14px}
  .ny-price{text-align:left;min-width:0}
}
/* на узком экране схема и её цена не помещаются в строку — переносим */
@media(max-width:560px){
  .ny-tiers li{flex-wrap:wrap;gap:2px 10px}
  .ny-t-l{flex:1 1 100%}
  .ny-t-p{margin-left:auto}
}

.gift{padding:58px 0 62px;background:var(--cream)}
.gift-grid{display:grid;grid-template-columns:minmax(0,320px) minmax(0,1fr);
   gap:34px;align-items:center}
/* Карточка сертификата наклоняется за курсором: перспектива живёт на обёртке,
   поворот — на самой карточке, блик и перелив — отдельными слоями сверху. */
.gift-card-lie{perspective:1100px}
.gift-card{--rx:0deg;--ry:0deg;--mx:0%;--my:0%;overflow:hidden;
   transition:transform 600ms cubic-bezier(.2,.8,.2,1),box-shadow 600ms cubic-bezier(.2,.8,.2,1)}
.gift-card.is-live{transform:rotateX(var(--rx)) rotateY(var(--ry));
   transition-duration:90ms;
   box-shadow:0 26px 54px -20px rgba(10,18,38,.5)}
.gift-card-light{position:absolute;inset:-50%;pointer-events:none;opacity:0;
   transition:opacity 260ms;
   background:radial-gradient(closest-side,rgba(255,232,208,.26),transparent 62%);
   transform:translate(var(--mx),var(--my))}
.gift-card.is-live .gift-card-light{opacity:1}
.gift-card-glint{position:absolute;left:0;top:-10%;width:34%;height:120%;
   pointer-events:none;opacity:0;
   background:linear-gradient(90deg,transparent,rgba(255,236,214,.3) 46%,
      rgba(255,236,214,.1) 62%,transparent)}
@media(prefers-reduced-motion:reduce){
   .gift-card,.gift-card.is-live{transform:none;transition:none}
   .gift-card-light,.gift-card-glint{display:none}
}
.gift-card{position:relative;margin:0;padding:30px 26px 26px;border-radius:18px;
   background:linear-gradient(145deg,#141C3A,#0A1226 65%);
   border:1px solid var(--gold-ui);display:flex;flex-direction:column;gap:18px;
   box-shadow:0 18px 40px -17px rgba(10,18,38,.18)}
.gift-card::after{content:"";position:absolute;inset:9px;border-radius:16px;
   border:1px solid rgba(201,168,106,.42);pointer-events:none}
.gift-card-mark{width:150px;height:71px;flex:none}
.gift-card-mark .m-top{height:53px}
.gift-card-mark .m-sub{top:53px;height:18px;-webkit-mask-position:0 -53px;mask-position:0 -53px}
.gift-card-ttl{font-family:'Cormorant Garamond',serif;font-size:25px;line-height:1.2;
   color:#fff;margin:0}
.gift-card-sum{font-size:14px;letter-spacing:.16em;text-transform:uppercase;color:var(--gold-ui)}
.gift-col{min-width:0}
.gift-col h2{font-size:32px;margin:6px 0 12px}
.gift-lead{color:var(--muted);margin-bottom:18px;max-width:58ch}
/* Номиналы сертификата карточками: фотография и честная строка, на что
   хватает. Что именно — считает gift_enough по нашему прайсу. */
.gift-enough{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;
   list-style:none;padding:0;margin:0 0 18px}
.gift-sum{position:relative;overflow:hidden;border-radius:16px;min-height:188px;
   border:1px solid var(--line-gold);background:#0B1234;display:flex;
   align-items:flex-end;isolation:isolate}
.gift-sum img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;
   object-position:50% 38%;z-index:0}
.gift-sum::before{content:"";position:absolute;inset:0;z-index:1;
   background:linear-gradient(rgba(11,18,52,.1) 6%,rgba(11,18,52,.52) 34%,
      rgba(11,18,52,.9) 64%,#0B1234 92%)}
.gift-sum-in{position:relative;z-index:2;display:grid;gap:3px;
   padding:14px 16px 15px;width:100%}
.gift-sum-in b{font-family:'Cormorant Garamond',serif;font-size:30px;line-height:1;
   color:#fff;font-variant-numeric:lining-nums}
.gift-sum-in span{font-size:14px;line-height:1.35;color:#E1E6F4}
.gift-sum-bare{padding:16px;border-radius:16px;border:1px solid var(--line-gold)}
@media(max-width:560px){.gift-enough{grid-template-columns:1fr}
   .gift-sum{min-height:154px}}
.gift-sums{display:flex;flex-wrap:wrap;gap:10px;list-style:none;padding:0;margin:0 0 8px}
.gift-sums li{padding:8px 16px;border:1px solid var(--line-gold);border-radius:999px;
   background:var(--surface);font-weight:500;white-space:nowrap}
.gift-sums-lg li{font-size:19px;padding:11px 22px}
.gift-any{font-size:14.5px;color:var(--muted);margin-bottom:22px}
/* Новогодняя акция по сертификатам. Золото уже есть в палитре — отдельный
   праздничный цвет не вводим, иначе блок выпадет из сайта. */
.gift-bonus-line{display:flex;align-items:center;gap:10px;flex-wrap:wrap;
  font-size:15px;line-height:1.5;margin:0 0 22px;padding:12px 16px;
  border:1px solid var(--line-gold);border-radius:16px;background:var(--rose)}
.gift-bonus-tag{flex:none;font-weight:700;font-size:14px;letter-spacing:.02em;
  padding:4px 10px;border-radius:999px;background:var(--gold-dark);color:#fff}
.gb{padding:54px 0 0}
.gb-in{padding:36px 32px;border:1px solid var(--line-gold);border-radius:18px;
  background:var(--rose);text-align:center}
.gb-label{display:inline-block;font-size:12.5px;letter-spacing:.14em;
  text-transform:uppercase;color:var(--gold-dark);margin-bottom:10px}
.gb-in h2{margin:0 0 10px}
.gb-rule{font-size:17px;line-height:1.55;margin:0 auto 24px;max-width:46em}
.gb-rows{display:flex;flex-wrap:wrap;justify-content:center;gap:12px;
  list-style:none;padding:0;margin:0 0 20px}
.gb-rows li{display:flex;align-items:center;gap:12px;padding:12px 18px;
  border:1px solid var(--line-gold);border-radius:18px;background:var(--surface)}
.gb-k{display:block;font-size:11.5px;letter-spacing:.1em;text-transform:uppercase;
  color:var(--muted);margin-bottom:2px}
.gb-pay{font-size:17px}
.gb-get{font-size:19px;font-weight:700;color:var(--gold-dark)}
.gb-arrow{color:var(--line-gold);font-size:19px}
.gb-note{font-size:14.5px;line-height:1.6;color:var(--muted);margin:0 auto;max-width:44em}
@media(max-width:600px){
  .gb{padding-top:36px}
  .gb-in{padding:26px 18px}
  .gb-rows{flex-direction:column;align-items:stretch}
  .gb-rows li{justify-content:space-between}
}
.gift-ways{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));
   gap:18px;margin-bottom:24px}
.gift-way h3{font-size:18px;margin-bottom:8px}
.gift-way p{font-size:15px;color:var(--muted)}
.gift-ways-lg{gap:26px;margin:0}
.gift-ways-lg .gift-way{padding:26px;background:var(--surface);border:1px solid var(--line-gold);
   border-radius:18px}
.gift-ways-lg .gift-way h3{font-size:21px;margin-bottom:14px}
.gift-steps{margin:0 0 20px;padding-left:20px;color:var(--muted);font-size:15.5px}
.gift-steps li{margin-bottom:9px}
.gift-hours{margin-top:12px;font-size:15px}
.gift-terms{list-style:none;padding:0;margin:0;display:grid;gap:12px;max-width:72ch}
.gift-terms li{position:relative;padding-left:26px;color:var(--muted)}
.gift-terms li::before{content:"\u2713";position:absolute;left:0;color:var(--gold-ui)}
.gift-more{align-self:center;text-underline-offset:3px}
@media(max-width:860px){
  .gift-grid{grid-template-columns:1fr}
  .gift-card{max-width:340px}
  .gift-col h2{font-size:27px}
}

/* топ-предложения */
.offers{display:grid;grid-template-columns:repeat(auto-fit,minmax(255px,1fr));gap:16px}
.offer{padding:22px;background:var(--surface);border:1px solid var(--line-gold);border-radius:16px;
       display:flex;flex-direction:column}
.offer h3{font-size:20px;margin-bottom:10px}
.offer p{font-size:14.5px;color:var(--muted);flex:1;margin-bottom:12px}
.offer-trial{border-color:var(--gold)}
.o-price{display:flex;align-items:baseline;flex-wrap:wrap;gap:10px;margin:auto 0 16px}
.o-price b{font-family:'Cormorant Garamond',serif;font-size:30px;font-weight:600;line-height:1}
.o-price s{color:var(--muted);font-size:15px}
.o-price .off{padding:3px 9px;border-radius:999px;background:var(--accent);
              color:var(--accent-ink);font-size:12.5px;font-weight:500}

/* принципы и команда */
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px}
.card{padding:24px;background:var(--surface);border:1px solid var(--line-gold);border-radius:16px;
       border-left:3px solid var(--gold-ui)}
.dark .card,.band .card{border-left-color:var(--accent)}
.alt .card{background:var(--cream)}
.card-ico{width:44px;height:44px;border-radius:50%;display:flex;align-items:center;
   justify-content:center;margin-bottom:14px;background:linear-gradient(135deg,#FDF3E4,#F8E3F4);
   border:1px solid var(--line-gold)}
.card-ico svg{width:22px;height:22px;stroke:var(--navy);stroke-width:1.7;fill:none;
   stroke-linecap:round;stroke-linejoin:round}
.dark .card-ico{background:rgba(255,255,255,.1);border-color:rgba(226,193,120,.45)}
.dark .card-ico svg{stroke:var(--gold-ui)}
.card h3{font-size:21px;margin-bottom:8px}
.card p{font-size:15px;color:var(--muted)}
.stats{display:flex;flex-wrap:wrap;gap:30px;margin:26px 0}
.stats div{font-size:14.5px;color:var(--muted)}
.stats b{display:block;font-family:'Cormorant Garamond',serif;font-size:42px;color:var(--ink);
         font-weight:600;line-height:1}
.team{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px}
.mate{padding:22px;background:var(--surface);border:1px solid var(--line-gold);border-radius:16px}
.alt .mate{background:var(--cream)}
.ava{display:block;border-radius:50%;object-fit:cover;background:var(--navy-light)}
.ava-let{display:flex;align-items:center;justify-content:center;background:var(--navy);
         color:var(--gold);font-family:'Cormorant Garamond',serif;line-height:1}
.mate .ava{width:84px;height:84px;margin-bottom:14px}
.mate .ava-let{font-size:34px}
.mate h3{font-size:20px;margin-bottom:3px}
.mate .role{font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:#A4418F;margin-bottom:9px}
.mate p{font-size:14.5px;color:var(--muted)}

/* косметика */
.prods{display:grid;grid-template-columns:repeat(auto-fit,minmax(265px,1fr));gap:14px}
.prod-pic{margin:0;aspect-ratio:4/3;border-radius:16px;overflow:hidden;background:var(--cream-deep);
   display:flex;align-items:center;justify-content:center;border:1px solid var(--line-gold)}
.prod-pic img{width:100%;height:100%;object-fit:cover;display:block}
.prod-pic .prod-ph{font-family:'Cormorant Garamond',serif;font-size:30px;color:var(--gold-dark);
   letter-spacing:.04em}
.prod-for{font-size:14.5px;color:var(--muted);flex:1;margin-top:8px}
.prod-ing{margin-top:10px;border-top:1px solid var(--line);padding-top:9px}
.prod-ing summary{cursor:pointer;font-size:13px;font-weight:600;color:var(--navy);
   letter-spacing:.03em;list-style:none}
.prod-ing summary::-webkit-details-marker{display:none}
.prod-ing summary::before{content:"+ ";color:var(--accent);font-weight:700}
.prod-ing[open] summary::before{content:"– "}
.prod-ing p{font-size:13.5px;line-height:1.65;color:var(--muted);margin-top:7px}
/* Корзина. Плавающая кнопка не висит над нижней полосой записи:
   на телефоне там уже стоит «Записаться», две кнопки друг на друге — беда. */
.cart-add{margin-top:12px;width:100%}
.cart-add.is-in{background:transparent;border-color:var(--gold-dark);color:var(--gold-dark)}
.cart-fab{position:fixed;right:16px;bottom:96px;z-index:40;display:flex;align-items:center;
  gap:9px;padding:11px 16px;border-radius:999px;background:var(--navy);color:#fff;
  text-decoration:none;font-size:15px;box-shadow:0 8px 24px -10px rgba(8,15,48,.28)}
.cart-fab-i{width:15px;height:15px;border:2px solid currentColor;border-top:0;
  border-radius:0 0 4px 4px;position:relative}
.cart-fab-i:before{content:"";position:absolute;left:2px;right:2px;top:-6px;height:6px;
  border:2px solid currentColor;border-bottom:0;border-radius:5px 5px 0 0}
.cart-fab-n{min-width:21px;height:21px;border-radius:999px;background:var(--gold);
  color:var(--navy);font-weight:700;font-size:12.5px;display:grid;place-items:center}
.cart-list{list-style:none;padding:0;margin:0 0 20px}
.cart-row{display:grid;grid-template-columns:1fr auto auto auto;gap:14px;align-items:center;
  padding:14px 0;border-bottom:1px solid var(--line-gold)}
.cart-nm a{color:inherit}
.cart-v{display:block;font-size:13.5px;color:var(--muted);margin-top:2px}
.cart-q{display:flex;align-items:center;gap:10px}
.cart-q button{width:30px;height:30px;border:1px solid var(--line-gold);border-radius:8px;
  background:#fff;cursor:pointer;font-size:16px;line-height:1}
.cart-s{min-width:92px;text-align:right;font-weight:600}
.cart-x{border:0;background:none;cursor:pointer;font-size:20px;color:var(--muted);padding:0 2px}
.cart-sums{margin:0 0 26px;max-width:380px;margin-left:auto}
.cart-sums p{display:flex;justify-content:space-between;gap:20px;margin:0 0 7px;font-size:15.5px}
.cart-tot{font-size:19px!important;font-weight:700;padding-top:9px;
  border-top:1px solid var(--line-gold)}
.cart-form{max-width:580px}
.cart-form h2{margin:0 0 14px}
.cart-ds{display:grid;gap:9px;margin-bottom:18px}
.cart-d{display:flex;align-items:center;gap:11px;padding:12px 15px;cursor:pointer;
  border:1px solid var(--line-gold);border-radius:16px}
.cart-d-n{flex:1}
.cart-d-p{font-weight:600}
.cart-form label{display:block;margin-bottom:14px;font-size:14.5px;color:var(--muted)}
.cart-form input[type=text],.cart-form input[type=tel],.cart-form textarea{
  display:block;width:100%;margin-top:5px;padding:11px 13px;font:inherit;color:var(--navy);
  border:1px solid var(--line-gold);border-radius:16px;background:#fff}
.cart-f2{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.cart-warn{color:#B3261E;font-size:14.5px;margin:0 0 12px}
.cart-send{width:100%}
.cart-hint{font-size:14px;color:var(--muted);line-height:1.6;margin:12px 0 0}
.cart-pay{margin-top:22px;padding:16px 18px;border:1px solid var(--line-gold);
  border-radius:16px;background:var(--rose)}
.cart-pay h3{margin:0 0 6px;font-size:16px}
.cart-pay p{margin:0;font-size:14.5px;color:var(--muted)}
.cart-qr{margin-top:22px;padding:20px;border:1px solid var(--line-gold);
  border-radius:16px;background:#fff;text-align:center}
.cart-qr h3{margin:0 0 14px;font-size:17px}
.cart-qr canvas{max-width:100%;height:auto;image-rendering:pixelated}
.cart-qr-t{margin:14px 0 0;font-size:15px;line-height:1.7}
.cart-qr-h{margin:12px 0 0;font-size:14px;color:var(--muted);line-height:1.6}
.cart-empty{font-size:17px;color:var(--muted)}
.cart-back{margin-top:26px}
@media(max-width:600px){
  .cart-fab{bottom:84px;right:12px;padding:10px 14px;font-size:14px}
  /* на узком экране раскладываем в две строки, чтобы крестик не уезжал третьей */
  .cart-row{grid-template-columns:1fr auto;row-gap:6px}
  .cart-nm{grid-column:1;grid-row:1}
  .cart-q{grid-column:2;grid-row:1}
  .cart-s{grid-column:2;grid-row:2;text-align:right}
  .cart-x{grid-column:1;grid-row:2;justify-self:start}
  .cart-f2{grid-template-columns:1fr}
  .cart-sums{margin-left:0;max-width:none}
}
.prod-order{margin-top:12px;width:100%;background:var(--accent);border-color:var(--accent);
   color:var(--accent-ink)}
.prod-note{font-size:12.5px;color:var(--muted);margin-top:7px}
.prod-stock{position:absolute;top:10px;right:10px;z-index:3;padding:4px 10px;border-radius:999px;
   font-family:'Jost',system-ui,sans-serif;font-size:11px;line-height:1.3;font-weight:500;
   letter-spacing:.03em;white-space:nowrap;max-width:50%;overflow:hidden;text-overflow:ellipsis}
.prod-stock.is-in{background:#E8F5EC;border:1px solid #9FCCAE;color:#1F6B3A}
.prod-stock.is-pre{background:var(--cream);border:1px solid var(--line-gold);color:var(--navy)}
.prod[data-stock="pre"] .prod-order{background:transparent;border-color:var(--navy);color:var(--navy)}
.prod-cat{position:absolute;top:10px;left:10px;z-index:2;padding:4px 10px;border-radius:999px;
   background:rgba(255,255,255,.94);border:1px solid var(--line-gold);
   font-family:'Jost',system-ui,sans-serif;font-size:11px;line-height:1.3;font-weight:500;
   letter-spacing:.03em;color:var(--navy);white-space:nowrap;max-width:46%;
   overflow:hidden;text-overflow:ellipsis}
.prod[data-stock=""] .prod-cat{max-width:calc(100% - 20px)}
.prod{position:relative}

/* панель фильтров каталога */
.nav-i{position:relative;display:inline-flex;align-items:center}
.nav-x{display:none;width:26px;height:26px;margin-left:-2px;border:0;background:none;cursor:pointer;
  position:relative}
.nav-x::after{content:"";position:absolute;left:8px;top:9px;width:6px;height:6px;
  border-right:1.6px solid currentColor;border-bottom:1.6px solid currentColor;
  transform:rotate(45deg);color:#fff;opacity:.75}
.nav-sub{position:absolute;left:0;top:100%;z-index:40;display:none;min-width:232px;padding:8px 0;
  background:var(--surface);border:1px solid var(--line-gold);border-radius:16px;
  box-shadow:0 18px 40px -17px rgba(16,27,82,.18)}
.nav-sub a{display:block;padding:9px 16px;font-size:14px;color:var(--navy);white-space:nowrap;border-bottom:0}
.nav-sub a:hover{background:var(--cream)}
.nav-sub a.is-on{color:var(--gold-dark);font-weight:500}
.has-sub:hover .nav-sub,.has-sub:focus-within .nav-sub,.has-sub.is-open .nav-sub{display:block}
/* мышь должна доезжать до меню, не проваливаясь в пустоту */
.has-sub::after{content:"";position:absolute;left:0;right:0;top:100%;height:12px}
@media(max-width:900px){
  .nav-x{display:inline-block;width:34px;height:34px;margin-left:-6px}
  .nav-x::after{left:14px;top:14px}
  .nav-sub{position:static;min-width:0;width:100%;flex:1 0 100%;margin:4px 0 6px;box-shadow:none;
    background:rgba(255,255,255,.08);border-color:rgba(255,255,255,.18)}
  .has-sub{width:100%}
  .nav-sub a{color:#fff;padding:8px 12px}
  .nav-sub a:hover{background:rgba(255,255,255,.12)}
  .has-sub:hover .nav-sub{display:none}
  .has-sub.is-open .nav-sub{display:block}
  .nav-i{align-items:flex-start}
  .has-sub{flex-wrap:wrap}
}
.shop-brands{margin-top:10px;font-size:14px;color:var(--muted)}
.shop-find{flex-direction:row;align-items:center;gap:10px}
.shop-toggle{display:none}
@media(max-width:767px){
  .shop-rows{display:none}
  .shop-rows.is-open{display:block}
  .shop-toggle{display:inline-flex;flex:none}
  .shop-find input{flex:1 1 auto}
}
.shop-find input{width:100%;max-width:420px;padding:11px 14px;border-radius:16px;
  border:1px solid var(--rose-line);background:#fff;font:inherit;font-size:15px;color:var(--navy)}
.shop-find input:focus{outline:2px solid var(--gold-ui);outline-offset:1px}
.art-grid{display:grid;gap:22px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}
.art-item h3{font-family:'Cormorant Garamond',serif;font-size:21px;font-weight:600;
  color:var(--navy);margin-bottom:8px}
.art-item p{font-size:15px;line-height:1.65}
.prod-top{position:absolute;left:10px;top:42px;z-index:2;padding:3px 10px;border-radius:999px;
  background:var(--gold);color:#2B1C0B;font-size:11px;letter-spacing:.06em;text-transform:uppercase}
.pm-ask{font-style:normal;font-size:13px;color:var(--gold-dark);text-align:right}
.shop-bar{display:flex;flex-direction:column;gap:12px;margin-bottom:18px;padding:18px 20px;
   background:var(--surface);border:1px solid var(--line-gold);border-radius:18px}
.shop-row{display:flex;flex-wrap:wrap;align-items:center;gap:9px}
.shop-lbl{min-width:104px;font-size:12.5px;font-weight:700;letter-spacing:.1em;
   text-transform:uppercase;color:var(--muted)}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chip{padding:7px 15px;border-radius:999px;border:1px solid var(--line-gold);background:transparent;
   font:inherit;font-size:14px;color:var(--navy);cursor:pointer;transition:.15s}
.chip:hover{border-color:var(--navy)}\na.chip{display:inline-flex;align-items:center;min-height:40px;text-decoration:none;line-height:1.2}\n.pjump{padding:18px 0 0}\n.pjump .wrap{display:flex;flex-wrap:wrap;gap:8px}\n.ptab-h{scroll-margin-top:130px}\n@media(min-width:721px) and (max-width:919px){.ptab-h{scroll-margin-top:236px}}\n@media(max-width:720px){.ptab-h{scroll-margin-top:24px}}
.chip.is-on{background:var(--accent);border-color:var(--accent);color:var(--accent-ink);font-weight:600}
.shop-sort{padding:8px 13px;border-radius:999px;border:1px solid var(--line-gold);background:#fff;
   font:inherit;font-size:14px;color:var(--navy);cursor:pointer}
.shop-count{font-size:13.5px;color:var(--muted);margin-bottom:12px}h2.shop-count{font-family:inherit;font-weight:400;letter-spacing:0;margin-top:0}

/* прайс: группа — кнопка, раскрывается таблицей */
.ptab-h{font-family:'Cormorant Garamond',serif;font-size:23px;font-weight:600;
   margin:30px 0 10px;padding-top:22px;border-top:1px solid var(--line-gold)}
.svc-blocks{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:16px}
.svc-block{background:var(--surface);border:1px solid var(--line-gold);border-radius:18px;padding:22px 22px 18px;
   border-top:3px solid var(--accent);display:flex;flex-direction:column}
.svc-block h3{font-size:22px;margin-bottom:9px}
.svc-block p{font-size:15px;color:var(--muted);margin-bottom:12px}
.svc-block ul{list-style:none;margin:0 0 14px;padding:0}
.svc-block li{position:relative;padding-left:19px;margin-bottom:8px;font-size:14.5px;line-height:1.5}
.svc-block li::before{content:"";position:absolute;left:0;top:9px;width:7px;height:7px;
   border-radius:50%;background:var(--gold-ui);border:1px solid var(--gold-dark)}
.svc-block-foot{margin-top:auto;display:flex;align-items:center;justify-content:space-between;gap:12px}
.pslides{display:flex;gap:14px;overflow-x:auto;scroll-snap-type:x mandatory;
   padding:4px 0 14px;scrollbar-width:thin;-webkit-overflow-scrolling:touch}
.pslides::-webkit-scrollbar{height:6px}
.pslides::-webkit-scrollbar-thumb{background:var(--line-gold);border-radius:999px}
.pslide{flex:0 0 min(88%,345px);scroll-snap-align:center;border-radius:18px;overflow:hidden;
   position:relative;background:var(--navy-deep);color:#fff;
   border:1px solid rgba(239,217,180,.32);display:flex;flex-direction:column}
.pslide::before{content:'';position:absolute;inset:0;
   background-image:linear-gradient(168deg,rgba(16,27,82,.80),rgba(11,19,64,.93)),
     url(/assets/photos/hero-bg.jpg);
   background-image:linear-gradient(168deg,rgba(16,27,82,.80),rgba(11,19,64,.93)),
     image-set(url(/assets/photos/hero-bg.webp) type("image/webp"),
               url(/assets/photos/hero-bg.jpg) type("image/jpeg"));
   background-size:cover,cover;background-position:center,58% 34%}
.pslide-in{position:relative;z-index:1;padding:22px 20px 24px;display:flex;flex-direction:column;flex:1}
.pslide-kick{font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:var(--gold-ui);
   margin-bottom:6px}
.pslide h3{font-family:'Cormorant Garamond',serif;font-size:27px;font-weight:600;line-height:1.1;
   color:#fff;margin-bottom:14px}
.pslide .prow{display:flex;justify-content:space-between;gap:12px;padding:8px 0;font-size:14px;
   border-bottom:1px solid rgba(255,255,255,.13);background:none;color:#E4DFF3}
.pslide .prow:last-child{border-bottom:0}
.pslide .prow span:last-child{font-family:'Jost',sans-serif;font-size:14.5px;font-weight:600;
   color:var(--gold-ui);white-space:nowrap}
.pslide-cta{margin-top:auto;padding-top:16px}
.pslide-cta .btn{width:100%;background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}
.pnav{display:flex;align-items:center;gap:10px;margin-top:2px}
.pnav button{width:38px;height:38px;border-radius:50%;border:1px solid var(--line-gold);
   background:#fff;color:var(--navy);cursor:pointer;font-size:17px;line-height:1;transition:.15s}
.pnav button:hover{background:var(--accent);border-color:var(--accent);color:var(--accent-ink)}
.pnav-hint{font-size:13.5px;color:var(--muted)}
.pacc{display:grid;gap:10px}
.pgroup{background:var(--surface);border:1px solid var(--line-gold);border-radius:18px;overflow:hidden}
.pgroup[open]{border-color:var(--accent);box-shadow:0 10px 28px -12px rgba(16,27,82,.07)}
.pgroup>summary{display:flex;align-items:center;gap:12px;padding:17px 20px;cursor:pointer;
   list-style:none;user-select:none}
.pgroup>summary::-webkit-details-marker{display:none}
.pgroup>summary:hover{background:var(--rose)}
.pg-name{font-family:'Cormorant Garamond',serif;font-size:21px;font-weight:600;color:var(--ink);
   flex:1;line-height:1.2}
.pg-from{font-size:14px;color:var(--muted);white-space:nowrap}
.pg-sign{width:26px;height:26px;flex-shrink:0;border-radius:50%;border:1px solid var(--line-gold);
   position:relative;transition:.15s}
.pg-sign::before,.pg-sign::after{content:"";position:absolute;left:50%;top:50%;background:var(--navy);
   transform:translate(-50%,-50%);transition:.18s}
.pg-sign::before{width:11px;height:1.6px}
.pg-sign::after{width:1.6px;height:11px}
.pgroup[open] .pg-sign{background:var(--accent);border-color:var(--accent)}
.pgroup[open] .pg-sign::after{height:0}
.pgroup>.ptable{padding:0 20px 18px;border-top:1px solid var(--line)}
@media(max-width:560px){.pg-name{font-size:18.5px}.pg-from{font-size:13px}}
.shop-empty{padding:28px 0;color:var(--muted)}
@media(max-width:620px){.shop-lbl{min-width:100%}}
.prod{padding:20px;background:var(--surface);border:1px solid var(--line-gold);border-radius:16px;
      display:flex;flex-direction:column}
.prod[hidden],[hidden]{display:none!important}
.alt .prod{background:var(--cream)}
.prod .brand{font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--gold-dark)}
.prod h3{font-size:21px;margin:5px 0 6px}
.prod p{font-size:14.5px;color:var(--muted);flex:1}
.prod .pm{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-top:14px;
          font-size:14px;color:var(--muted)}
.prod .pm b{font-family:'Cormorant Garamond',serif;font-size:21px;color:var(--ink);font-weight:600}
/* переключатель объёма: одно средство — одна карточка. Кнопки мелкие, но
   с полем для пальца: на телефоне по ним и будут попадать */
.prod-vols{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.prod-vols .vol{font:inherit;font-size:13px;line-height:1;cursor:pointer;
  padding:7px 10px;border-radius:999px;border:1px solid var(--line-gold);
  background:transparent;color:var(--muted);white-space:nowrap}
.prod-vols .vol:hover{border-color:var(--gold-ui);color:var(--ink)}
.prod-vols .vol.is-on{background:var(--gold-ui);border-color:var(--gold-ui);
  color:var(--cta-ink);font-weight:600}
/* цена за 100 мл: чтобы банки разного объёма можно было сравнить */
.pm-unit{font-size:12px;color:var(--muted);margin-top:2px;min-height:1em}
.pm-unit:empty{display:none}
.note{padding:14px 18px;background:var(--surface);border:1px solid var(--line);border-radius:16px;
      color:var(--muted);font-size:15px}
.alt .note{background:var(--cream)}

/* текстовые страницы */
.btn-wa{background:var(--surface);color:var(--ink);border:1px solid var(--line-gold)}
.btn-wa:hover{border-color:#25D366;color:#128C4A}
.vframe{position:relative;padding-top:56.25%;border-radius:18px;overflow:hidden}
.vframe iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.vfile{width:auto;max-width:100%;max-height:70vh;border-radius:18px;display:block;margin:0 auto}
/* Видео фоном блока: растянуто на всю ширину, под лёгкой дымкой. */
.vband{position:relative;overflow:hidden;isolation:isolate;
  min-height:clamp(330px,46vh,500px);display:flex;align-items:center;
  background:var(--navy) center/cover no-repeat;color:#fff}
.vband video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:-2;
  filter:blur(3px) saturate(1.05) brightness(.92);transform:scale(1.08)}
.vband::before{content:'';position:absolute;inset:0;z-index:-1;
  background:linear-gradient(90deg,rgba(11,19,64,.84) 0%,rgba(11,19,64,.62) 46%,rgba(11,19,64,.34) 100%)}
.vband::after{content:'';position:absolute;inset:0;z-index:-1;
  background:linear-gradient(180deg,rgba(11,19,64,.34) 0%,rgba(11,19,64,0) 36%,rgba(11,19,64,.46) 100%)}
.vband .wrap{position:relative;z-index:1;
  padding-top:clamp(34px,5vw,62px);padding-bottom:clamp(34px,5vw,62px)}
.vband h2{color:#fff;margin:0;font-size:clamp(26px,3.6vw,44px);max-width:15em;
  text-shadow:0 2px 26px rgba(8,5,40,.55)}
.vband p{color:rgba(255,255,255,.93);margin:14px 0 0;max-width:33em;
  font-size:clamp(15.5px,1.4vw,18px);text-shadow:0 1px 16px rgba(8,5,40,.6)}
@media(max-width:760px){.vband{min-height:320px}.vband h2{max-width:none}}

/* Вертикальный вариант: ролик стоит рядом с текстом в своих пропорциях,
   ничего не обрезается — так показываем съёмку обучения. */
.vband-por{min-height:0;align-items:stretch}
.vband-por video{position:static;inset:auto;width:100%;height:auto;max-height:min(74vh,660px);
  aspect-ratio:9/16;object-fit:cover;filter:none;transform:none;border-radius:20px;
  box-shadow:0 26px 64px -27px rgba(2,5,22,.5);justify-self:end}
.vband-por::before{background:linear-gradient(90deg,rgba(11,19,64,.9) 0%,rgba(11,19,64,.72) 60%,rgba(11,19,64,.6) 100%)}
.vband-por .wrap{display:grid;grid-template-columns:minmax(0,1fr) clamp(280px,32vw,400px);
  gap:clamp(24px,4vw,56px);align-items:center}
.vband-por .vb-bg{position:absolute;inset:-70px;z-index:-3;background:inherit;background-size:cover;
  background-position:center;filter:blur(40px) brightness(.46) saturate(.85);transform:scale(1.06)}
@media(max-width:760px){
  .vband-por .wrap{grid-template-columns:1fr;gap:20px}
  .vband-por video{max-height:none;width:min(320px,82vw);margin:0 auto;justify-self:center}
}
@media(prefers-reduced-motion:reduce){.vband video{display:none}}
.hero-v{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:0}
.hero-v-tint{position:absolute;inset:0;z-index:0;pointer-events:none;
  background:linear-gradient(180deg,rgba(11,19,64,.74) 0%,rgba(16,27,82,.5) 45%,rgba(11,19,64,.8) 100%)}
/* если в шапке есть видео — фотографию из-под него убираем */
.hero.has-v{background-image:none;background-color:var(--navy-deep)}
@media(max-width:720px){.hero.has-v{background-image:none}
  .hero.has-img{background-image:inherit}}
@media(prefers-reduced-motion:reduce){.hero-v{display:none}}
.hero{position:relative}
.hero .wrap{position:relative;z-index:1}
.ba{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:0 0 14px}
.ba figure{margin:0}
.ba img{width:100%;height:auto;border-radius:16px;display:block}
.ba figcaption{font-size:13px;color:var(--muted);text-align:center;margin-top:5px;
  letter-spacing:.05em;text-transform:uppercase}
.rev-v{width:100%;border-radius:16px;margin:0 0 12px;display:block}
.c-save{color:var(--gold-dark);font-size:14px;letter-spacing:.03em}
.c-meta s{color:var(--muted);font-weight:400;margin-left:6px}
.c-packs{display:grid;gap:18px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}
.c-pack{background:var(--surface);border:1px solid var(--line-gold);border-radius:18px;padding:20px}
.c-pack h4{font-family:'Cormorant Garamond',serif;font-size:21px;font-weight:600;margin:0 0 8px}
.c-pack ul{margin:10px 0 0;padding-left:18px;font-size:15px;line-height:1.6}
.course h3 a{color:inherit;text-decoration:none}
.course h3 a:hover{color:var(--accent)}
.prow-a{color:var(--ink);text-decoration:none;border-bottom:1px solid var(--line-gold)}
.prow-a:hover{color:var(--accent);border-color:var(--accent)}
.prow-h{background:var(--cream);font-weight:600}
.prow-h span:first-child{font-size:16px}
.proc-idx{margin-bottom:26px}
.proc-idx h3{font-family:'Cormorant Garamond',serif;font-size:23px;font-weight:600;margin:0 0 10px}
.proc-idx h3 a{color:var(--accent-text,var(--accent));text-decoration:none}
.proc-idx h3 a:hover{text-decoration:underline}
.proc-sub{font-family:'Cormorant Garamond',serif;font-size:26px;font-weight:600;
  margin:38px 0 14px;color:var(--accent)}
.proc-sub:first-child{margin-top:0}
/* Страницы услуг: ярко-розовый акцент и высокий контраст. */
body[data-page="services"]{
  --accent:#FF2E88; --accent-ink:#FFFFFF;
  --accent-10:rgba(255,46,136,.1); --accent-20:rgba(255,46,136,.18);
  --accent-30:rgba(255,46,136,.3);
}
/* белым буквам нужна заливка потемнее: на #FF2E88 контраст всего 3,5 */
body[data-page="services"]{--accent-fill:#E3176F;--accent-text:#C9105F}
body[data-page="services"] .btn-sm{background:var(--accent-fill);border-color:var(--accent-fill);color:#fff}
body[data-page="services"] .infocard li::before{background:var(--accent-fill);color:#fff}
body[data-page="services"] .steps li::before{background:var(--accent-fill);color:#fff}
body[data-page="services"] .sec-head h2::before,
body[data-page="services"] .art h2::before{background:var(--accent);height:4px;width:58px}
body[data-page="services"] .ptab-h::before{background:var(--accent);height:4px;width:26px}
body[data-page="services"] .ptab-h{color:var(--navy);font-size:15px}
body[data-page="services"] .dark .ptab-h{color:#fff}
body[data-page="services"] .prow-d[open]>summary .prow-price,
body[data-page="services"] .dark .prow-d[open]>summary .prow-price{color:var(--accent)}
body[data-page="services"] .cmp td.is-this{background:var(--accent-20)}
body[data-page="services"] .dark .cmp tbody th{color:var(--accent)}
body[data-page="services"] .note{border-left-color:var(--accent)}
body[data-page="services"] .more-list a:hover{border-color:var(--accent);color:var(--accent)}

/* прайс на тёмно-синем: строки прозрачные, цены розовым */
.dark .ptable{background:rgba(255,255,255,.05);border-color:rgba(255,255,255,.18)}
.dark .prow{border-bottom-color:rgba(255,255,255,.12);color:#EDEAF6}
.dark .prow span:last-child{color:#fff}
.dark .ptab-h{color:#fff}
.dark .ptab-h::before{background:var(--accent)}
.dark .prow-d{border-bottom-color:rgba(255,255,255,.14)}
.dark .prow-d>summary:hover{background:var(--accent-10)}
.dark .prow-d[open]>summary{background:var(--accent-20)}
.dark .prow-d[open]>summary .prow-price{color:var(--accent)}
.dark .prow-dur{color:var(--accent)}
.dark .prow-price{color:#fff}
.dark .prow-body{background:rgba(255,255,255,.05);border-radius:16px;margin:0 10px 14px;
  padding:16px 18px 20px;color:#EDEAF6}
.dark .prow-body p{color:#D8D3EA}
.dark .prow-body h4{color:#fff}
.dark .prow-body .infocard{background:var(--surface)}
.dark .prow-body .infocard li,.dark .prow-body .infocard p{color:var(--ink)}
.dark .prow-body .ic-note{color:var(--muted)}
.dark .ptable-in{background:rgba(255,255,255,.06);border-color:rgba(255,255,255,.16)}
.dark .ptable-in .prow span:last-child{color:var(--accent)}
.dark .more-list a{border-color:var(--accent);color:var(--accent)}
.dark .proc-name{color:#fff}

/* цветные шапки карточек — плотнее */
.infocard.ic-fits h2{background:var(--accent);color:var(--navy-deep);border-bottom-color:transparent}
.infocard.ic-prep h2{background:var(--navy);color:#fff;border-bottom-color:transparent}
.infocard.ic-after h2{background:var(--gold-ui);color:var(--navy-deep);border-bottom-color:transparent}
.infocard.ic-contra h2{background:#B9736B;color:#fff;border-bottom-color:transparent}
.infocard.ic-fits .ic-ico{background:rgba(11,19,64,.18);color:var(--navy-deep)}
.infocard.ic-prep .ic-ico{background:rgba(255,255,255,.2);color:#fff}
.infocard.ic-after .ic-ico{background:rgba(16,27,82,.16);color:var(--navy-deep)}
.infocard.ic-contra .ic-ico{background:rgba(255,255,255,.26);color:#fff}
.infocard{border-top-width:1px}

/* страницы услуг — больше цвета: заголовки групп, цветные шапки карточек */
.ptab-h{display:flex;align-items:center;gap:10px;font-family:'Jost',sans-serif;font-weight:600;
  font-size:14.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--navy);
  margin:34px 0 12px}
.ptab-h::before{content:'';width:22px;height:3px;border-radius:2px;background:var(--accent)}
.prow-price{font-weight:600;color:var(--navy)}
.prow-d[open]>summary .prow-price{color:#8A3C7C}
.infocard{padding:0;overflow:hidden}
.infocard h2{margin:0;padding:16px 22px;background:var(--accent-20);
  border-bottom:1px solid var(--accent-30)}
.infocard>p,.infocard>ul,.infocard .ic-note{margin-left:22px;margin-right:22px}
.infocard>p{margin-top:16px}
.infocard>ul{margin-top:16px;margin-bottom:18px}
.infocard .ic-note{margin-bottom:18px}
.note{border-left:3px solid var(--accent)}
@media(max-width:560px){
  .infocard h2{padding:14px 18px}
  .infocard>p,.infocard>ul,.infocard .ic-note{margin-left:18px;margin-right:18px}}

/* строка прайса не должна получать вид карточки из старого блока процедур */
.prow-d.proc{background:transparent;border:0;border-bottom:1px solid var(--line);
  border-radius:0;box-shadow:none;margin:0;overflow:visible}
.prow-d.proc:last-child{border-bottom:0}
.dark .prow-d.proc{border-bottom-color:rgba(255,255,255,.16)}
.dark .prow-name{color:#fff;font-weight:500}
.dark .prow,.dark .prow span{color:#F2F0F9}
.dark .prow-body p{color:#E6E2F3}
.dark .prow-body .lead{color:#fff;font-size:17px}
.dark .prow-body h4{color:var(--accent)}

.dark .prow-a{color:#fff;text-decoration-color:var(--accent)}
.dark .prow-a:hover{color:var(--accent)}
.dark .prow-h{color:#fff}
.dark .ptab-h,.dark .sec-head p{color:#D8D3EA}

.cmp-sm{min-width:540px;font-size:14.6px}
.cmp-sm th,.cmp-sm td{padding:11px 14px;font-size:14.6px}
.cmp-sm tbody th{width:150px;font-weight:600}
.dark .cmp-sm{background:rgba(255,255,255,.04)}

/* до и после */
details.qa{border-bottom:1px solid var(--line);padding:14px 0}
details.qa summary{cursor:pointer;font-weight:500;font-size:17px;color:var(--navy);list-style:none}
details.qa summary::-webkit-details-marker{display:none}
details.qa summary::after{content:'+';float:right;color:var(--gold-dark);font-size:20px;line-height:1}
details.qa[open] summary::after{content:'–'}
details.qa p{margin:10px 0 0;font-size:16px;line-height:1.65;color:var(--ink)}
.quick{background:var(--surface);border:1px solid var(--line-gold);border-radius:18px;padding:22px 24px;max-width:760px}
.quick h2{font-size:13px;letter-spacing:.16em;text-transform:uppercase;color:var(--gold-dark);font-family:Jost,system-ui,sans-serif;font-weight:500;margin:0 0 10px}
.quick ul{margin:0;padding-left:18px}
.quick li{margin-bottom:7px;font-size:16px;line-height:1.55;color:var(--navy)}
.quick li:last-child{margin-bottom:0}
@media(max-width:720px){.quick{padding:18px 18px}.quick li{font-size:15.5px}}
.ba-car{position:relative}
.ba-rail{display:flex;gap:16px;overflow-x:auto;scroll-snap-type:x mandatory;
  scroll-behavior:smooth;padding:2px 2px 12px;scrollbar-width:none;-ms-overflow-style:none}
.ba-rail::-webkit-scrollbar{display:none}
.ba-rail .ba-card{flex:0 0 min(86vw,var(--w,460px));scroll-snap-align:start}
.ba-card.ba-stack .ba-pair{grid-template-columns:1fr}
.ba-card{background:var(--surface);border:1px solid var(--line);border-radius:18px;overflow:hidden;max-width:640px;
  box-shadow:0 14px 34px -14px rgba(16,27,82,.08)}
.ba-pair{display:grid;grid-template-columns:1fr 1fr;gap:2px;background:var(--line)}
.ba-pair figure{margin:0;position:relative;background:var(--surface)}
.ba-pair img{width:100%;height:var(--ih,170px);object-fit:cover;display:block}
.ba-pair figcaption{position:absolute;left:10px;top:10px;padding:4px 10px;border-radius:999px;
  background:rgba(11,19,64,.78);color:#fff;font-size:12.5px;letter-spacing:.06em;text-transform:uppercase}
.ba-pair figure:last-child figcaption{background:var(--accent);color:var(--navy-deep);font-weight:600}
.ba-card>p{margin:0;padding:13px 16px;font-size:15px;color:var(--navy);font-weight:500}

/* фотографии услуги */
.gal{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(230px,1fr))}
.gal figure{margin:0}
.gal video{width:100%;aspect-ratio:1;object-fit:cover;border-radius:18px;display:block;
  background:var(--navy-deep)}
/* вертикальные ролики не растягиваем во всю ширину: ряд узких карточек по центру */
.gal-v{grid-template-columns:repeat(auto-fit,minmax(200px,290px));justify-content:center}
.gal-v video{aspect-ratio:9/16}
.gal img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:18px;display:block;
  box-shadow:0 14px 34px -14px rgba(16,27,82,.1)}
@media(max-width:560px){.gal{grid-template-columns:1fr 1fr;gap:10px}
  .gal img{border-radius:18px}}

/* строка прайса, которая раскрывается описанием */
.prow-d{border-bottom:1px solid var(--line)}
.prow-d:last-child{border-bottom:0}
.prow-d>summary{list-style:none;cursor:pointer;position:relative;padding-right:34px;
  transition:background .15s}
.prow-d>summary::-webkit-details-marker{display:none}
.prow-d>summary:hover{background:var(--accent-10)}
.prow-d[open]>summary{background:var(--accent-20)}
.prow-d>summary::after{content:'';position:absolute;right:14px;top:50%;width:8px;height:8px;
  margin-top:-6px;border-right:2px solid var(--accent);border-bottom:2px solid var(--accent);
  transform:rotate(45deg);transition:transform .2s}
.prow-d[open]>summary::after{transform:rotate(-135deg);margin-top:-2px}
.prow-name{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;font-weight:500}
.prow-dur{font-size:13px;color:var(--gold-dark);letter-spacing:.04em;white-space:nowrap}
.prow-price{white-space:nowrap}
.prow-body{padding:6px 18px 22px;background:var(--surface)}
.ptable-in{margin:0 0 16px;border:1px solid var(--line);border-radius:16px;background:var(--cream)}
.ptable-in .prow{padding:10px 14px;font-size:14.6px}
@media(max-width:600px){.prow-body{padding:4px 12px 18px}}

/* процедура — раскрывающаяся строка списка */
.proc{background:var(--surface);border:1px solid var(--line);border-radius:18px;margin-bottom:10px;
  scroll-margin-top:90px;overflow:hidden}
.proc[open]{border-color:var(--line-gold);box-shadow:0 14px 34px -14px rgba(16,27,82,.07)}
.proc>summary{list-style:none;cursor:pointer;display:flex;align-items:baseline;gap:14px;
  flex-wrap:wrap;padding:17px 52px 17px 22px;position:relative;transition:background .15s}
.proc>summary::-webkit-details-marker{display:none}
.proc>summary:hover{background:var(--cream)}
.proc>summary::after{content:'';position:absolute;right:22px;top:50%;width:9px;height:9px;
  margin-top:-6px;border-right:2px solid var(--accent);border-bottom:2px solid var(--accent);
  transform:rotate(45deg);transition:transform .2s}
.proc[open]>summary::after{transform:rotate(-135deg);margin-top:-2px}
.proc[open]>summary{background:var(--cream)}
.proc-name{font-family:'Cormorant Garamond',Georgia,serif;font-size:clamp(19px,2.1vw,23px);
  font-weight:600;line-height:1.2;color:var(--navy)}
.proc-meta{font-size:14px;color:var(--gold-dark);letter-spacing:.04em;white-space:nowrap}
.proc-in{padding:4px 22px 22px}
.proc h4{font-family:'Cormorant Garamond',serif;font-size:19px;font-weight:600;margin:20px 0 8px}
.proc ul,.proc ol{margin:0 0 6px;padding-left:20px}
.proc li{margin-bottom:6px;font-size:15.5px;line-height:1.6}
.proc .infocard li{padding-left:26px}
.proc-sub{font-size:clamp(17px,2vw,20px);color:var(--gold-dark);letter-spacing:.08em;
  text-transform:uppercase;font-family:'Jost',sans-serif;font-weight:500;margin:30px 0 12px}
@media(max-width:600px){
  .proc>summary{padding:15px 44px 15px 16px;gap:4px 10px}
  .proc-in{padding:2px 16px 18px}}
/* ─── таблица сравнения методов ─── */
.cmp-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;margin-top:18px;
  -webkit-mask-image:linear-gradient(90deg,#000 94%,transparent 100%);
  mask-image:linear-gradient(90deg,#000 94%,transparent 100%)}
@media(min-width:760px){.cmp-wrap{-webkit-mask-image:none;mask-image:none}}
.cmp{width:100%;border-collapse:separate;border-spacing:0;background:var(--surface);
  border:1px solid var(--line);border-radius:18px;overflow:hidden;min-width:620px}
.cmp th,.cmp td{padding:14px 18px;text-align:left;vertical-align:top;font-size:15.3px;
  line-height:1.52;border-bottom:1px solid var(--line)}
.cmp thead th{background:var(--navy);color:#fff;font-family:'Cormorant Garamond',serif;
  font-size:19px;font-weight:600;border-bottom:0}
.cmp thead th.cmp-k{background:var(--navy-deep)}
.cmp tbody th{width:168px;font-weight:500;color:var(--navy);background:var(--cream);
  font-size:14.6px;letter-spacing:.01em}
.cmp tbody tr:last-child th,.cmp tbody tr:last-child td{border-bottom:0}
.cmp td.is-this{background:rgba(232,198,176,.16)}
@media(max-width:620px){
  .cmp{min-width:560px}
  .cmp th,.cmp td{padding:12px 13px;font-size:14.4px}
  .cmp tbody th{width:128px}
}

/* ─── схема шагов: «как проходит сеанс» ─── */
.steps{list-style:none;counter-reset:st;display:grid;gap:12px;margin:18px 0 0;padding:0}
.steps li{counter-increment:st;position:relative;background:var(--surface);border:1px solid var(--line);
  border-radius:18px;padding:16px 18px 16px 58px;font-size:15.5px;line-height:1.58}
.steps li::before{content:counter(st);position:absolute;left:16px;top:14px;
  width:28px;height:28px;border-radius:50%;background:var(--navy);color:var(--gold-ui);
  display:grid;place-items:center;font-family:'Jost',sans-serif;font-size:14px;font-weight:600}
@media(min-width:900px){
  .steps{grid-template-columns:repeat(auto-fit,minmax(186px,1fr));gap:12px}
  .steps li{padding:52px 20px 20px}
  .steps li::before{top:18px;left:20px}
  .steps li:not(:last-child)::after{content:'';position:absolute;right:-9px;top:31px;width:10px;height:2px;
    background:var(--line-gold)}
}

.steps-sm li{font-size:15px;padding:14px 16px 14px 52px}
.steps-sm li::before{width:25px;height:25px;font-size:13px;left:14px;top:13px}
@media(min-width:900px){
  .steps-sm{grid-template-columns:repeat(auto-fit,minmax(170px,1fr))}
  .steps-sm li{padding:46px 16px 16px}
  .steps-sm li::before{top:15px;left:16px}
}
.infogrid-sm{margin:18px 0 6px}
.infogrid-sm .infocard{padding:18px 20px}
.infogrid-sm .infocard h2{font-size:19px}
.procs .proc>p,.procs .proc>.lead{max-width:72ch}

/* розовый акцент из главной — на карточках и шагах страниц услуг */
.infocard{border-top-color:var(--accent)}
.infocard li::before{background:var(--accent-30);color:var(--accent-ink)}
.ic-prep{border-top-color:var(--navy-light)}
.ic-after{border-top-color:var(--gold-ui)}
.ic-contra{border-top-color:#B9736B}
.steps li::before{background:var(--accent);color:var(--accent-ink)}
.cmp thead th{background:var(--navy)}
.cmp td.is-this{background:var(--accent-10)}
.dark .steps li::before{background:var(--accent);color:var(--accent-ink)}
.dark .cmp td.is-this{background:var(--accent-20)}
.dark .cmp tbody th{color:var(--accent)}
.dark .steps li:not(:last-child)::after{background:rgba(242,181,232,.5)}

/* тёмные вставки: схема шагов и таблица сравнения */
.dark .steps li{background:rgba(255,255,255,.07);border-color:rgba(255,255,255,.16);color:#fff}
.dark .steps li::before{background:var(--gold-ui);color:var(--navy-deep)}
.dark .steps li:not(:last-child)::after{background:rgba(232,198,176,.5)}
.dark .lead{color:#CFC9E6}
.dark .note{background:rgba(255,255,255,.07);border-color:rgba(255,255,255,.18);color:#D8D3EA}
.dark .cmp{background:transparent;border-color:rgba(255,255,255,.18)}
.dark .cmp thead th{background:rgba(255,255,255,.08);color:#fff}
.dark .cmp thead th.cmp-k{background:rgba(255,255,255,.04)}
.dark .cmp tbody th{background:rgba(255,255,255,.05);color:var(--gold-ui)}
.dark .cmp th,.dark .cmp td{border-bottom-color:rgba(255,255,255,.14);color:#EDEAF6}
.dark .cmp td.is-this{background:rgba(232,198,176,.13)}

/* ─── карточки: кому подходит · подготовка · после · противопоказания ─── */
.infogrid{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(290px,1fr))}
.infocard{background:var(--surface);border:1px solid var(--line);border-top:3px solid var(--gold-ui);
  border-radius:18px;padding:22px 24px}
.infocard h2{font-size:clamp(21px,2.5vw,26px);margin:0 0 14px;letter-spacing:-.01em;
  display:flex;align-items:center;gap:11px}
.ic-ico{flex:0 0 auto;width:32px;height:32px;border-radius:16px;display:grid;place-items:center;
  background:var(--accent-30);color:var(--accent-ink)}
.ic-ico svg{width:18px;height:18px;display:block}
.ic-prep .ic-ico{background:rgba(30,22,112,.1);color:var(--navy-light)}
.ic-after .ic-ico{background:rgba(212,184,150,.22);color:var(--gold-dark)}
.ic-contra .ic-ico{background:#F6EDEA;color:#A85B52}
.infocard p{font-size:15.5px;color:var(--muted);margin:0 0 12px;line-height:1.6;max-width:68ch}
.infocard ul{list-style:none;margin:0;padding:0}
.infocard li{position:relative;padding-left:26px;margin-bottom:9px;font-size:15.5px;line-height:1.55;max-width:68ch}
.infocard li::before{content:'✓';position:absolute;left:0;top:0;width:18px;height:18px;
  border-radius:50%;background:var(--accent-30);color:var(--accent-ink);
  display:grid;place-items:center;font-size:11px;font-weight:700;margin-top:3px}
.infocard .ic-note{margin:12px 0 0;font-size:14.5px;color:var(--muted);
  padding-top:12px;border-top:1px dashed var(--line)}
.ic-contra{border-top-color:#B9736B}
.ic-contra li::before{content:'✕';background:#F6EDEA;color:#A85B52}
.ic-prep{border-top-color:var(--navy-light)}
.ic-prep li::before{color:var(--navy-light)}
.ic-after{border-top-color:var(--gold-dark)}
@media(max-width:560px){.infocard{padding:18px 18px}}

.arts{max-width:760px}
.art{margin-bottom:34px}
.art h2{font-size:clamp(26px,4.2vw,36px);margin-bottom:14px;letter-spacing:-.015em;
        position:relative;padding-top:16px}
.art h2::before{content:'';position:absolute;top:0;left:0;width:40px;height:3px;border-radius:2px;
        background:var(--accent)}
.art p{margin-bottom:12px}
.art ul,.art ol{margin:0 0 12px 20px}
.art li{margin-bottom:7px}
.art .note{margin-top:4px}
.prose{max-width:34em}
.prose p{margin-bottom:14px}

/* обучение */
.teaser{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:20px}
.teaser h2{font-size:clamp(26px,4vw,34px);margin-bottom:8px}
.teaser p{color:var(--muted);max-width:40em}
.courses{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:18px}
.course{background:var(--cream);border:1px solid var(--line);border-radius:18px;padding:24px}
.course h3{font-size:23px;margin-bottom:10px}
.c-meta{display:flex;justify-content:space-between;gap:12px;align-items:baseline;margin-bottom:10px;font-size:14.5px;color:var(--muted)}
.c-meta b{font-family:'Cormorant Garamond',serif;font-size:20px;color:var(--ink)}
.c-desc{font-size:15px;color:var(--muted);margin-bottom:12px}
.course details{border-top:1px solid var(--line);margin:12px 0}
.course summary{padding:12px 0;cursor:pointer;font-size:15px;list-style:none;color:var(--gold-dark)}
.course summary::-webkit-details-marker{display:none}
.c-prog h4{font-size:14px;text-transform:uppercase;letter-spacing:.08em;color:var(--gold-dark);margin:12px 0 6px}
.c-prog ul{margin:0 0 8px 18px}
.c-prog li{font-size:14.5px;margin-bottom:6px}
.c-lead{font-size:15px;margin-bottom:8px}

/* подвал */
footer{background:var(--navy-deep);color:#CFC9E6;padding:40px 0 30px;font-size:14.5px}
footer a{color:#fff;text-decoration:none}
.foot-in{display:flex;flex-wrap:wrap;gap:26px;justify-content:space-between}
.foot-title{font-family:'Cormorant Garamond',serif;font-size:21px;color:var(--gold-ui);margin-bottom:16px}
.foot-title::after{content:'';display:block;width:38px;height:2px;background:var(--gold-ui);margin-top:12px}
.foot-studio{line-height:1.75}
.foot-studio b{color:#fff;font-weight:500}
.foot-upd{margin:14px 0 0;font-size:12.5px;color:rgba(255,255,255,.55)}\n.foot-legal{margin:14px 0 0;font-size:12.5px;color:rgba(255,255,255,.62)}
.foot-nav{display:flex;flex-wrap:wrap;gap:6px 18px;margin-top:24px;
          padding-top:20px;border-top:1px solid rgba(212,184,150,.32)}
.foot-nav a{text-decoration:none;opacity:.85}

/* кнопка «наверх»: появляется, когда страница прокручена */
.gotop{position:fixed;right:clamp(14px,2.4vw,28px);bottom:clamp(18px,3vw,32px);z-index:61;
  width:46px;height:46px;border:1px solid var(--line-gold);border-radius:50%;cursor:pointer;
  background:rgba(16,27,82,.88);color:var(--gold-ui);display:grid;place-items:center;
  box-shadow:0 10px 26px -11px rgba(11,19,64,.3);backdrop-filter:blur(8px);
  opacity:0;visibility:hidden;transform:translateY(10px);transition:opacity .22s,transform .22s,visibility .22s}
.gotop.is-on{opacity:1;visibility:visible;transform:none}
.gotop:hover{background:var(--navy);color:#fff}
.gotop svg{width:19px;height:19px;display:block}
@media(max-width:720px){.gotop{bottom:calc(74px + env(safe-area-inset-bottom));width:42px;height:42px}
  body.has-cart-fab .gotop{bottom:calc(136px + env(safe-area-inset-bottom))}
  /* В магазине корзина уже стоит полосой внизу — плавающая кнопка была бы
     второй такой же и только занимала бы угол. */
  .sticky-cart ~ .cart-fab{display:none}}
@media(prefers-reduced-motion:reduce){.gotop{transition:none}}

/* липкая кнопка на телефоне */
.sticky{position:fixed;left:0;right:0;bottom:0;z-index:60;padding:10px 16px calc(10px + env(safe-area-inset-bottom));
        background:rgba(255,255,255,.96);backdrop-filter:blur(10px);border-top:1px solid var(--line-gold);display:none}
.sticky .btn-gold{background:var(--cta);border-color:var(--cta);color:var(--cta-ink);font-weight:500}
.sticky .btn{width:100%}
@media(max-width:720px){
  body{font-size:16px;overflow-x:hidden}
  /* шапка на телефоне: первая строка — логотип, город и языки,
     вторая — мессенджеры во всю ширину, ниже — меню ровной сеткой 3×2 */
  .top-in{height:auto;min-height:56px;flex-wrap:wrap;gap:8px 10px;padding:9px 20px 7px}
  .brand{width:84px;height:40px}
  .brand .brand-top{height:30px}
  .brand .brand-sub{top:30px;height:10px;-webkit-mask-position:0 -30px;mask-position:0 -30px}
  .hero{padding:32px 0 28px}
  .hero-sm{padding:26px 0 20px}
  .top-tel{display:none}
  .top-in>.btn{display:none}        /* кнопка живёт в липкой панели внизу */
  .top-sp{flex:0 0 100%;height:0;order:3}   /* перенос строки: языки и мессенджеры идут ниже */
  /* первая строка — логотип и переключатель города, вторая — языки и мессенджеры */
  .city-sw{margin-right:auto;padding:5px 10px;font-size:12.5px;
           display:inline-flex;align-items:center;gap:5px}
  .city-sw span{display:inline;color:var(--gold-ui)}
  .city-sw::after{content:"⇄";font-size:12px;opacity:.85}
  .langs{order:4;gap:1px;flex:0 0 auto;margin-right:auto;padding-top:7px;
         border-top:1px solid rgba(226,193,120,.22)}
  .langs a{padding:9px 9px;font-size:12.5px;min-width:34px;text-align:center}
  .socs{order:5;flex:1 1 auto;justify-content:flex-end;gap:10px;padding-top:7px;
        border-top:1px solid rgba(226,193,120,.22)}
  .soc{width:34px;height:34px;border-radius:16px;background:rgba(255,255,255,.08)}
  .soc svg{width:19px;height:19px}
  .socs{flex-wrap:nowrap}
  .top{position:static}              /* на телефоне шапка не липнет: внизу есть кнопка */
  .nav-row{position:relative}
  .mainnav{display:flex;flex-wrap:wrap;overflow:visible;gap:0;padding:0}
  .nav-i{position:static;flex:1 0 33.333%;justify-content:center;align-items:center}
  .mainnav a.nav-a{flex:1;padding:11px 4px;font-size:14px;text-align:center}
  .has-sub{width:auto;flex-wrap:nowrap}
  .nav-sub{position:absolute;left:0;right:0;top:100%;width:auto;min-width:0;margin:0;padding:6px 0;z-index:45;
    background:var(--navy-light);border:0;border-top:1px solid rgba(226,193,120,.35);
    border-radius:0 0 12px 12px;box-shadow:0 16px 30px -13px rgba(11,19,64,.3)}
  .nav-sub a{padding:11px 16px;text-align:left}
  .sticky{display:block}
  section{padding:40px 0}
  footer{padding-bottom:84px}
  .proof{gap:16px}
  .stats{gap:22px}
  .stats b{font-size:34px}
  .where{word-break:break-word}
}

/* ─── декабрь: главная уходит в холодную гамму, над страницей идёт снег ─── */
body[data-page="home"] main{
  --rose:#EDF2FA; --rose-line:rgba(146,176,216,.42); --blush:#EDF2FA;
  --cream:#F5F8FD; --cream-deep:#E8EFF8;
  --line:#D9E2F0; --line-gold:rgba(146,176,216,.5);
  --navy:#101B52; --navy-deep:#080F30; --navy-light:#18275F}
/* фотоподложки секций собраны на жёстких rgba — на главной остужаем и их */
body[data-page="home"] .hero{
  background-image:linear-gradient(168deg,rgba(22,40,120,.62) 0%,rgba(14,26,92,.74) 46%,
    rgba(8,15,58,.92) 100%),url(/assets/photos/hero-bg.jpg);
  background-image:linear-gradient(168deg,rgba(22,40,120,.62) 0%,rgba(14,26,92,.74) 46%,
    rgba(8,15,58,.92) 100%),
    image-set(url(/assets/photos/hero-bg.webp) type("image/webp"),
              url(/assets/photos/hero-bg.jpg) type("image/jpeg"))}
@media(max-width:720px){
  body[data-page="home"] .hero{
    background-image:linear-gradient(176deg,rgba(14,26,92,.82) 0%,rgba(14,26,92,.74) 34%,
      rgba(8,15,58,.56) 72%,rgba(8,15,58,.64) 100%),url(/assets/photos/hero-bg-m.jpg);
    background-image:linear-gradient(176deg,rgba(14,26,92,.82) 0%,rgba(14,26,92,.74) 34%,
      rgba(8,15,58,.56) 72%,rgba(8,15,58,.64) 100%),
      image-set(url(/assets/photos/hero-bg-m.webp) type("image/webp"),
                url(/assets/photos/hero-bg-m.jpg) type("image/jpeg"))}
}
body[data-page="home"] .dark-photo::before{
  background-image:linear-gradient(170deg,rgba(14,26,92,.86),rgba(8,15,58,.92)),
    url(/assets/photos/what-bg.jpg);
  background-image:linear-gradient(170deg,rgba(14,26,92,.86),rgba(8,15,58,.92)),
    image-set(url(/assets/photos/what-bg.webp) type("image/webp"),
              url(/assets/photos/what-bg.jpg) type("image/jpeg"))}
body[data-page="home"] .rose-photo::before{
  background-image:linear-gradient(180deg,rgba(237,242,250,.88),rgba(237,242,250,.93)),
    url(/assets/photos/why-bg.jpg);
  background-image:linear-gradient(180deg,rgba(237,242,250,.88),rgba(237,242,250,.93)),
    image-set(url(/assets/photos/why-bg.webp) type("image/webp"),
              url(/assets/photos/why-bg.jpg) type("image/jpeg"))}
body[data-page="home"] .photo-band::after{
  background:linear-gradient(104deg,var(--navy-deep) 6%,rgba(8,15,58,.88) 42%,rgba(8,15,58,.30) 100%)}
/* снег: один тайл 400×400, двигаем transform — браузер считает это на видеокарте.
   Белые хлопья видно на тёмных секциях, голубые — на светлых. */
body[data-page="home"]::after{
  content:'';position:fixed;left:0;right:0;top:-400px;height:calc(100vh + 400px);
  z-index:9;pointer-events:none;background-repeat:repeat;background-size:400px 400px;
  background-image:
    radial-gradient(2px 2px at 36px 48px,rgba(255,255,255,.95),transparent),
    radial-gradient(1.5px 1.5px at 188px 22px,rgba(150,182,226,.85),transparent),
    radial-gradient(1.3px 1.3px at 96px 150px,rgba(255,255,255,.85),transparent),
    radial-gradient(2.2px 2.2px at 300px 96px,rgba(140,174,222,.7),transparent),
    radial-gradient(1.2px 1.2px at 248px 212px,rgba(255,255,255,.8),transparent),
    radial-gradient(1.7px 1.7px at 58px 286px,rgba(150,182,226,.75),transparent),
    radial-gradient(1.4px 1.4px at 352px 330px,rgba(255,255,255,.78),transparent),
    radial-gradient(1.9px 1.9px at 150px 368px,rgba(140,174,222,.65),transparent),
    radial-gradient(1.1px 1.1px at 268px 8px,rgba(255,255,255,.7),transparent),
    radial-gradient(1.6px 1.6px at 14px 198px,rgba(150,182,226,.6),transparent);
  animation:snowfall 22s linear infinite}
@keyframes snowfall{from{transform:translate3d(0,0,0)}to{transform:translate3d(0,400px,0)}}
@media(prefers-reduced-motion:reduce){
  body[data-page="home"]::after{animation:none}
  .ny-snow{animation:none}
}

/* бесплатная консультация на странице лазера — главный аргумент, поэтому
   отдельной карточкой, а не строчкой в тексте */
.conscta{padding:30px 0}
.cons-in{border:2px solid var(--gold-ui);border-radius:18px;background:var(--cream);
         padding:clamp(22px,3.4vw,34px)}
.cons-kicker{display:inline-block;font-family:'Jost',sans-serif;font-size:12px;font-weight:600;
   letter-spacing:.22em;text-transform:uppercase;color:var(--cta-ink);background:var(--gold-ui);
   padding:5px 14px;border-radius:999px;margin-bottom:14px}
.cons-in h2{font-size:clamp(25px,3.4vw,34px);margin-bottom:12px}
.cons-in h2::before{display:none}
.cons-in>p{font-size:16px;max-width:48em;margin-bottom:18px}
.cons-list{margin:0 0 22px;padding:0;list-style:none;display:grid;gap:9px}
.cons-list li{position:relative;padding-left:28px;font-size:15px;color:var(--muted)}
.cons-list li::before{content:'';position:absolute;left:0;top:4px;width:16px;height:16px;
   background:var(--gold-dark);
   -webkit-mask:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><path d='M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z'/></svg>") center/15px no-repeat;mask:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><path d='M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z'/></svg>") center/15px no-repeat}
/* кнопка записи, всплывающая после прокрутки (на телефоне её заменяет полоса внизу) */
.flybook{position:fixed;z-index:61;bottom:clamp(18px,3vw,32px);
   right:calc(clamp(14px,2.4vw,28px) + 58px);
   box-shadow:0 12px 28px -12px rgba(11,19,64,.34);
   opacity:0;visibility:hidden;transform:translateY(10px);
   transition:opacity .22s,transform .22s,visibility .22s}
.flybook.is-on{opacity:1;visibility:visible;transform:none}
@media(max-width:720px){.flybook{display:none}}
@media(prefers-reduced-motion:reduce){.flybook{transition:none}}

/* иллюстрация внутри текстового раздела: на широком экране рядом с текстом */
.art-img .art-row{display:grid;gap:20px}
@media(min-width:860px){
  .art-img .art-row{grid-template-columns:minmax(0,1fr) 300px;align-items:start;gap:28px}
}
.art-pic{margin:0}
.art-pic img{display:block;width:100%;height:auto;border-radius:18px;
             border:1px solid var(--line-gold)}
@media(max-width:859px){.art-pic{max-width:320px;margin:0 auto}}

/* статьи: список и сама статья — читать, а не продавать */
.jr-grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}
.jr-card{display:block;background:var(--surface);border:1px solid var(--line-gold);border-radius:4px;
  padding:22px 24px;text-decoration:none;color:inherit;transition:border-color .15s}
.jr-card:hover{border-color:var(--gold)}
.jr-card h3{margin:0 0 8px;font-size:21px}
.jr-card p{margin:0;color:var(--muted);font-size:15px;line-height:1.55}
.jr-more{display:inline-block;margin-top:12px;font-size:14px;color:var(--gold-dark)}
.wrap-narrow{max-width:720px}
.jr{padding:44px 0 56px}
.jr h1{margin:0 0 14px}
.jr-lead{font-size:19px;line-height:1.6;color:var(--ink);margin:0 0 10px}
.jr-date{font-size:13px;color:var(--muted);margin:0 0 30px}
.jr-sec{margin:0 0 28px}
.jr-sec h2{font-size:25px;margin:0 0 10px}
.jr-sec p{margin:0 0 12px;line-height:1.7}
.jr-faq{border-top:1px solid var(--line-gold);padding-top:26px}
.jr-q{margin:0 0 18px}
.jr-q h3{font-size:17px;margin:0 0 5px;font-family:Jost,sans-serif;font-weight:500}
.jr-q p{margin:0;color:var(--muted);line-height:1.65}
.pd{display:grid;grid-template-columns:minmax(0,400px) minmax(0,1fr);gap:30px;align-items:start}
.pd-pic{margin:0;border:1px solid var(--line-gold);border-radius:18px;overflow:hidden;background:#fff}
.pd-pic img{display:block;width:100%;height:auto}
.pd-facts{margin:0}
.pd-row{display:flex;justify-content:space-between;gap:18px;padding:11px 0;
        border-bottom:1px solid var(--line-gold)}
.pd-row dt{color:var(--muted)}
.pd-row dd{margin:0;font-weight:600;text-align:right}
.pd-cta{margin:22px 0 0}
.pd-th{font-size:19px;margin:28px 0 0}
.pd-terms{margin:12px 0 0;padding:0;list-style:none}
.pd-terms li{padding:6px 0 6px 18px;position:relative;color:var(--muted)}
.pd-terms-l{margin:10px 0 0;font-size:.92rem}
/* другие объёмы того же средства — прямо под составом заказа */
.pd-vols-l{margin:10px 0 0;font-size:.92rem;color:var(--muted)}
/* подбор с врачом — строкой под кнопками: четыре кнопки подряд уводили
   каталог на полтора экрана вниз на телефоне */
.hero-spec{margin:-14px 0 26px;font-size:.95rem;color:var(--muted)}
.hero-spec a{color:var(--ink);text-decoration:underline;
  text-underline-offset:3px;text-decoration-color:var(--line-gold)}
.pd-vols-l a{color:var(--ink)}
/* полоска согласия: снизу, поверх всего, но не на весь экран — читать
   страницу она не мешает, а ответить можно в один клик */
/* цвета здесь заданы прямо, а не переменными: в тёмной теме --ink
   становится светлым, и полоска превращалась в белый текст на кремовом */
.ccb{position:fixed;left:12px;right:12px;bottom:12px;z-index:90;max-width:720px;
  margin:0 auto;background:#0B1340;color:#fff;border-radius:14px;
  padding:14px 16px;box-shadow:0 10px 30px rgba(0,0,0,.28);
  display:flex;gap:14px;align-items:center;flex-wrap:wrap}
.ccb p{margin:0;flex:1 1 260px;font-size:.92rem;line-height:1.45;color:#fff}
.ccb a{color:#E8C6B0}
.ccb-btn{display:flex;gap:8px;flex:0 0 auto}
.ccb .btn-ghost{color:#fff;background:transparent;border-color:rgba(255,255,255,.55)}
/* на телефоне внизу уже стоят чат, «наверх» и полоса корзины — поднимаем
   полоску над ними, чтобы она ничего не закрывала */
@media(max-width:720px){.ccb{bottom:calc(136px + env(safe-area-inset-bottom));
  padding:12px 14px}.ccb-btn{width:100%;}.ccb-btn .btn{flex:1 1 0}}
.pd-terms li:before{content:"·";position:absolute;left:6px;font-weight:700;color:var(--gold-dark)}
@media(max-width:760px){.pd{grid-template-columns:1fr}}
.jr-next{margin:38px 0 0;padding-top:26px;border-top:1px solid var(--line-gold)}
.jr-next h2{font-size:22px}
.jr-next .more-list{margin-top:14px}
.jr-book{margin:20px 0 0}
.jr-back{margin:34px 0 0;padding-top:20px;border-top:1px solid var(--line-gold)}
.jr-back a{color:var(--gold-dark)}
@media(max-width:620px){.jr-lead{font-size:17px}.jr-sec h2{font-size:22px}}
.art-anim{margin:0}
.follicles{display:block;width:100%;height:auto;max-width:310px;margin:0 auto}
.follicles .skin{fill:none;stroke:var(--ink);stroke-width:1.6}
.follicles .follicle{fill:rgba(255,255,255,.55);stroke:var(--muted);stroke-width:1.4}
.follicles .hair{fill:none;stroke:var(--ink);stroke-width:2.6;stroke-linecap:round}
.follicles .energy{fill:none;stroke:var(--gold-dark);stroke-width:3;stroke-linecap:round;stroke-dasharray:18 220;stroke-dashoffset:18;opacity:0;filter:drop-shadow(0 0 3px rgba(214,181,125,.6))}
.follicles .bloom{fill:var(--gold);opacity:0;transform-box:fill-box;transform-origin:center}
.follicles .hair-g{transform-box:fill-box;transform-origin:50% 100%}
.follicles .root{fill:var(--gold-dark);opacity:0}
.laser-head{opacity:0;transform-box:view-box}
.head-body,.head-grip{fill:var(--ink)}
.head-grip{opacity:.72}
.head-win{fill:var(--gold)}
.beam{fill:var(--gold);opacity:0}
.probe{opacity:0;transform-box:view-box}
.probe-arm{fill:none;stroke:var(--muted);stroke-width:6.5;stroke-linecap:round}
.probe-tip{fill:none;stroke:var(--gold-dark);stroke-width:1.7;stroke-linecap:round}
.spark{opacity:0}
.spark path{fill:none;stroke:var(--gold-dark);stroke-width:1.5;stroke-linecap:round}
/* косметология: чешуйки сходят, рельеф выравнивается, влага остаётся */
.wave{opacity:0}
.flake{fill:var(--muted);opacity:.55}
.dew{fill:var(--gold);opacity:0}
/* трихология: волосы отрастают — рисуются от корня вверх и толстеют */
.sprout{fill:none;stroke:var(--ink);stroke-linecap:round;stroke-width:1.1;stroke-dasharray:100 240;stroke-dashoffset:100}
.feed{fill:var(--gold);opacity:0;transform-box:fill-box;transform-origin:center}
/* инъекции: складка до и после, объём под ней */
.crease,.smooth{fill:none;stroke:var(--ink);stroke-width:1.6}
.smooth{opacity:0}
.fill-vol{fill:var(--gold);opacity:0;transform-box:fill-box;transform-origin:center}
.syringe{opacity:0;transform-box:view-box}

/* Схемы крутятся по кругу без конца: один проход — 6 секунд, в конце пауза,
   дальше заново. Длительность у всех частей одна и та же: сдвиг между ними
   задаётся только задержкой, поэтому за сотню кругов они не разъедутся.
   Пока схема за экраном, круг стоит на паузе — не гоняем её впустую. */
@media(prefers-reduced-motion:no-preference){
  .follicles.is-on .energy{animation:hs-energy 6s cubic-bezier(.45,0,.55,1) var(--d) infinite}
  .follicles.is-on .bloom{animation:hs-bloom 6s ease-out var(--d) infinite}
  .follicles.is-on .hair-g{animation:hs-lift 6s cubic-bezier(.6,0,.8,.35) var(--d) infinite}
  .follicles.fol-laser.is-on .follicle,
  .follicles.fol-electro.is-on .follicle{animation:hs-fade 6s ease var(--d) infinite}
  .follicles.is-on .root{animation:hs-settle 6s ease var(--d) infinite}
  .follicles.is-on .laser-head{animation:hs-head 6s cubic-bezier(.3,0,.3,1) infinite}
  .follicles.is-on .head-win{animation:hs-win 6s linear infinite}
  .follicles.is-on .beam{animation:hs-beam 6s linear infinite}
  .follicles.is-on .probe{animation:hs-probe 6s cubic-bezier(.45,0,.4,1) infinite}
  .follicles.is-on .spark{animation:hs-spark 6s linear infinite}
  .follicles.is-on .wave{animation:hs-wave 6s linear infinite}
  .follicles.is-on .flake{animation:hs-flake 6s cubic-bezier(.4,0,.7,.4) var(--d) infinite}
  .follicles.is-on .dew{animation:hs-dew 6s ease var(--d) infinite}
  .follicles.is-on .sprout{animation:hs-sprout 6s cubic-bezier(.3,0,.4,1) var(--d) infinite}
  .follicles.is-on .feed{animation:hs-feed 6s ease-out calc(var(--d) - .3s) infinite}
  .follicles.is-on .syringe{animation:hs-syringe 6s cubic-bezier(.4,0,.4,1) infinite}
  .follicles.is-on .fill-vol{animation:hs-vol 6s ease-out infinite}
  .follicles.is-on .crease{animation:hs-crease 6s ease infinite}
  .follicles.is-on .smooth{animation:hs-smooth 6s ease infinite}
  .follicles.is-idle *{animation-play-state:paused}
}
/* кому анимации выключены — показываем осмысленный кадр, а не пустоту */
@media(prefers-reduced-motion:reduce){
  .follicles .root{opacity:1}
  .follicles .laser-head,.follicles .probe{opacity:1}
  .follicles .dew{opacity:.8}
  .follicles .sprout{stroke-dashoffset:0;stroke-width:2.5}
  .follicles .syringe{opacity:1}
}
@keyframes hs-energy{0%{opacity:1;stroke-dashoffset:18}10%{opacity:1;stroke-dashoffset:-102}11%,100%{opacity:0;stroke-dashoffset:-102}}
@keyframes hs-bloom{0%,8%{opacity:0;transform:scale(.3)}12%{opacity:.72;transform:scale(.7)}21%{opacity:0;transform:scale(1.15)}100%{opacity:0;transform:scale(.3)}}
@keyframes hs-lift{0%,12%{opacity:1;transform:translate(0,0)}25%{opacity:0;transform:translate(13px,-42px)}26%,90%{opacity:0;transform:translate(0,0)}100%{opacity:1;transform:translate(0,0)}}
@keyframes hs-fade{0%,13%{opacity:1;stroke-width:1.4}31%,90%{opacity:.4;stroke-width:1}100%{opacity:1;stroke-width:1.4}}
@keyframes hs-settle{0%,10%{opacity:0}18%,90%{opacity:1}100%{opacity:0}}
@keyframes hs-head{0%{opacity:0;transform:translate(-22px,-54px)}12%{opacity:1;transform:translate(0,-5px)}17%,55%{opacity:1;transform:translate(0,0)}70%{opacity:0;transform:translate(-14px,-40px)}71%,100%{opacity:0;transform:translate(-22px,-54px)}}
@keyframes hs-win{0%,14%{fill:var(--gold)}17%,22%{fill:var(--gold-light)}30%,100%{fill:var(--gold)}}
@keyframes hs-beam{0%,14%{opacity:0}18%{opacity:.3}24%{opacity:.22}32%,100%{opacity:0}}
@keyframes hs-probe{0%{opacity:0;transform:translate(-16px,-70px)}6%{opacity:1;transform:translate(0,-24px)}11%,19%{transform:translate(0,0)}23%{transform:translate(16px,-40px)}27%{transform:translate(68px,-28px)}30%,38%{transform:translate(68px,14px)}42%{transform:translate(90px,-30px)}46%{transform:translate(144px,-44px)}49%,57%{transform:translate(144px,-15px)}61%{transform:translate(165px,-36px)}65%{transform:translate(212px,-30px)}68%,78%{opacity:1;transform:translate(212px,5px)}86%{opacity:1;transform:translate(222px,-54px)}92%{opacity:0;transform:translate(230px,-96px)}93%,100%{opacity:0;transform:translate(-16px,-70px)}}
@keyframes hs-spark{0%,10%{opacity:0}12%{opacity:1}17%,29%{opacity:0}31%{opacity:1}36%,48%{opacity:0}50%{opacity:1}55%,67%{opacity:0}69%{opacity:1}74%,100%{opacity:0}}
@keyframes hs-wave{0%{opacity:0;transform:translateX(0)}5%,38%{opacity:1}44%,100%{opacity:0;transform:translateX(420px)}}
@keyframes hs-flake{0%{opacity:.55;transform:translate(0,0) rotate(0)}13%{opacity:0;transform:translate(16px,-30px) rotate(22deg)}14%,88%{opacity:0;transform:translate(0,0) rotate(0)}100%{opacity:.55;transform:translate(0,0) rotate(0)}}
@keyframes hs-dew{0%{opacity:0}12%,72%{opacity:.8}85%,100%{opacity:0}}
@keyframes hs-sprout{0%{stroke-dashoffset:100;stroke-width:1.1}28%,78%{stroke-dashoffset:0;stroke-width:2.5}92%,100%{stroke-dashoffset:100;stroke-width:1.1}}
@keyframes hs-feed{0%{opacity:0;transform:scale(.3)}5%{opacity:.7;transform:scale(.8)}13%,100%{opacity:0;transform:scale(1.2)}}
@keyframes hs-syringe{0%{opacity:0;transform:translate(-30px,16px)}10%{opacity:1;transform:translate(-8px,4px)}18%,40%{opacity:1;transform:translate(0,0)}52%{opacity:1;transform:translate(-26px,14px)}60%{opacity:0;transform:translate(-40px,22px)}61%,100%{opacity:0;transform:translate(-30px,16px)}}
@keyframes hs-vol{0%,20%{opacity:0;transform:scale(.25)}38%{opacity:.5;transform:scale(1)}72%{opacity:.3;transform:scale(1)}86%{opacity:0;transform:scale(1)}100%{opacity:0;transform:scale(.25)}}
@keyframes hs-crease{0%,34%{opacity:1}48%,80%{opacity:0}92%,100%{opacity:1}}
@keyframes hs-smooth{0%,34%{opacity:0}48%,80%{opacity:1}92%,100%{opacity:0}}
@media(max-width:859px){.follicles{max-width:250px}}

/* помощник — слева внизу, чтобы не спорить с кнопкой записи справа */
.hlp{position:fixed;left:clamp(14px,2.4vw,28px);bottom:clamp(18px,3vw,32px);z-index:62}
.hlp-open{width:52px;height:52px;border-radius:50%;cursor:pointer;display:grid;place-items:center;
   background:var(--navy);color:var(--gold-ui);border:1px solid var(--line-gold);
   box-shadow:0 10px 26px -11px rgba(11,19,64,.34)}
.hlp-open svg{width:24px;height:24px;display:block}
.hlp-open:hover{background:var(--navy-light)}
.hlp.is-open .hlp-open{display:none}
.hlp-box{position:relative;width:min(88vw,340px);background:var(--surface);border-radius:18px;
   border:1px solid var(--line-gold);box-shadow:0 18px 44px -18px rgba(11,19,64,.3);padding:18px 16px 14px}
.hlp-box[hidden]{display:none}
.hlp-x{position:absolute;top:6px;right:8px;width:30px;height:30px;border:0;background:none;
   font-size:24px;line-height:1;color:var(--muted);cursor:pointer;border-radius:50%}
.hlp-x:hover{background:var(--cream-deep);color:var(--ink)}
.hlp-h{font-family:'Cormorant Garamond',Georgia,serif;font-size:21px;font-weight:600;
   line-height:1.2;margin-bottom:10px;padding-right:22px}
.hlp-log{max-height:46vh;overflow-y:auto;display:grid;gap:8px;margin-bottom:10px}
.hlp-log:empty{display:none}
.hlp-m{font-size:13.5px;line-height:1.5;padding:9px 12px;border-radius:16px}
.hlp-bot{background:var(--cream);color:var(--ink);border:1px solid var(--line)}
.hlp-you{background:var(--navy);color:#fff;justify-self:end;max-width:85%}
.hlp-m a{color:var(--navy);font-weight:500}
.hlp-chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
.hlp-chip{font:inherit;font-size:12.5px;padding:6px 11px;border-radius:999px;cursor:pointer;
   background:#fff;border:1px solid var(--line-gold);color:var(--navy)}
.hlp-chip:hover{background:var(--cream)}
.hlp-cta{flex:1 0 100%;display:block;text-align:center;font:inherit;font-size:13.5px;
   font-weight:600;line-height:1.3;padding:11px 12px;border-radius:16px;
   background:var(--cta);color:var(--cta-ink);border:1px solid var(--cta);text-decoration:none}
.hlp-cta:hover{opacity:.9}
.hlp-more{margin-top:-4px}
.hlp-more[hidden]{display:none}
.hlp-form{display:flex;gap:6px;margin-bottom:10px}
.hlp-form input{flex:1;min-width:0;font:inherit;font-size:13.5px;padding:9px 11px;
   border:1px solid var(--line);border-radius:16px}
.hlp-form button{font:inherit;font-size:16px;line-height:1;width:40px;border-radius:16px;cursor:pointer;
   background:var(--navy);color:#fff;border:1px solid var(--navy)}
.hlp-ppl{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;font-size:12.5px;
   padding-top:10px;border-top:1px solid var(--line)}
.hlp-ppl span{color:var(--muted);flex:1 0 100%}
.hlp-ppl a{color:var(--navy);font-weight:500}
.hlp-auto{font-size:11.5px;color:var(--muted);margin-top:8px}
@media(max-width:720px){
  /* снизу уже висит полоса записи — поднимаем окошко над ней */
  .hlp{bottom:calc(74px + env(safe-area-inset-bottom));left:14px}
  .hlp-open{width:46px;height:46px}
  .hlp-log{max-height:38vh}
}
@media(prefers-reduced-motion:no-preference){
  .hlp-box{animation:hlp-in .18s ease-out}
  @keyframes hlp-in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
}

/* ───────── тема планшета: фотография за страницей и стеклянные панели ─────────
   Структура и порядок блоков не меняются — переопределены только поверхности,
   цвет текста и тени. Чтобы вернуть светлый сайт, достаточно убрать этот блок. */
:root{
  --surface:rgba(11,19,64,.62);
  --sblur:blur(28px) saturate(1.5);
  --cream:#0B1340; --cream-deep:#101B52;
  --rose:rgba(16,27,82,.5); --blush:rgba(16,27,82,.38); --lilac:rgba(11,19,64,.44);
  --ink:#F4EFE6; --muted:#AEB9D2;
  --line:rgba(255,255,255,.13); --line-gold:rgba(232,198,176,.3);
  --rose-line:rgba(232,198,176,.26);
  --gold-dark:#E8C6B0;
}
html{background:#070D2A}
body{background:transparent}
/* фотография стоит на месте, пока страница прокручивается поверх неё */
body::before{content:'';position:fixed;inset:0;z-index:-1;
  background-image:linear-gradient(rgba(7,13,42,.86),rgba(7,13,42,.94)),
                   url(/assets/photos/hero-bg.jpg);
  background-size:cover;background-position:center;background-repeat:no-repeat}

/* размытие — только на крупных и залипающих панелях, чтобы не грузить телефоны */
.alt,.nav-sub,.shop-bar,.sticky{-webkit-backdrop-filter:var(--sblur);
  backdrop-filter:var(--sblur)}

/* текст, который раньше лежал на светлом */
.btn-ghost,.rose .btn-ghost,.rev-trust-text,.alt .rev-trust-text,
.lilac .offer h3,.lilac .o-price b,.prod-ing summary,.art-item h3,.chip,
.ptab-h,body[data-page="services"] .ptab-h,.prow-price,details.qa summary,
.quick li,.ba-card>p,.proc-name,.cmp tbody th,.prod-stock.is-pre,
.prod[data-stock="pre"] .prod-order{color:var(--ink)}
.eq-link,.booknote a,.hlp-m a,.hlp-ppl a,.nav-sub a,.reviewed a{color:var(--gold-ui)}
.ic-prep li::before,.ic-prep .ic-ico,.infocard.ic-fits .ic-ico,
.infocard.ic-after .ic-ico{color:var(--gold-ui)}
.svc-list a:hover,.chip:hover,.btn-ghost:hover,
.prod[data-stock="pre"] .prod-order{border-color:var(--gold-ui)}

/* поля ввода — стекло со светлым текстом */
input,select,textarea{background:rgba(255,255,255,.08);color:var(--ink);
  border-color:rgba(255,255,255,.2)}
input::placeholder,textarea::placeholder{color:rgba(244,239,230,.55)}
/* светлые органы управления тоже переводим на стекло: иначе светлая подсказка
   в поле ложится на белый фон и пропадает */
.shop-find input,.shop-sort,.cart-form input[type=text],.cart-form input[type=tel],
.cart-form textarea,.cart-q button,.pnav button{
  background:rgba(255,255,255,.08);color:var(--ink);border-color:rgba(255,255,255,.22)}
/* подложка QR остаётся белой, иначе камера его не считает — значит и текст на ней тёмный */
.cart-qr{color:var(--navy-deep)}
.cart-qr h3,.cart-qr-t{color:var(--navy-deep)}
/* стрелки каруселей остаются белыми кружками: при наведении фон не затемняем */
.rc-btn:hover{background:#fff;border-color:var(--accent)}
/* подсказки помощника: стекло вместо белого, иначе на наведении текст пропадал */
.hlp-chip{background:rgba(255,255,255,.1);color:var(--ink);border-color:rgba(255,255,255,.22)}
.hlp-chip:hover{background:rgba(255,255,255,.2)}

/* У главной страницы свой холодный набор цветов (body[data-page="home"] main).
   Он задан на потомках и потому перебивает :root — значит переопределяем и его,
   иначе середина главной остаётся светлой, а текст на ней уже кремовый. */
body[data-page="home"] main{
  --rose:rgba(16,27,82,.5); --rose-line:rgba(232,198,176,.26);
  --blush:rgba(16,27,82,.38);
  --cream:#0B1340; --cream-deep:#101B52;
  --line:rgba(255,255,255,.13); --line-gold:rgba(232,198,176,.3)}

/* звёзды отзывов были тёмным золотом #7F6031 — на тёмной карточке пропадали */
.stars,.rev-trust-stars{color:#E8C6B0}
/* должность специалиста была тёмно-малиновой — тот же случай */
.role{color:#F2B5E8}
/* подпись под QR лежит на белой подложке, значит остаётся тёмной */
.cart-qr-h{color:var(--navy-deep)}
/* должность в карточке специалиста: .mate .role перебивал общее правило */
.mate .role{color:#F2B5E8}
/* стрелка в шагах сертификата была нарисована цветом линии — почти невидима */
.gb-arrow{color:rgba(232,198,176,.75)}
/* кнопка записи в шапке была ярко-розовой с белым текстом: контраста не хватало,
   и она же спорила с персиковой кнопкой на главной. Теперь одна на всём сайте. */
.btn-sm{background:var(--cta);border-color:var(--cta);color:var(--cta-ink)}
/* ...но «ghost» остаётся прозрачной, иначе светлый текст лёг на персик */
.btn-ghost.btn-sm{background:transparent;border-color:var(--accent);color:var(--ink)}
/* Страницы услуг писали цены и ссылки ярко-розовым #FF2E88: на кремовом фоне
   он читался, на тёмном даёт 2,9–4,0 вместо 4,5. Берём светлее, тон тот же. */
body[data-page="services"] .prow-price,
body[data-page="services"] .cmp tbody th,
body[data-page="services"] .more-list a,
body[data-page="services"] .more-list span.more-flat{color:#FFA3C8}
body[data-page="services"] .more-list a{border-color:#FFA3C8}

/* фаска по краю панели — то, из-за чего они выглядят стеклом, а не краской */
.card,.offer,.alt,.svc-card,.ptable,.rev,.step,.prod,.note,.quick,.infocard,
.jr-card,.ba-card,.proc,.studio,.hlp-box,.prow-body,.pgroup,.svc-block,.fact,
.c-pack,.mate,.bookframe,.gift-sums li,.gb-rows li{
  box-shadow:inset 0 0 0 1px rgba(255,255,255,.07),
             inset 0 20px 36px -32px rgba(255,255,255,.3),
             0 24px 60px -34px rgba(2,5,22,.7)}
"""



# ───────────────────────────── микроразметка ─────────────────────────────
BASE = 'https://hi-sisters.clinic'
SCHEMA_TYPE = {'ru': 'HealthAndBeautyBusiness'}


def jld(obj):
    return ('<script type="application/ld+json">%s</script>'
            % json.dumps(obj, ensure_ascii=False, separators=(',', ':')))


# Юридическое лицо чешской студии: сверено с государственным реестром ARES
# 26.11.2026. По § 435 гражданского кодекса ЧР эти данные положено указывать,
# а поиску и ассистентам они подтверждают, что за сайтом стоит реальная фирма.
LEGAL = {'prague': {'name': 'Hi sisters s.r.o.', 'ico': '17522552'}}


def biz_schema(lang, city):
    """Клиника: адрес, координаты, часы, телефон, соцсети, вилка цен.
    Рейтинг Google здесь не указываем — размечать чужие отзывы нельзя."""
    st = studios[city]
    name = 'Hi Sisters Clinic %s' % st['city'].get(lang, st['city']['en'])
    hours = [{'@type': 'OpeningHoursSpecification',
              'dayOfWeek': ['https://schema.org/' + {'Mo':'Monday','Tu':'Tuesday','We':'Wednesday',
                            'Th':'Thursday','Fr':'Friday','Sa':'Saturday','Su':'Sunday'}[d]
                            for d in st['days'].split(',')],
              'opens': st['opens'], 'closes': st['closes']}]
    return {
        '@context': 'https://schema.org', '@type': 'HealthAndBeautyBusiness',
        '@id': '%s/%s/%s/#business' % (BASE, lang, city),
        'name': name, 'url': '%s/%s/%s/' % (BASE, lang, city),
        'image': BASE + '/assets/laser.jpg',
        'telephone': st['phone'], 'email': st.get('email', ''), 'priceRange': '$$',
        'currenciesAccepted': 'CZK' if city == 'prague' else 'EUR',
        **({'legalName': LEGAL[city]['name'], 'taxID': LEGAL[city]['ico'],
            'identifier': {'@type': 'PropertyValue', 'propertyID': 'ICO',
                           'value': LEGAL[city]['ico']}} if city in LEGAL else {}),
        'address': {'@type': 'PostalAddress', 'streetAddress': st['street'],
                    'addressLocality': st['city_en'], 'postalCode': st['zip'],
                    'addressCountry': st['country']},
        'geo': {'@type': 'GeoCoordinates', 'latitude': st['lat'], 'longitude': st['lng']},
        'openingHoursSpecification': hours,
        'areaServed': {'@type': 'City', 'name': st['city_en']},
        'knowsLanguage': ['ru', 'uk', 'cs', 'en', 'es'],
        # карты не принимаем — наличные и QR-код (подтверждено Анной)
        'paymentAccepted': 'Cash, QR code payment',
        'sameAs': ['https://www.instagram.com/' + h for h in st.get('instagram', [])]
                  + (['https://www.threads.com/@' + st['threads']] if st.get('threads') else [])
                  + ([st['maps']] if st.get('maps') else []),
        'hasMap': st.get('maps', ''),
        # ассистенту мало знать, что запись есть: нужен адрес, куда вести человека
        'potentialAction': {
            '@type': 'ReserveAction',
            'name': HERO[lang]['cta'],
            'target': {'@type': 'EntryPoint',
                       'urlTemplate': (BASE + book_href(lang, city)
                                       if book_href(lang, city).startswith('/')
                                       else book_href(lang, city)),
                       'inLanguage': lang,
                       'actionPlatform': ['https://schema.org/DesktopWebPlatform',
                                          'https://schema.org/MobileWebPlatform']},
            'result': {'@type': 'Reservation', 'name': name}},
        'makesOffer': [
            {'@type': 'Offer', 'itemOffered': {'@type': 'Service',
             'name': (services[k]['card'].get(lang) or services[k]['card']['ru'])['title']}}
            for k in services if city in services[k]['cities'] and services[k]['card'].get(lang)],
    }


ORG_REF = {'@type': 'Organization', '@id': BASE + '/#org',
           'name': 'Hi Sisters Clinic', 'url': BASE + '/'}


# О чём клиника: по этому списку поисковики и ассистенты понимают,
# на какие вопросы её уместно предлагать. Только то, что мы правда делаем.
KNOWS_ABOUT = {
 'ru': ['Лазерная эпиляция', 'Электроэпиляция', 'Эпиляция лица', 'Эпиляция бикини',
        'Косметология', 'Чистка лица', 'Химические пилинги', 'Трихология',
        'Лечение выпадения волос', 'Инъекционная косметология', 'Биоревитализация',
        'Профессиональная косметика', 'Обучение лазерной эпиляции',
        'Обучение электроэпиляции'],
 'uk': ['Лазерна епіляція', 'Електроепіляція', 'Епіляція обличчя', 'Епіляція бікіні',
        'Косметологія', 'Чищення обличчя', 'Хімічні пілінги', 'Трихологія',
        'Лікування випадіння волосся', 'Ін’єкційна косметологія', 'Біоревіталізація',
        'Професійна косметика', 'Навчання лазерної епіляції',
        'Навчання електроепіляції'],
 # по-чешски инъекционных услуг не называем вовсе — решение Анны 01.01.2027
 'cs': ['Laserová epilace', 'Elektroepilace', 'Epilace obličeje', 'Epilace bikin',
        'Kosmetologie', 'Čištění pleti', 'Chemické peelingy', 'Trichologie',
        'Léčba padání vlasů', 'Mikroproudová terapie', 'Masáž obličeje',
        'Profesionální kosmetika', 'Kurzy laserové epilace', 'Kurzy elektroepilace'],
 'en': ['Laser hair removal', 'Electrolysis', 'Facial hair removal', 'Bikini hair removal',
        'Cosmetology', 'Facial cleansing', 'Chemical peels', 'Trichology',
        'Hair loss treatment', 'Injectable cosmetology', 'Biorevitalisation',
        'Professional skin care products', 'Laser hair removal training',
        'Electrolysis training'],
 'es': ['Depilación láser', 'Electrólisis', 'Depilación facial', 'Depilación de ingles',
        'Cosmetología', 'Limpieza facial', 'Peelings químicos', 'Tricología',
        'Tratamiento de la caída del cabello', 'Cosmetología inyectable',
        'Biorrevitalización', 'Cosmética profesional', 'Cursos de depilación láser',
        'Cursos de electrólisis'],
}


def org_schema(lang, city):
    """Организация и сайт: логотип, соцсети, языки. На это опираются
    карточка бренда в поиске и ответы ассистентов, когда их спрашивают «кто это»."""
    st = studios[city]
    same = ['https://www.instagram.com/' + h for h in st.get('instagram', [])]
    if st.get('threads'):
        same.append('https://www.threads.com/@' + st['threads'])
    if st.get('maps'):
        same.append(st['maps'])
    org = {
        '@type': 'Organization',
        '@id': BASE + '/#org',
        'name': 'Hi Sisters Clinic',
        'alternateName': 'Hi Sisters',
        'url': BASE + '/',
        'logo': {'@type': 'ImageObject', 'url': BASE + '/assets/logo.svg'},
        'image': BASE + '/assets/og.jpg',
        'email': st.get('email', ''),
        'sameAs': same,
        'contactPoint': [{'@type': 'ContactPoint', 'telephone': studios[c]['phone'],
                          'contactType': 'reservations',
                          'areaServed': studios[c]['country'],
                          'availableLanguage': ['ru', 'uk', 'cs', 'en', 'es']}
                         for c in CITIES],
        # факты со страницы «О нас»: год открытия, размер команды, города
        'foundingDate': '2019',
        'numberOfEmployees': {'@type': 'QuantitativeValue', 'value': 7},
        'knowsLanguage': ['ru', 'uk', 'cs', 'en', 'es'],
        'knowsAbout': KNOWS_ABOUT.get(lang, KNOWS_ABOUT['en']),
        'areaServed': [{'@type': 'City', 'name': studios[c]['city_en']} for c in CITIES],
        'location': [{'@id': '%s/%s/%s/#business' % (BASE, lang, c)} for c in CITIES],
        'founder': {'@type': 'Person', 'name': 'Anna Nichyporuk',
                    'alternateName': 'Анна Ничипорук'},
    }
    site = {
        '@type': 'WebSite',
        '@id': BASE + '/#website',
        'url': BASE + '/',
        'name': 'Hi Sisters Clinic',
        'inLanguage': lang,
        'publisher': ORG_REF,
    }
    return jld({'@context': 'https://schema.org', '@graph': [org, site]})


def team_schema(lang, city):
    """Специалисты клиники: имя, роль, опыт. Для медицинских тем поисковики
    и ассистенты смотрят в первую очередь на то, кто стоит за текстом."""
    out = []
    for m in team:
        if city not in (m.get('cities') or CITIES):
            continue
        nm = (m.get('name') or {}).get(lang) or (m.get('name') or {}).get('ru')
        role = (m.get('role') or {}).get(lang) or (m.get('role') or {}).get('ru')
        desc = (m.get('desc') or {}).get(lang) or (m.get('desc') or {}).get('ru')
        if not nm:
            continue
        person = {'@type': 'Person', 'name': nm, 'jobTitle': role,
                  'worksFor': ORG_REF,
                  'workLocation': {'@id': '%s/%s/%s/#business' % (BASE, lang, city)}}
        if m.get('sameAs'):
            person['sameAs'] = m['sameAs']
        if m.get('knows'):
            person['knowsAbout'] = [KNOWS_ABOUT.get(lang, KNOWS_ABOUT['en'])[i]
                                    for i in m['knows']
                                    if i < len(KNOWS_ABOUT.get(lang, KNOWS_ABOUT['en']))]
        if desc:
            person['description'] = desc
        if m.get('img'):
            person['image'] = BASE + '/assets/team/' + m['img']
        out.append(person)
    if not out:
        return ''
    return jld({'@context': 'https://schema.org', '@graph': out})


REVIEWED_SERVICES = ('cosmetology', 'trichology', 'injections')
REVIEWER_PHOTO = 'maria'
TEAM_LBL = {'ru': 'Наша команда', 'uk': 'Наша команда', 'cs': 'Náš tým',
            'en': 'Our team', 'es': 'Nuestro equipo'}
REVIEWED_LBL = {
 'ru': 'Текст проверила %s, %s.',
 'uk': 'Текст перевірила %s, %s.',
 'cs': 'Text zkontrolovala %s, %s.',
 'en': 'Reviewed by %s, %s.',
 'es': 'Texto revisado por %s, %s.',
}


def reviewer(lang):
    """Врач, которая вычитывает тексты процедур. Данные — из content/team.json."""
    for m in team:
        if m.get('photo') == REVIEWER_PHOTO:
            nm = (m.get('name') or {}).get(lang) or (m.get('name') or {}).get('ru')
            role = (m.get('role') or {}).get(lang) or (m.get('role') or {}).get('ru')
            return (nm, role, m) if nm else None
    return None


def reviewed_note(lang, city):
    """Видимая строка «текст проверила врач» — то же, что в разметке.

    Поиск засчитывает reviewedBy только тогда, когда человек видит это на странице,
    а не только в коде.
    """
    r = reviewer(lang)
    if not r:
        return ''
    nm, role, _ = r
    txt = REVIEWED_LBL[lang] % (e(nm), e((role or '').lower()))
    return ('<section class="reviewed"><div class="wrap"><p>%s '
            '<a href="/%s/%s/%s">%s</a></p></div></section>'
            % (txt, lang, city, REL['about'], e(TEAM_LBL[lang])))


def reviewed_by(lang, city):
    """Узел Person для reviewedBy у страницы."""
    r = reviewer(lang)
    if not r:
        return None
    nm, role, m = r
    person = {'@type': 'Person', 'name': nm, 'jobTitle': role, 'worksFor': ORG_REF,
              'workLocation': {'@id': '%s/%s/%s/#business' % (BASE, lang, city)}}
    if m.get('img'):
        person['image'] = BASE + '/assets/team/' + m['img']
    return person


# Разметки VideoObject на сайте нет намеренно. Все ролики здесь фоновые:
# без звука, без управления, с aria-hidden и tabindex="-1". Google на такие
# отвечал «видео не отображается на странице просмотра» и не индексировал их,
# и был прав: объявлять фон видеоконтентом — обещать то, чего на странице нет.
# Разметку заслуживает только настоящий ролик: видимый, с проигрывателем и
# собственным описанием. Появится такой — писать разметку заново, под него.


def faq_schema(items):
    if not items:
        return ''
    return jld({'@context': 'https://schema.org', '@type': 'FAQPage',
                'mainEntity': [{'@type': 'Question', 'name': f['q'],
                                'acceptedAnswer': {'@type': 'Answer', 'text': f['a']}}
                               for f in items]})


SKIP_LBL = {'ru': 'К содержимому', 'uk': 'До вмісту', 'cs': 'Na obsah',
            'en': 'Skip to content', 'es': 'Ir al contenido'}
CRUMB_LBL = {'ru': 'Вы здесь', 'uk': 'Ви тут', 'cs': 'Kde jste',
             'en': 'Breadcrumb', 'es': 'Migas de pan'}
NAV_LBL = {'ru': 'Разделы сайта', 'uk': 'Розділи сайту', 'cs': 'Sekce webu',
           'en': 'Site sections', 'es': 'Secciones del sitio'}
FOOT_LBL = {'ru': 'Ссылки в подвале', 'uk': 'Посилання в підвалі', 'cs': 'Odkazy v zápatí',
            'en': 'Footer links', 'es': 'Enlaces del pie'}


def crumb_bar(lang, city, trail):
    """Видимая цепочка «Hi Sisters › Услуги › Лазерная эпиляция».

    Та же цепочка, что в разметке BreadcrumbList: поиск любит, когда разметка
    описывает то, что человек действительно видит на странице.
    """
    items = ['<li><a href="/%s/%s/">Hi Sisters</a></li>' % (lang, city)]
    for nm, rel in trail[:-1]:
        items.append('<li><a href="/%s/%s/%s">%s</a></li>' % (lang, city, rel, e(nm)))
    items.append('<li><span aria-current="page">%s</span></li>' % e(trail[-1][0]))
    return ('<nav class="crumb" aria-label="%s"><div class="wrap"><ol>%s</ol></div></nav>'
            % (e(CRUMB_LBL[lang]), ''.join(items)))


def crumbs(lang, city, trail):
    """trail: [(название, путь), …] — путь относительно /<язык>/<город>/."""
    items = [{'@type': 'ListItem', 'position': 1,
              'name': 'Hi Sisters Clinic', 'item': '%s/%s/%s/' % (BASE, lang, city)}]
    for i, (nm, rel) in enumerate(trail, start=2):
        items.append({'@type': 'ListItem', 'position': i, 'name': nm,
                      'item': '%s/%s/%s/%s' % (BASE, lang, city, rel)})
    return jld({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': items})


def service_schema(lang, city, key, price_from):
    st = studios[city]
    card = services[key]['card'].get(lang) or services[key]['card']['ru']
    pg = services[key]['page'].get(lang) or {}
    obj = {'@context': 'https://schema.org', '@type': 'Service',
           'name': pg.get('title') or card['title'],
           'description': (pg.get('intro') or card['desc'])[:300],
           'serviceType': card['title'],
           'provider': {'@id': '%s/%s/%s/#business' % (BASE, lang, city)},
           'areaServed': st['city_en'],
           'url': '%s/%s/%s/%s/' % (BASE, lang, city, key)}
    if price_from:
        obj['offers'] = {'@type': 'Offer', 'price': price_from,
                         'priceCurrency': 'CZK' if city == 'prague' else 'EUR',
                         'availability': 'https://schema.org/InStock'}
    return jld(obj)


def price_min(group, lang):
    grp = prices['groups'].get(group) or {}
    vals = [n for n in (_num(r) for r in (grp.get(lang) or grp.get('ru') or [])) if n]
    return min(vals) if vals else None


# ─────────────────────────── общий каркас страницы ───────────────────────────

# Версия стилей в адресе: браузер и прокси не держат старый файл после правок.
CSSVER = hashlib.md5(css().encode('utf-8')).hexdigest()[:8]

OG_LOCALE = {'ru': 'ru_RU', 'uk': 'uk_UA', 'cs': 'cs_CZ', 'en': 'en_GB', 'es': 'es_ES'}


OG_SIZE = {'/assets/photos/hero-cosmetics.jpg': (1600, 900)}


def head(lang, city, title, desc, rel='', langs=None, section='', noindex=False,
         og_image=None, og_size=None):
    base = 'https://hi-sisters.clinic'
    ls_ = langs or LANGS
    alts = '\n'.join('  <link rel="alternate" hreflang="%s" href="%s/%s/%s/%s">' % (l, base, l, city, rel)
                     for l in ls_)
    robots = '<meta name="robots" content="noindex,follow">' if noindex else ''
    og_img = og_image or '/assets/og.jpg'
    og_w, og_h = (og_size or OG_SIZE.get(og_img)
                  or ((1600, 720) if og_image else (1200, 630)))
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{base}/{lang}/{city}/{rel}">
{robots}
<meta property="og:type" content="website">
<meta property="og:site_name" content="Hi Sisters Clinic">
<meta property="og:locale" content="{OG_LOCALE[lang]}">
{"".join(f'<meta property="og:locale:alternate" content="{OG_LOCALE[l]}">' for l in LANGS if l != lang)}
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{base}/{lang}/{city}/{rel}">
<meta property="og:image" content="{base}{og_img}">
<meta property="og:image:width" content="{og_w}">
<meta property="og:image:height" content="{og_h}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{base}{og_img}">

{alts}
  <link rel="alternate" hreflang="x-default" href="{base}/{'cs' if 'cs' in ls_ else ls_[0]}/prague/{rel}">
<meta name="google-site-verification" content="w0gr_xIGKVAPVdWsNGRQxfjPjKZGN87bxB6bOTXDnwI"><link rel="preload" as="image" media="(max-width:720px)" href="/assets/photos/hero-bg-m.webp" type="image/webp"><link rel="preload" as="image" media="(min-width:721px)" href="/assets/photos/hero-bg.webp" type="image/webp"><link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600&family=Jost:wght@300;400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/app.css?v={CSSVER}">
<link rel="icon" href="/favicon.svg">
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}/* Пока человек не ответил, аналитика и реклама не пишут ничего:   отказ стоит по умолчанию, а не согласие. */gtag('consent','default',{{ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'denied',functionality_storage:'granted',security_storage:'granted',wait_for_update:600}});try{{if(localStorage.getItem('hs-cc')==='all')gtag('consent','update',{{ad_storage:'granted',ad_user_data:'granted',ad_personalization:'granted',analytics_storage:'granted'}});}}catch(e){{}}</script>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-K921K357QH"></script>
<script>
gtag('js',new Date());gtag('config','AW-18276095826');gtag('config','G-K921K357QH');
addEventListener('click',function(ev){{
  var c=document.body.dataset.city,g=document.documentElement.lang;
  var a=ev.target.closest('[data-book]');
  if(a){{gtag('event','booking_click',{{studio:a.dataset.book||c,lang:g}});return;}}
  var l=ev.target.closest('a[href]');if(!l)return;
  var h=l.getAttribute('href')||'';
  if(h.indexOf('tel:')===0){{gtag('event','phone_click',{{studio:c,lang:g}});return;}}
  /* мессенджеры: до 01.12.2026 эти клики никуда не считались,
     а клиники пишут в WhatsApp чаще, чем звонят */
  var ch=h.indexOf('wa.me')>-1?'whatsapp':h.indexOf('t.me')>-1?'telegram':
         h.indexOf('m.me')>-1?'messenger':h.indexOf('instagram.com')>-1?'instagram':
         h.indexOf('sms:')===0?'sms':h.indexOf('mailto:')===0?'email':'';
  if(ch)gtag('event','contact_click',{{channel:ch,studio:c,lang:g}});
}},true);
</script>
</head>
<body data-city="{city}" data-page="{section}"><a class="skip" href="#main">{e(SKIP_LBL[lang])}</a>"""



# Формулировки старого сайта — Анне они нравились, оставляем дословно.
CLIENTS_LBL = {'ru': 'довольных клиентов', 'uk': 'задоволених клієнтів',
               'cs': 'spokojených klientů', 'en': 'happy clients',
               'es': 'clientes satisfechos'}
GOOGLE_ON = {'ru': 'на Google', 'uk': 'на Google', 'cs': 'na Googlu',
             'en': 'on Google', 'es': 'en Google'}


def trust_text(city, lang):
    """«5,0 на Google · 211 отзывов» — как было на старом сайте."""
    n = studios[city].get('reviews', 0)
    return '%s %s · %d %s' % (rating(city, lang), GOOGLE_ON[lang], n, rev_word(n, lang))


def trust_link(city, lang, cls='rev-trust'):
    maps = studios[city].get('maps', '#')
    return ('<a class="%s" href="%s" target="_blank" rel="noopener">'
            '<span class="rev-trust-stars">★★★★★</span>'
            '<span class="rev-trust-text">%s</span></a>'
            % (cls, maps, e(trust_text(city, lang))))


def clients_badge(lang):
    """Плашка с аватарами и числом клиентов."""
    # стоковые портреты, не наши мастерицы: это плашка про клиенток
    avas = ''.join('<img src="/assets/clients/c%d.jpg" alt="" loading="lazy" '
                   'width="220" height="220">' % n for n in (1, 2, 3))
    return ('<div class="hero-badge"><div class="hero-badge-avatars">%s</div>'
            '<div class="hero-badge-text"><span class="hero-badge-num">+8000</span>'
            '<span class="hero-badge-lbl">%s</span></div></div>'
            % (avas, e(CLIENTS_LBL[lang])))


CLIENTS_SHORT = {'ru': 'клиентов', 'uk': 'клієнток', 'cs': 'klientek',
                 'en': 'clients', 'es': 'clientas'}


SOCIAL_SVG = {
 'whatsapp': '<path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5.1-1.3A10 10 0 1 0 12 2Z"/>'
             '<path d="M9 7.8c.2-.4.5-.4.7-.4h.5c.2 0 .4.1.6.5l.8 1.9c.1.2 0 .4-.1.5"/>'
             '<path d="M11.5 10.3l-.4.5c-.2.2-.3.4-.1.6.9 1.4 2.1 2.5 3.6 3.1.3.1.5.1.7-.1"/>'
             '<path d="M15.3 14.4l.7-.8c.2-.2.4-.2.6-.1l1.8.9c.2.1.4.2.4.4"/>',
             'viber': '<path d="M12 2.5c-4.6 0-8.3 2.9-8.3 7.6 0 2.4 1 4.4 2.7 5.7v4.2l3-2c.8.2 1.7.3 2.6.3'
          ' 4.6 0 8.3-2.9 8.3-7.6S16.6 2.5 12 2.5Z"/>'
          '<path d="M9.2 7.9c.2-.3.4-.3.6-.3h.4c.2 0 .3 0 .5.4l.6 1.5c.1.2 0 .3-.1.4l-.3.4c-.1.1-.2.2-.1.4'
          '.2.3.6 1 1.3 1.6.9.8 1.6 1.1 1.8 1.2.2 0 .3 0 .5-.1l.5-.6c.1-.2.3-.2.5-.1l1.4.7c.1.1.3.2.3.3'
          ' 0 .2 0 .7-.2 1-.3.3-.9.7-1.3.7-1 .1-1.9-.2-3.5-1.1-1.8-1.1-3-3.1-3.1-3.2-.1-.2-.7-1-.7-1.9'
          ' 0-.9.4-1.3.6-1.5Z"/><path d="M12.8 6.4a3.9 3.9 0 0 1 3.6 3.6"/>',
 'telegram': '<path d="M21.6 4.3 2.9 11.5c-.9.4-.9.9-.2 1.1l4.6 1.4 1.8 5.4c.2.6.4.8 1 .4l2.5-1.9 4.5 3.3'
             'c.8.5 1.4.2 1.6-.8l3-13.9c.3-1.3-.5-1.8-1.1-1.2Z"/>'
             '<path d="m8 14.3 9.6-6-7.4 7.2-.3 3.4"/>',
 'instagram': '<rect x="3" y="3" width="18" height="18" rx="5.4"/>'
              '<circle cx="12" cy="12" r="4.1"/><circle cx="17.3" cy="6.7" r="1.1"/>',
}

SOCIAL_SVG_EXTRA = {
 'tiktok': '<path fill="currentColor" d="M16.6 5.8a4.3 4.3 0 0 1-1.1-2.8h-2.9v11.6a2.4 2.4 0 1 1-2-2.4V9.2a5.3 5.3 0 1 0 4.9 5.3V9.1a7 7 0 0 0 4 1.3V7.5a4.3 4.3 0 0 1-2.9-1.7z"/>',
 'threads': '<path fill="currentColor" d="M12.2 21c-2.6 0-4.6-.8-5.9-2.5C5 16.9 4.4 14.8 4.4 12s.6-4.9 1.9-6.5C7.6 3.8 9.6 3 12.2 3c1.8 0 3.3.4 4.5 1.2 1.1.8 1.9 1.9 2.4 3.3l-1.9.6c-.7-2.1-2.3-3.2-4.9-3.2-1.9 0-3.3.6-4.2 1.8-.9 1.2-1.4 2.9-1.4 5.3s.5 4.1 1.4 5.3c.9 1.2 2.3 1.8 4.2 1.8 1.6 0 2.8-.3 3.6-1 .8-.6 1.2-1.4 1.2-2.3 0-.8-.3-1.4-.9-1.9a4 4 0 0 0-1.3-.7c-.2 1.3-.7 2.3-1.4 2.9-.7.6-1.6.9-2.7.9-1 0-1.9-.3-2.5-.9-.6-.6-.9-1.3-.9-2.2 0-1 .4-1.8 1.2-2.4.8-.6 1.9-.9 3.3-.9.5 0 1 0 1.5.1-.1-1.3-.8-2-2.1-2-.8 0-1.5.3-2.1.9l-1.3-1.3c.9-.9 2.1-1.4 3.4-1.4 2.6 0 4 1.4 4.1 4.2 1.9.7 2.9 2 2.9 3.9 0 1.5-.6 2.7-1.8 3.7-1.2.9-2.9 1.4-5 1.4zm.3-7.2c-1.7 0-2.6.5-2.6 1.4 0 .8.6 1.2 1.6 1.2 1.4 0 2.2-.9 2.4-2.5-.5-.1-.9-.1-1.4-.1z"/>',
}

SOCIAL_LBL = {
 'tiktok': 'TikTok', 'threads': 'Threads','whatsapp': 'WhatsApp', 'viber': 'Viber',
              'telegram': 'Telegram', 'instagram': 'Instagram'}


def ig_main(city, lang):
    """Instagram под язык страницы: у студий есть аккаунты на разных языках,
    и человеку нужен тот, где посты он сможет прочитать."""
    st = studios[city]
    return (st.get('instagram_lang') or {}).get(lang) or (st.get('instagram') or [''])[0]


def social_links(city, lang):
    """Мессенджеры по телефону студии, Instagram — свой у каждого города."""
    st = studios[city]
    digits = re.sub(r'[^0-9]', '', st['phone'])
    ig = ig_main(city, lang)
    out = [('whatsapp', 'https://wa.me/%s' % digits),
           ('viber', 'viber://chat?number=%%2B%s' % digits),
           ('telegram', 'https://t.me/+%s' % digits)]
    if ig:
        out.append(('instagram', 'https://www.instagram.com/%s' % ig))
    if st.get('tiktok'):
        out.append(('tiktok', 'https://www.tiktok.com/@%s' % st['tiktok'].lstrip('@')))
    if st.get('threads'):
        out.append(('threads', 'https://www.threads.com/@%s' % st['threads'].lstrip('@')))
    return ''.join(
        '<a class="soc soc-%s" href="%s" target="_blank" rel="noopener" '
        'aria-label="%s" title="%s"><svg viewBox="0 0 24 24" aria-hidden="true">%s</svg></a>'
        % (k, u, SOCIAL_LBL.get(k, k), SOCIAL_LBL.get(k, k),
           SOCIAL_SVG.get(k) or SOCIAL_SVG_EXTRA.get(k, '')) for k, u in out)


NAV_ALL = {"ru": "Все услуги", "uk": "Усі послуги", "cs": "Všechny služby", "en": "All services", "es": "Todos los servicios"}
# порядок пунктов подменю «Услуги» — как в техзадании
NAV_SUB = ['cosmetology', 'laser', 'electro', 'trichology', 'injections']


def nav_submenu(lang, city, rel):
    """Выпадающее меню услуг: направления города плюс ссылка на весь список."""
    out = []
    for k in NAV_SUB:
        svc = services.get(k) or {}
        if city not in svc.get('cities', []) or not (svc.get('page') or {}).get(lang):
            continue
        out.append((k + '/', svc['page'][lang]['title']))
    # Анна 30.12.2026: подбор пакета пока спрятан — страница собирается,
    # но ссылок на неё на сайте нет. Вернуть: раскомментировать строку.
    # out.append((REL['package'], nav_label('package', lang)))
    out.append((REL['services'], NAV_ALL[lang]))
    # отметку текущего раздела несёт верхний пункт, в подменю только подсветка
    return ''.join('<a href="/%s/%s/%s"%s>%s</a>'
                   % (lang, city, r, ' class="is-on"' if r == rel else '', e(t))
                   for r, t in out)


def header(lang, city, rel, current, other_rel=None, langs=None):
    st = studios[city]
    other = 'valencia' if city == 'prague' else 'prague'
    cityname = st['city'].get(lang, st['city']['en'])
    othername = studios[other]['city'].get(lang, studios[other]['city']['en'])
    orel = rel if other_rel is None else other_rel
    ls_ = langs or LANGS
    # страница есть не на всех языках: с недостающего ведём на список услуг
    langs = ''.join('<a href="/%s/%s/%s" lang="%s" title="%s"%s>%s</a>'
                    % (l, city, rel if l in ls_ else REL['services'], l, e(LANGFULL[l]),
                       ' aria-current="true"' if l == lang else '', LANGNAME[l])
                    for l in LANGS)
    sub = nav_submenu(lang, city, rel)
    items = ''
    for k in nav_order(city):
        a = ('<a class="nav-a" href="/%s/%s/%s"%s>%s</a>'
             % (lang, city, REL[k], ' aria-current="page"' if k == current else '',
                e(nav_label(k, lang))))
        if k == 'services' and sub:
            items += ('<span class="nav-i has-sub">' + a +
                      '<button class="nav-x" type="button" aria-expanded="false" '
                      'aria-label="' + e(nav_label(k, lang)) + '"></button>'
                      '<span class="nav-sub">' + sub + '</span></span>')
        else:
            items += '<span class="nav-i">' + a + '</span>' 
    return f"""
<header class="top">
  <div class="wrap top-in">
    <a class="brand" href="/{lang}/{city}/" aria-label="Hi Sisters Clinic"><span class="brand-top"></span><span class="brand-sub"></span></a>
    <a class="city-sw" href="/{lang}/{other}/{orel}" title="{e(OTHER_CITY[other][lang])}">{e(cityname)} <span>· {e(othername)}</span></a>
    <span class="top-sp"></span>
    <nav class="langs" aria-label="Language">{langs}</nav>
    <div class="socs">{social_links(city, lang)}</div>
    <a class="top-tel" href="tel:{ st['phone'].replace(' ','')}">{e(st['phone'])}</a>
    <a class="btn btn-sm" href="{book_href(lang, city)}" data-book>{e(HERO[lang]['cta'])}</a>
  </div>
  <div class="nav-row"><div class="wrap"><nav class="mainnav" aria-label="{e(NAV_LBL[lang])}">{items}</nav></div></div>
</header>"""


# Блок на странице косметики вместо общего «первая консультация бесплатно»:
# подарок на первый визит действует на процедуры, а не на средства. Здесь
# другое предложение — платный онлайн-подбор ухода, бесплатный при заказе
# от 5000 Kč. Цифры названы Анной 26.12.2026, выдумывать их нельзя.
SHOP_CONSULT = {
 'ru': {'h':'Подбор ухода — онлайн',
        'p':'Онлайн-консультация с врачом-косметологом и трихологом — 500 Kč. '
            'При покупке косметики от 5000 Kč консультация бесплатная.',
        'p2':'Разбираем, что происходит с кожей и волосами и чем вы уже пользуетесь, '
             'и собираем уход из каталога под вашу задачу. Время согласуем в WhatsApp.',
        'cta':'Записаться на онлайн-консультацию',
        'what':'Онлайн-консультация по уходу'},
 'uk': {'h':'Підбір догляду — онлайн',
        'p':'Онлайн-консультація з лікарем-косметологом і трихологом — 500 Kč. '
            'При купівлі косметики від 5000 Kč консультація безкоштовна.',
        'p2':'Розбираємо, що відбувається зі шкірою та волоссям і чим ви вже користуєтеся, '
             'і збираємо догляд із каталогу під вашу задачу. Час узгоджуємо у WhatsApp.',
        'cta':'Записатися на онлайн-консультацію',
        'what':'Онлайн-консультація щодо догляду'},
 'cs': {'h':'Výběr péče online',
        'p':'Online konzultace s lékařkou kosmetoložkou a tricholožkou — 500 Kč. '
            'Při nákupu kosmetiky od 5000 Kč je konzultace zdarma.',
        'p2':'Probereme, co se děje s pletí a vlasy a co už používáte, a poskládáme péči '
             'z katalogu podle vašeho cíle. Termín domluvíme na WhatsAppu.',
        'cta':'Objednat online konzultaci',
        'what':'Online konzultace k péči'},
 'en': {'h':'Choosing your care online',
        'p':'An online consultation with our doctor cosmetologist and trichologist is 500 Kč. '
            'With a cosmetics order from 5000 Kč the consultation is free.',
        'p2':'We go through what is happening with your skin and hair and what you already '
             'use, and put the routine together from the catalogue. We agree the time on WhatsApp.',
        'cta':'Book an online consultation',
        'what':'Online consultation about skincare'},
 'es': {'h':'Elegir el cuidado online',
        'p':'La consulta online con nuestra médica cosmetóloga y tricóloga cuesta 500 Kč. '
            'Con una compra de cosmética desde 5000 Kč la consulta es gratuita.',
        'p2':'Repasamos qué pasa con tu piel y tu cabello y qué usas ya, y armamos el '
             'cuidado del catálogo según tu objetivo. La hora la acordamos por WhatsApp.',
        'cta':'Reservar consulta online',
        'what':'Consulta online sobre el cuidado'},
}


def shop_consult_band(lang, city):
    """Нижний блок страницы косметики: платная онлайн-консультация."""
    st = studios[city]
    c = SHOP_CONSULT[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    hours = (st.get('hours') or {}).get(lang, '')
    return f"""
<section class="band"><div class="wrap">
  <h2>{e(c['h'])}</h2>
  <p>{nbsp_num(e(c['p']))}</p>
  <p class="band-p2">{nbsp_num(e(c['p2']))}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{wa_book(lang, city, c['what'])}" target="_blank"
       rel="noopener" data-wa>{e(c['cta'])}</a>
    <a class="btn btn-ghost" href="tel:{ st['phone'].replace(' ','')}">{e(st['phone'])}</a>
  </div>
  <div class="b-meta">
    {e(cityname)} · <a href="{st.get('maps','#')}" target="_blank" rel="noopener">{nbsp_num(e(st['address']))}</a><br>
    {e(hours)}
  </div>
</div></section>"""


def band(lang, city):
    """Блок записи: один и тот же призыв в конце каждой страницы."""
    st = studios[city]
    b = CTABAND[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    hours = (st.get('hours') or {}).get(lang, '')
    return f"""
<section class="band"><div class="wrap">
  <h2>{e(b['h'])}</h2>
  <p>{e(b['p'])}</p>
  <p class="band-p2">{e(b['p2'])}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(b['cta'])}</a>
    {wa_btn(lang, city)}
    <a class="btn btn-ghost" href="tel:{ st['phone'].replace(' ','')}">{e(st['phone'])}</a>
  </div>
  <div class="b-meta">
    {e(cityname)} · <a href="{st.get('maps','#')}" target="_blank" rel="noopener">{nbsp_num(e(st['address']))}</a><br>
    {e(hours)}
  </div>
</div></section>"""


UPDATED = {'ru': 'Обновлено', 'uk': 'Оновлено', 'cs': 'Aktualizováno',
           'en': 'Updated', 'es': 'Actualizado'}
# дату подставляем после сборки: в самой странице стоит метка, иначе она
# меняла бы хеш страницы и дата обновлялась бы при каждой сборке
UPD_MARK = '@@UPD@@'
UPD_ISO = '@@UPDISO@@'


def fmt_date(iso, lang):
    """2026-11-25 → 25.11.2026 / 25 Nov 2026 / 25/11/2026."""
    y, m, d = iso.split('-')
    if lang == 'en':
        mon = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][int(m)-1]
        return '%d %s %s' % (int(d), mon, y)
    if lang == 'es':
        return '%s/%s/%s' % (d, m, y)
    return '%s.%s.%s' % (d, m, y)


def footer(lang, city):
    st = studios[city]
    other = 'valencia' if city == 'prague' else 'prague'
    cityname = st['city'].get(lang, st['city']['en'])
    othername = studios[other]['city'].get(lang, studios[other]['city']['en'])
    ot = studios[other]
    tl = ('<a href="/%s/%s/%s">%s</a>' % (lang, city, REL['terms'], e(terms[lang]['nav']))
          ) if cart_on(city) else ''
    tl += ('<a href="/%s/%s/%s">%s</a>' % (lang, city, REL['privacy'], e(privacy[lang]['nav']))
           + '<a href="#" data-cc-open>%s</a>' % e(privacy[lang]['cookieNav']))
    nav = ''.join('<a href="/%s/%s/%s">%s</a>' % (lang, city, REL[k], e(nav_label(k, lang)))
                  for k in nav_order(city) + ['prices', 'faq', 'journal']) + tl
    lg = LEGAL.get(city)
    legal = ('<p class="foot-legal">%s, IČO %s · %s</p>'
             % (e(lg['name']), e(lg['ico']), e(st['address']))) if lg else ''
    return f"""
<footer><div class="wrap">
  <div class="foot-title">{e(FOOT[lang])}</div>
  <div class="foot-in">
    <div class="foot-studio">
      <b>{e(cityname)}</b><br>
      <a href="{st.get('maps','#')}" target="_blank" rel="noopener">{e(st['address'])}</a><br>
      <a href="tel:{ st['phone'].replace(' ','')}">{e(st['phone'])}</a><br>
      <a href="mailto:{st.get('email','')}">{e(st.get('email',''))}</a><br>
      {e((st.get('hours') or {}).get(lang,''))}
    </div>
    <div class="foot-studio">
      <b><a href="/{lang}/{other}/">{e(othername)}</a></b><br>
      {e(ot['address'])}<br>
      <a href="tel:{ ot['phone'].replace(' ','')}">{e(ot['phone'])}</a><br>
      {e((ot.get('hours') or {}).get(lang,''))}
    </div>
  </div>
  <nav class="foot-nav" aria-label="{e(FOOT_LBL[lang])}">{nav}</nav>
  {legal}
  <p class="foot-upd">{e(UPDATED[lang])} <time datetime="{UPD_ISO}">{UPD_MARK}</time></p>
</div></footer>"""


def clip_desc(text, limit=148):
    """Описание для выдачи: режем по концу предложения, а не посреди слова.

    Раньше здесь стояло просто text[:160] — и в выдаче висело «…что вы услышите
    на консу.» Обрывок слова в сниппете выглядит как сломанная страница.
    """
    t = ' '.join(text.split())
    if len(t) <= limit:
        return t
    cut = t[:limit]
    end = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
    if end > limit // 3:
        return cut[:end + 1]
    sp = cut.rfind(' ')
    return (cut[:sp].rstrip(' ,;:—-') + '…') if sp > 0 else cut


def with_city(title, desc, lang, city):
    """У Праги и Валенсии разные страницы — заголовок и описание не должны совпадать."""
    nm = studios[city]['city'].get(lang, studios[city]['city']['en'])
    low = nm.lower()
    # «в Праге» — тоже упоминание города, второй раз дописывать не нужно
    forms = [low, IN_CITY[city][lang].lower()]
    if not any(f in title.lower() for f in forms):
        if ' — Hi Sisters' in title:
            cand = title.replace(' — Hi Sisters', ', %s — Hi Sisters' % nm, 1)
        else:
            cand = '%s, %s' % (title, nm)
        # Google обрезает заголовок примерно на 65 знаках, и первым отваливается
        # как раз город. Если не влезает — укорачиваем сам заголовок по запятой,
        # а не теряем город: «кому подходит» в выдаче полезно меньше, чем «Прага».
        if len(cand) > 65 and ' — Hi Sisters' not in title:
            room = 65 - len(nm) - 2
            base = title
            while len(base) > room:
                cut = max(base.rfind(', '), base.rfind(': '), base.rfind(' — '))
                if cut <= room // 2:
                    base = None
                    break
                base = base[:cut]
            cand = '%s, %s' % (base, nm) if base else title
        title = cand
    tail = desc.rstrip().rstrip('.').lower()
    if not any(f in tail for f in forms):
        # город дописываем отдельной фразой: раньше он прилипал к последнему слову
        # («…тепловой энергией Валенсия.») и так же выглядел в выдаче Google
        # Город дописываем так, чтобы уложиться в 160 знаков — после них Google
        # режет описание. Сначала пробуем полную фразу («Клиника в Праге»),
        # потом короткую («Прага»), и только если не влезло даже это — режем текст.
        # Раньше здесь стоял лимит 168: город обрезался в выдаче у трети страниц.
        base = desc.rstrip()
        if not base.endswith(('.', '!', '?')):
            base += '.'
        full = '%s %s.' % (VENUE_WORD[city][lang], IN_CITY[city][lang])
        short = '%s.' % nm
        add = full if len(base) + 1 + len(full) <= 160 else short
        if len(base) + 1 + len(add) > 160:
            # не влезает даже короткий город — оставляем текст целиком.
            # Потерять «Прага.» в хвосте дешевле, чем потерять целое предложение:
            # Google всё равно обрежет конец, а смысл описания должен уцелеть.
            add = ''
        room = 160 - len(add) - 1 if add else len(base)
        if len(base) > room:
            # обрезаем только по концу предложения: обрывок вроде
            # «разрушает фолликул тепловой.» в выдаче хуже, чем текст без города
            cut = base[:room]
            end = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
            if end <= room // 2:         # целого предложения нет — режем по запятой
                end = max(cut.rfind(', '), cut.rfind('; '), cut.rfind(' — '), cut.rfind(': '))
                end = end - 1 if end > room // 2 else -1
                cut = cut[:end + 1].rstrip(' ,;:—-') + '.' if end > 0 else ''
                base = cut or None
            else:
                base = cut[:end + 1]
        if base:
            desc = ('%s %s' % (base, add)) if add else base
    return title, desc


# Всплывающее окошко «нужна помощь»: не бот с ответами, а короткий выбор,
# который уводит к живому человеку. Сайт статический, отвечать в чате некому,
# а обещать ответ робота там, где спрашивают про процедуры и цены, нельзя.
HELPER = {
 'ru': {'open':'Чем помочь?', 'h':'Чем помочь?',
        'p':'Подскажем, какой метод подойдёт и сколько будет стоить курс. Отвечаем в рабочие часы: %s.',
        'book':'Записаться на бесплатную консультацию', 'wa':'Спросить в WhatsApp',
        'shopBook':'Онлайн-консультация — 500 Kč',
        'price':'Посмотреть цены', 'close':'Закрыть',
        'msg':'Здравствуйте! У меня вопрос по процедурам.'},
 'uk': {'open':'Чим допомогти?', 'h':'Чим допомогти?',
        'p':'Підкажемо, який метод підійде і скільки коштуватиме курс. Відповідаємо в робочі години: %s.',
        'book':'Записатися на безкоштовну консультацію', 'wa':'Запитати у WhatsApp',
        'shopBook':'Онлайн-консультація — 500 Kč',
        'price':'Переглянути ціни', 'close':'Закрити',
        'msg':'Добрий день! У мене питання щодо процедур.'},
 'cs': {'open':'S čím poradíme?', 'h':'S čím poradíme?',
        'p':'Poradíme, která metoda se hodí a kolik bude kúra stát. Odpovídáme v otevírací době: %s.',
        'book':'Objednat se na konzultaci zdarma', 'wa':'Zeptat se na WhatsAppu',
        'shopBook':'Online konzultace — 500 Kč',
        'price':'Zobrazit ceník', 'close':'Zavřít',
        'msg':'Dobrý den! Mám dotaz k ošetření.'},
 'en': {'open':'How can we help?', 'h':'How can we help?',
        'p':'We will tell you which method suits you and what the course will cost. We reply during opening hours: %s.',
        'book':'Book a free consultation', 'wa':'Ask on WhatsApp',
        'shopBook':'Online consultation — 500 Kč',
        'price':'See prices', 'close':'Close',
        'msg':'Hello! I have a question about your treatments.'},
 'es': {'open':'¿En qué te ayudamos?', 'h':'¿En qué te ayudamos?',
        'p':'Te decimos qué método te conviene y cuánto costará el tratamiento. Respondemos en horario de apertura: %s.',
        'book':'Reservar consulta gratuita', 'wa':'Preguntar por WhatsApp',
        'shopBook':'Consulta online — 500 Kč',
        'price':'Ver precios', 'close':'Cerrar',
        'msg':'¡Hola! Tengo una pregunta sobre los tratamientos.'},
}


def helper_widget(lang, city, current=''):
    """Помощник: отвечает карточками из нашей же базы, непонятное — человеку.
    В разделе косметики подставляем вопросы магазина: туда приходят за
    средством, и «больно ли это» там ни при чём."""
    h = HELPER[lang]; b = BOT_UI[lang]
    shop = (current == 'cosmetics' and cart_on(city))
    st = studios[city]
    hours = (st.get('hours') or {}).get(lang, '')
    digits = re.sub(r'[^0-9]', '', st['phone'])
    def _chips(key):
        return ''.join('<button type="button" class="hlp-chip" data-hlp-chip'
                       ' data-q="%s">%s</button>' % (e(q), e(lab))
                       for lab, q in b.get(key, []))
    chips = _chips('shopChips' if shop else 'chips')
    more = _chips('shopChips2' if shop else 'chips2')
    ask = b.get('shopAsk', b['ask']) if shop else b['ask']
    # Запись — первой и самой заметной: окошко открывают 129 человек в неделю,
    # а спрашивают единицы, значит нажимать им проще, чем печатать.
    # В магазине бесплатной консультации нет: подарок на первый визит к средствам
    # не относится. Там платная онлайн-консультация, а договариваются о ней
    # в WhatsApp — в форме записи такой услуги нет.
    if shop:
        cta = ('<a class="hlp-cta" href="%s" target="_blank" rel="noopener"'
               ' data-hlp-act="consult">%s</a>'
               % (wa_book(lang, city, SHOP_CONSULT[lang]['what']), e(h['shopBook'])))
    else:
        cta = ('<a class="hlp-cta" href="%s" data-book data-hlp-act="book">%s</a>'
               % (book_href(lang, city), e(h['book'])))
    return ('\n<div class="hlp" data-hlp data-bot="/assets/bot/%s-%s.json">'
            '<button class="hlp-open" type="button" data-hlp-open aria-expanded="false"'
            ' aria-controls="hlp-box" aria-label="%s">'
            '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
            '<path fill="currentColor" d="M12 3C7 3 3 6.6 3 11c0 2.3 1.1 4.3 2.9 5.7L5 21l4.6-2.2'
            'c.8.2 1.6.3 2.4.3 5 0 9-3.6 9-8s-4-8-9-8z"/></svg></button>'
            '<div class="hlp-box" id="hlp-box" role="dialog" aria-label="%s" hidden>'
            '<button class="hlp-x" type="button" data-hlp-close aria-label="%s">&times;</button>'
            '<p class="hlp-h">%s</p>'
            '<div class="hlp-log" data-hlp-log aria-live="polite"></div>'
            '<div class="hlp-chips" data-hlp-chips>%s%s</div>'
            '<div class="hlp-chips hlp-more" data-hlp-more hidden>%s</div>'
            '<form class="hlp-form" data-hlp-form>'
            '<input type="text" data-hlp-input autocomplete="off" placeholder="%s" aria-label="%s">'
            '<button type="submit" aria-label="%s">&rarr;</button></form>'
            '<div class="hlp-ppl"><span>%s</span>'
            '<a href="https://wa.me/%s" target="_blank" rel="noopener" data-hlp-act="whatsapp">WhatsApp</a>'
            '<a href="viber://chat?number=%%2B%s" data-hlp-act="viber">Viber</a>'
            '<a href="https://t.me/+%s" target="_blank" rel="noopener" data-hlp-act="telegram">Telegram</a>'
            '<a href="tel:+%s" data-hlp-act="phone">%s</a></div>'
            '<p class="hlp-auto">%s%s</p>'
            '</div></div>'
            % (lang, city, e(h['open']), e(h['h']), e(h['close']), e(h['h']),
               cta, chips, more,
               e(ask), e(ask), e(b['send']),
               e(b['human']), digits, digits, digits, digits, e(st['phone']),
               e(b['auto']), (' · ' + e(hours)) if hours else ''))


def gotop_btn(lang):
    """Кнопка «наверх»: появляется, когда страница прокручена вниз."""
    return ('\n<button class="gotop" type="button" data-gotop aria-label="%s" title="%s">'
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            '<path d="M12 19V5M5 12l7-7 7 7"/></svg></button>'
            % (e(UP_LABEL[lang]), e(UP_LABEL[lang])))


def gift_popup(city, rel):
    """Праздничный попап: отдельная сборка в папке /gift/ в корне сайта.
    Ставим только в Праге — акция действует только там. На записи и в корзине
    не ставим: человек уже оформляет заказ, отвлекать его нельзя.
    data-live — попап виден всем. Анна включила его 25.12.2026, когда код
    стала выдавать клиника в своём WhatsApp: сайт номер не сохраняет и
    никуда не передаёт, поэтому ссылка на политику тут и не нужна.
    Выключить — убрать data-live; тогда попап останется виден только
    по ?gift=test в адресе."""
    if city != 'prague':
        return ''
    r = rel or ''
    # Косметику исключаем целиком: подарок действует на первый визит в клинику,
    # к средствам он отношения не имеет, а шар закрывал карточки и корзину.
    if 'booking' in r or 'cart' in r or 'cosmetics' in r:
        return ''
    return '\n<script src="/gift/embed.js" data-path="/prague/" data-live defer></script>'


def cart_part(lang, city, current, extra_js=''):
    """Корзина живёт только в разделе косметики: на страницах процедур она
    не нужна и только мешала бы кнопкой внизу экрана."""
    if current != 'cosmetics' or not cart_on(city):
        return ''
    return (cart_fab(lang, city) + '<script>' + cart_cfg(lang, city)
            + CART_JS + VOL_JS + extra_js + '</script>')


def doc(lang, city, rel, current, title, desc, main, cta=None, other_rel=None,
        with_band=True, band_html='', schema='', langs=None, add_city=True, noindex=False,
        og_image=None, crumb=None, reviewed=False, extra_js=''):
    if add_city:
        title, desc = with_city(title, desc, lang, city)
    label = cta or HERO[lang]['cta']
    # В магазине внизу экрана должна быть не запись на процедуру, а заказ:
    # человек пришёл за средством. На самой странице корзины полосы нет —
    # там кнопка отправки стоит в самой форме.
    shop_bar = (current == 'cosmetics' and cart_on(city) and rel != REL['cart'])
    if not with_band:
        sticky = ''
    elif shop_bar:
        sticky = ('<div class="sticky sticky-cart"><a class="btn btn-gold" href="/%s/%s/%s">'
                  '<span data-cart-bar>%s</span></a></div>'
                  % (lang, city, REL['cart'], e(CART_UI[lang]['order'])))
    else:
        sticky = ('<div class="sticky"><a class="btn btn-gold" href="%s" data-book>%s</a></div>'
                  % (book_href(lang, city), e(label)))
    # На телефоне запись и так висит полосой внизу, на компьютере её не было —
    # показываем компактную кнопку рядом со стрелкой «наверх», после прокрутки.
    if with_band:
        if not shop_bar:
            sticky += ('<a class="btn btn-gold flybook" href="%s" data-book data-flycta>%s</a>'
                       % (book_href(lang, city), e(CONSULT[lang]['fly'])))
        sticky += helper_widget(lang, city, current)
    # Google показывает около 60 знаков: длинный хвост с названием клиники только мешает
    if len(title) > 65 and ', Hi Sisters Clinic' in title:
        title = title.replace(', Hi Sisters Clinic', '')
    url_ = '%s/%s/%s/%s' % (BASE, lang, city, rel)
    page_fields = {'@context': 'https://schema.org', '@type': 'WebPage',
                     '@id': url_ + '#page', 'url': url_, 'name': title,
                     'description': desc, 'inLanguage': lang,
                     'dateModified': UPD_ISO,
                     'isPartOf': {'@type': 'WebSite', '@id': BASE + '/#website', 'url': BASE + '/',
                                   'name': 'Hi Sisters Clinic'},
                     'about': {'@id': '%s/%s/%s/#business' % (BASE, lang, city)}}
    note = ''
    if reviewed:
        rv = reviewed_by(lang, city)
        if rv:
            page_fields['reviewedBy'] = rv
            note = reviewed_note(lang, city)
    page_node = jld(page_fields)
    schema = schema + page_node
    bar = ''
    if crumb:
        schema = crumbs(lang, city, crumb) + schema
        # на страницах первого уровня цепочка дублирует верхнее меню — показываем глубже
        if len(crumb) > 1:
            bar = crumb_bar(lang, city, crumb)
    return (head(lang, city, title, desc, rel, langs=langs, section=current,
                 noindex=noindex, og_image=og_image)
            + header(lang, city, rel, current, other_rel, langs=langs)
            + bar + '\n<main id="main">' + main + note + ((band_html or band(lang, city)) if with_band else '') + '</main>'
            + footer(lang, city)
            + sticky + gotop_btn(lang) + schema + '<script>' + NAV_JS + '</script>'
            + cart_part(lang, city, current, extra_js)
            + gift_popup(city, rel)
            + cookie_bar(lang, city)
            + '\n</body></html>')



# ───────────────────── топ-предложения на главной ─────────────────────
OFFER_GROUP = {'prague': 'complexes', 'valencia': 'laserPackagesEs'}
OFFERS = {
 'ru': {'h': 'Выгодные предложения', 'p': 'Комплексы зон стоят меньше, чем те же зоны по отдельности.',
        'trialT': 'Пробная электроэпиляция', 'all': 'Весь прайс',
        'trialD': '{n} минут на теле, чтобы попробовать метод. Одноразовые иглы — в стоимости.'},
 'uk': {'h': 'Вигідні пропозиції', 'p': 'Комплекси зон коштують менше, ніж ті самі зони окремо.',
        'trialT': 'Пробна електроепіляція', 'all': 'Весь прайс',
        'trialD': '{n} хвилин на тілі, щоб спробувати метод. Одноразові голки — у вартості.'},
 'cs': {'h': 'Výhodné nabídky', 'p': 'Balíčky zón vyjdou levněji než stejné zóny zvlášť.',
        'trialT': 'Zkušební elektroepilace', 'all': 'Celý ceník',
        'trialD': '{n} minut na těle, abyste metodu vyzkoušeli. Jednorázové jehly jsou v ceně.'},
 'en': {'h': 'Best offers', 'p': 'Area packages cost less than the same areas booked separately.',
        'trialT': 'Try electrolysis', 'all': 'Full price list',
        'trialD': '{n} minutes on the body to test the method. Single-use needles included.'},
 'es': {'h': 'Mejores ofertas', 'p': 'Los combos de zonas salen más baratos que esas mismas zonas por separado.',
        'trialT': 'Electrólisis de prueba', 'all': 'Precio completo',
        'trialD': '{n} minutos en el cuerpo para probar el método. Agujas desechables incluidas.'},
}


def offers_block(city, lang):
    """Пакеты зон со старой ценой и пробная электроэпиляция — всё из данных."""
    st = studios[city]; o = OFFERS[lang]; cur = st['currency']
    g = prices['groups'].get(OFFER_GROUP.get(city)) or {}
    cards = ''
    for r in (g.get(lang) or g.get('ru') or []):
        now, was = r.get('now') or r.get('price'), r.get('was')
        if now is None:
            continue
        off = ''
        if isinstance(was, (int, float)) and isinstance(now, (int, float)) and was > now:
            off = '<span class="off">−%d%%</span>' % round((was - now) * 100.0 / was)
            old = '<s>%s %s</s>' % (was, cur)
        else:
            old = ''
        cards += ('<article class="offer"><h3>%s</h3>'
                  '<div class="o-price"><b>%s %s</b>%s%s</div>'
                  '<a class="btn btn-sm btn-gold" href="%s" data-book>%s</a>'
                  '</article>'
                  % (e(r['label']), e(now), e(cur), old, off, book_href(lang, city), e(HERO[lang]['cta'])))

    tr = st.get('trial')
    if tr:
        cards += ('<article class="offer offer-trial"><h3>%s</h3>'
                  '<p>%s</p><div class="o-price"><b>%s %s</b></div>'
                  '<a class="btn btn-sm btn-gold" href="%s" data-book>%s</a>'
                  '</article>'
                  % (e(o['trialT']), e(o['trialD'].format(n=tr['minutes'])),
                     e(tr['price']), e(cur), book_href(lang, city), e(HERO[lang]['cta'])))
    if not cards:
        return ''
    return ('<section class="rose"><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2><p>%s</p></div>'
            '<div class="offers">%s</div>'
            '<div class="more-list"><a href="/%s/%s/services/#prices">%s</a></div>'
            '</div></section>' % (e(o['h']), e(o['p']), cards, lang, city, e(o['all'])))



# ─────────────── специалисты и аппараты: короткие блоки на главной ───────────────
TEAM_MINI = {
 'ru': {'h': 'Наши специалисты', 'p': 'Семь специалистов: эпиляция, косметология, трихология и врач-дерматолог.',
        'p1': 'В студии в Валенсии приём ведёт основательница Hi Sisters.', 'more': 'Подробнее о команде'},
 'uk': {'h': 'Наші спеціалістки', 'p': 'Сім спеціалісток: епіляція, косметологія, трихологія та лікарка-дерматологиня.',
        'p1': 'У студії у Валенсії приймає засновниця Hi Sisters.', 'more': 'Детальніше про команду'},
 'cs': {'h': 'Naše specialistky', 'p': 'Sedm specialistek: epilace, kosmetologie, trichologie a lékařka dermatoložka.',
        'p1': 'Ve studiu ve Valencii ošetřuje zakladatelka Hi Sisters.', 'more': 'Více o týmu'},
 'en': {'h': 'Our specialists', 'p': 'Seven specialists: hair removal, skincare, trichology and a dermatologist.',
        'p1': 'At the Valencia studio you are seen by the founder of Hi Sisters.', 'more': 'More about the team'},
 'es': {'h': 'Nuestras especialistas', 'p': 'Siete especialistas: depilación, cosmetología, tricología y una médica dermatóloga.',
        'p1': 'En el estudio de Valencia te atiende la fundadora de Hi Sisters.', 'more': 'Más sobre el equipo'},
}


def city_team(city):
    """Специалисты именно этого города: в Валенсии принимает только Анна."""
    return [m for m in team if city in (m.get('cities') or ['prague'])]


def team_mini(lang, city):
    """Лица и специализации — коротко, подробности на странице «О нас»."""
    t = TEAM_MINI[lang]
    mates_ = city_team(city)
    sub = t['p'] if len(mates_) > 1 else t['p1']
    cards = ''
    for m in mates_:
        nm = m['name'].get(lang) or m['name']['ru']
        img = m.get('img')
        ava = ('<img class="ava" src="/assets/team/%s" alt="%s" loading="lazy" width="200" height="200">'
               % (e(img), e(nm))) if img else \
              ('<div class="ava ava-let" aria-hidden="true">%s</div>' % e(nm.strip()[:1]))
        d_ = (m.get('desc') or {}).get(lang) or (m.get('desc') or {}).get('ru', '')
        cards += ('<article class="mini">%s<div class="mini-body">'
                  '<h3>%s</h3><div class="role">%s</div>%s</div></article>'
                  % (ava, e(nm), e(m['role'].get(lang) or m['role']['ru']),
                     ('<p>%s</p>' % e(d_)) if d_ else ''))
    return ('<section class="dark"><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2><p>%s</p></div>'
            '<div class="team-mini">%s</div>'
            '<div class="more-list"><a href="/%s/%s/about/">%s</a></div>'
            '</div></section>' % (e(t['h']), e(sub), cards, lang, city, e(t['more'])))



def advantages_block(lang, city):
    """Интервалы, гарантия и подбор параметров — настоящие отличия студии.
    Про аппараты тут намеренно нет: клиенту они ни о чём не говорят."""
    cards = icon_cards([(i['title'][lang], i['desc'][lang]) for i in advant['items']], ICO_ADVANT)
    return ('<section class="rose"><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2></div><div class="cards">%s</div>'
            '</div></section>' % (e(advant['title'][lang]), cards))


def equip_block(lang, city):
    """Аппараты, на которых работаем. Показываем только то, что есть в городе."""
    items = [i for i in equip['items'] if city in i['cities']]
    if not items:
        return ''
    cards = ''
    for i in items:
        key = i.get('service')
        link = ''
        if key and key in services and city in services[key]['cities'] and services[key]['page'].get(lang):
            link = '<a class="eq-link" href="/%s/%s/%s/">%s</a>' % (lang, city, key, e(MORE_LABEL[lang]))
        cards += ('<article class="card eq"><div class="eq-tag">%s</div><h3>%s</h3><p>%s</p>%s</article>'
                  % (e(i['tag'][lang]), e(i['title'][lang]), e(i['desc'][lang]), link))
    return ('<section class="alt"><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2></div>'
            '<div class="cards">%s</div>'
            '</div></section>' % (e(equip['sectionTitle'][lang]), cards))



SVC_LIST = {
 'ru': {'h': 'Что мы делаем', 'all': 'Все услуги и цены'},
 'uk': {'h': 'Що ми робимо', 'all': 'Усі послуги та ціни'},
 'cs': {'h': 'Co děláme', 'all': 'Všechny služby a ceník'},
 'en': {'h': 'What we do', 'all': 'All services and prices'},
 'es': {'h': 'Qué hacemos', 'all': 'Todos los servicios y precios'},
}


def services_list(lang, city):
    """Полные названия всех услуг города — по ним нас ищут в поиске."""
    t = SVC_LIST[lang]
    rows = ''
    for k, v in services.items():
        if city not in v['cities']:
            continue
        c = v['card'].get(lang)
        if not c:
            continue
        name, desc = c.get('title', ''), (c.get('desc') or '')
        if len(desc) > 90:
            desc = desc[:88].rsplit(' ', 1)[0] + '…'
        inner = '<b>%s</b><span>%s</span>' % (e(name), e(desc))
        rows += ('<a href="/%s/%s/%s/">%s</a>' % (lang, city, k, inner)
                 if v['page'].get(lang) else '<div>%s</div>' % inner)
    if not rows:
        return ''
    return ('<section class="dark dark-photo"><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2></div>'
            '<div class="svc-list">%s</div>'
            '<div class="more-list"><a href="/%s/%s/services/">%s</a></div>'
            '</div></section>' % (e(t['h']), rows, lang, city, e(t['all'])))




# ─────────────────────── база знаний помощника ───────────────────────
# Помощник отвечает ТОЛЬКО кусками нашего же контента: цены из прайса,
# описания из procedures.json, ответы из FAQ. Ничего не сочиняет — если
# совпадения нет, отправляет к живому человеку.

BOT_UI = {
 'ru': {'ask':'Спросите о процедуре, цене или подготовке',
        'send':'Спросить', 'more':'Подробнее',
        'hi':'Выберите вопрос — отвечу сразу. Или напишите свой.',
        'none':'Такого в моей справке нет. Напишите нам — ответим в рабочие часы:',
        'human':'Нужен живой человек:', 'auto':'Автоответ по материалам сайта',
        'chips':[('Сколько стоит','Сколько стоит лазерная эпиляция'),
                 ('Где вы находитесь','Где вы находитесь')],
        'chips2':[('Больно ли это','Больно ли это'),
                  ('Сколько нужно сеансов','Сколько процедур нужно')],
        'shopAsk':'Спросите о средстве, доставке или оплате',
        'shopChips':[('Как оформить заказ','Как оформить заказ'),
                     ('Сколько стоит доставка','Сколько стоит доставка')],
        'shopChips2':[('Как оплатить','Как оплатить заказ'),
                      ('Что значит «под заказ»','Что значит под заказ'),
                      ('Сколько стоит консультация','Сколько стоит консультация')]},
 'uk': {'ask':'Запитайте про процедуру, ціну або підготовку',
        'send':'Запитати', 'more':'Докладніше',
        'hi':'Оберіть питання — відповім одразу. Або напишіть своє.',
        'none':'Такого в моїй довідці немає. Напишіть нам — відповімо в робочі години:',
        'human':'Потрібна жива людина:', 'auto':'Автовідповідь за матеріалами сайту',
        'chips':[('Скільки коштує','Скільки коштує лазерна епіляція'),
                 ('Де ви розташовані','Де ви розташовані')],
        'chips2':[('Чи боляче це','Чи боляче це'),
                  ('Скільки потрібно сеансів','Скільки процедур потрібно')],
        'shopAsk':'Запитайте про засіб, доставку або оплату',
        'shopChips':[('Як оформити замовлення','Як оформити замовлення'),
                     ('Скільки коштує доставка','Скільки коштує доставка')],
        'shopChips2':[('Як оплатити','Як оплатити замовлення'),
                      ('Що означає «під замовлення»','Що означає під замовлення'),
                      ('Скільки коштує консультація','Скільки коштує консультація')]},
 'cs': {'ask':'Zeptejte se na ošetření, cenu nebo přípravu',
        'send':'Zeptat se', 'more':'Více',
        'hi':'Vyberte otázku — odpovím hned. Nebo napište vlastní.',
        'none':'To v mé příručce nemám. Napište nám — odpovíme v otevírací době:',
        'human':'Potřebujete živého člověka:', 'auto':'Automatická odpověď z obsahu webu',
        'chips':[('Kolik to stojí','Kolik stojí laserová epilace'),
                 ('Kde vás najdu','Kde vás najdu')],
        'chips2':[('Bolí to','Bolí to'),
                  ('Kolik sezení je potřeba','Kolik procedur je potřeba')],
        'shopAsk':'Zeptejte se na přípravek, dopravu nebo platbu',
        'shopChips':[('Jak objednat','Jak objednat'),
                     ('Kolik stojí doprava','Kolik stojí doprava')],
        'shopChips2':[('Jak zaplatit','Jak zaplatit objednávku'),
                      ('Co znamená „na objednávku“','Co znamená na objednávku'),
                      ('Kolik stojí konzultace','Kolik stojí konzultace')]},
 'en': {'ask':'Ask about a treatment, a price or the preparation',
        'send':'Ask', 'more':'Read more',
        'hi':'Pick a question — I answer straight away. Or type your own.',
        'none':'That is not in my notes. Write to us — we reply during opening hours:',
        'human':'Talk to a human:', 'auto':'Automatic answer from the site content',
        'chips':[('How much is it','How much is laser hair removal'),
                 ('Where are you','Where are you')],
        'chips2':[('Does it hurt','Does it hurt'),
                  ('How many sessions','How many sessions')],
        'shopAsk':'Ask about a product, delivery or payment',
        'shopChips':[('How do I order','How do I place an order'),
                     ('How much is delivery','How much is delivery')],
        'shopChips2':[('How can I pay','How can I pay for an order'),
                      ('What does “to order” mean','What does to order mean'),
                      ('How much is a consultation','How much is a consultation')]},
 'es': {'ask':'Pregunta por un tratamiento, un precio o la preparación',
        'send':'Preguntar', 'more':'Más detalles',
        'hi':'Elige una pregunta: respondo al momento. O escribe la tuya.',
        'none':'Eso no lo tengo en mis notas. Escríbenos: respondemos en horario de apertura:',
        'human':'Hablar con una persona:', 'auto':'Respuesta automática según el contenido del sitio',
        'chips':[('Cuánto cuesta','Cuánto cuesta la depilación láser'),
                 ('Dónde estáis','dirección')],
        'chips2':[('Duele','Duele'),
                  ('Cuántas sesiones','Cuántas sesiones')],
        'shopAsk':'Pregunta por un producto, el envío o el pago',
        'shopChips':[('Cómo hago un pedido','Cómo hago un pedido'),
                     ('Cuánto cuesta el envío','Cuánto cuesta el envío')],
        'shopChips2':[('Cómo se paga','Cómo se paga un pedido'),
                      ('Qué significa «bajo pedido»','Qué significa bajo pedido'),
                      ('Cuánto cuesta la consulta','Cuánto cuesta la consulta')]},
}

# Слова, по которым человек ищет то же самое другими словами.
# Ключи одинаковые во всех языках — по ним цепляем группу к нужной карточке.
BOT_SYN = {
 'ru': {'price':'цена стоимость сколько стоит прайс дорого почём',
        'pain':'больно боль ощущения терпимо анестезия',
        'sessions':'сеанс сколько раз процедур курс',
        'address':'адрес где находитесь как доехать метро добраться',
        'hours':'часы работаете открыто закрыто график выходной расписание',
        'book':'запись записаться хочу забронировать прийти свободно место'},
 'uk': {'price':'ціна вартість скільки коштує прайс дорого',
        'pain':'боляче біль відчуття терпимо анестезія',
        'sessions':'сеанс скільки разів процедур курс',
        'address':'адреса де розташовані як дістатися метро',
        'hours':'години працюєте відчинено графік вихідний розклад',
        'book':'запис записатися хочу забронювати прийти вільно місце'},
 'cs': {'price':'cena kolik stojí ceník drahé',
        'pain':'bolí bolest bolestivá pocity anestezie',
        'sessions':'sezení kolikrát ošetření kúra',
        'address':'adresa kde jak se dostat metro najdu',
        'hours':'hodiny otevírací doba otevřeno zavírací rozvrh pracujete',
        'book':'objednat rezervace chci přijít termín volno místo'},
 'en': {'price':'price cost how much pricing expensive',
        'pain':'hurt pain painful anaesthetic feel',
        'sessions':'session sessions course treatments',
        'address':'address where located how to get metro find',
        'hours':'hours opening closed schedule',
        'book':'book booking want appointment come slot free'},
 'es': {'price':'precio coste cuánto cuesta tarifa caro',
        'pain':'duele dolor molesta anestesia',
        'sessions':'sesión sesiones tratamiento curso',
        'address':'dirección dónde cómo llegar metro encontrar',
        'hours':'horario abierto cerrado horarios abrís',
        'book':'reservar cita quiero venir hueco libre'},
}


# Служебные слова, которые ничего не значат для поиска
BOT_STOP = {
 "ru": "это как что такое такая такой такие для при мне нам вам вас они чем так вот или под над без уже еще ещё есть быть был вы ты мы мой моя моё ваш ваша наш наша тут там его её их же ну да нет",
 "uk": "це як що таке така такий такі для при мені нам вам вас вони чим так або під над без вже ще є бути був ви ти ми мій моя ваш ваша наш наша тут там його її їх же ну так ні",
 "cs": "takové jaké jaký jaká jste jsem jsou máte mám mít být jako jsme toto tato tento tyto pro při bez nebo také jen ale což aby jak ten ta to vám vás nám nás jsi bude budou",
 "en": "what such the and for you your are was with have has this that does did can from they there been will would should about them our ours any get got",
 "es": "qué cual tal que para con los las del una uno por como está estoy tengo tiene hay son mis sus este esta esto cual cuales han ser soy eres"
}

# Как люди называют то же самое в быту: «ботокс» вместо «ботулинотерапии».
BOT_GROUP_ALIAS = {
 'botox':          {'ru':'ботокс ботулотоксин морщины уколы красоты','uk':'ботокс ботулотоксин зморшки',
                    'cs':'botox botulotoxin vrásky','en':'botox botulinum wrinkles','es':'bótox botulínica arrugas'},
 'injections':     {'ru':'инъекции уколы филлеры губы биоревитализация мезотерапия',
                    'uk':'ін’єкції уколи філери губи біоревіталізація','cs':'',
                    'en':'injectables fillers lips biorevitalisation','es':'inyectables rellenos labios'},
 'cosmetologyItems':{'ru':'косметология лицо кожа уход чистка пилинг','uk':'косметологія обличчя шкіра догляд',
                    'cs':'kosmetologie pleť obličej péče','en':'cosmetology face skin care','es':'cosmetología cara piel'},
 'trichologyItems':{'ru':'трихология волосы выпадение кожа головы','uk':'трихологія волосся випадіння',
                    'cs':'trichologie vlasy vypadávání','en':'trichology hair loss scalp','es':'tricología cabello caída'},
 'electroSessions':{'ru':'электроэпиляция электро игла седой светлый волос',
                    'uk':'електроепіляція голка сиве світле волосся','cs':'elektroepilace jehla šedivé světlé chloupky',
                    'en':'electrolysis needle grey light hair','es':'electrólisis aguja vello canoso rubio'},
}

# Курсы ищут словом «обучение», а в названиях стоит «курс»
BOT_COURSE_WORDS = {'ru': 'обучение курс учёба научиться выучиться стажировка',
                    'uk': 'навчання курс навчитися стажування',
                    'cs': 'školení kurz výuka naučit se stáž',
                    'en': 'training course learn study internship',
                    'es': 'formación curso aprender prácticas'}

BOT_PRICE_KEY = 'price'

# «есть ли скидки», «ботокс акция» — слова, которыми спрашивают про акцию
BOT_PROMO_WORDS = {'ru':'акция акции скидка скидки предложение новогодние январские выгода дешевле',
                   'uk':'акція акції знижка знижки пропозиція новорічні січневі вигода',
                   'cs':'akce sleva slevy nabídka novoroční lednové výhodně',
                   'en':'offer discount deal sale january new year',
                   'es':'oferta descuento rebaja promoción enero año nuevo'}

# Слова, при которых помощник молчит и зовёт человека: это медицинские вопросы,
# отвечать на них справкой с сайта нельзя.
BOT_RED = {
 "ru": "беременн кормл грудн онколог рак родинк меланом диабет эпилеп лекарств антибиотик герпес псориаз экзем аллерг тату гормон щитовид давлен кардиостимул варикоз тромб операц шрам келоид изотретиноин роаккутан",
 "uk": "вагітн годув онколог рак родимк меланом діабет епілеп ліки антибіотик герпес псоріаз екзем алерг тату гормон щитовид тиск варикоз тромб операц шрам келоїд",
 "cs": "těhot kojen onkolog rakovin znaménk melanom cukrovk diabet epilep lék antibiotik herpes psoriáz ekzém alerg tetov hormon štítn tlak kardiostimul varix trombóz operac jizv keloid isotretinoin",
 "en": "pregnan breastfeed nursing cancer oncolog mole melanoma diabet epilep medicat antibiotic herpes psorias eczema allerg tattoo hormon thyroid pacemaker varicos thrombos surgery scar keloid isotretinoin accutane",
 "es": "embaraz lactan cáncer oncolog lunar melanoma diabet epilep medicament antibiótic herpes psorias eccema alerg tatuaj hormon tiroid marcapasos varices trombos cirugía cicatri queloide isotretinoína"
}

# Слова, которые цепляем прямо к карточкам адреса, часов и записи. В BOT_SYN их
# не кладём: они слишком частые и тянули бы группу в чужие карточки.
GIFT_WORDS = {
 'ru': 'сертификат подарок подарить подарочный сертификаты ваучер',
 'uk': 'сертифікат подарунок подарувати подарунковий ваучер',
 'cs': 'poukaz dárek darovat dárkový voucher poukázka',
 'en': 'gift certificate voucher present give card',
 'es': 'regalo tarjeta regalar vale cheque bono',
}

BOT_INTENT_EXTRA = {
 'hours':   {'ru':'сколько время когда','uk':'скільки час коли','cs':'kolik kdy',
             'en':'what time when','es':'qué hora cuándo'},
 'address': {'ru':'куда ехать находитесь','uk':'куди їхати розташовані','cs':'kam jet najdu',
             'en':'where find located','es':'dónde encontrar'},
 'book':    {'ru':'запишите записать','uk':'запишіть записати','cs':'objednejte rezervovat',
             'en':'sign up reserve','es':'apuntarme reservar'},
}


def _alias(group, lang):
    return (BOT_GROUP_ALIAS.get(group) or {}).get(lang, '')


def _kb_expand(out, lang, cur):
    """Докидываем синонимы: если в карточке есть слово из группы — цепляем группу
    целиком. Так «bolí» находит «Je epilace bolestivá?», а «kolik stojí» — цену."""
    syn = BOT_SYN.get(lang) or {}
    for it in out:
        blob = (it['k'] + ' ' + it['a']).lower()
        add = []
        for k, words in syn.items():
            if any(w in blob for w in words.split()):
                add.append(words)
        if cur.lower() in blob:
            add.append(syn.get(BOT_PRICE_KEY, ''))
        it['k'] = ' '.join([it['k'], it['a'].lower()] + add)


def _kb_add(out, seen, title, text, url='', extra='', tag=''):
    """Одна карточка знаний. Дубли по заголовку отбрасываем."""
    key = (title or '').strip().lower()
    if not key or not (text or '').strip() or key in seen:
        return
    seen.add(key)
    card = {'t': title.strip(), 'a': text.strip(), 'u': url,
            'k': (' '.join([title, extra])).lower()}
    if tag:
        card['g'] = tag
    out.append(card)


# Частые вопросы магазина. Отвечаем только тем, что уже написано на сайте:
# срок поставки под заказ и срок возврата Анна не называла, поэтому их здесь
# нет и выдумывать их нельзя — вместо срока говорим «подтвердим в ответ».
BOT_SHOP_QA = {
 'ru': [('Как оформить заказ',
         'Добавьте средства в корзину, заполните имя, фамилию и телефон — заказ '
         'откроется в WhatsApp готовым сообщением. В ответ пришлём подтверждение '
         'и сумму к оплате.'),
        ('Сколько стоит доставка',
         'По Чехии: от 99 Kč в пункт выдачи Balíkovna, от 149 Kč курьером на адрес. '
         'Точную сумму подтвердим при заказе.'),
        ('Как оплатить заказ',
         'По QR-коду или банковским переводом. Карты мы не принимаем.'),
        ('Что значит «под заказ»',
         'Этого средства сейчас нет на полке — привозим его от поставщика. '
         'Срок подтвердим в ответ на заказ.'),
        ('Где посмотреть состав',
         'Состав указан в карточке средства, под описанием — кнопка «Состав». '
         'Если его там нет, значит мы ещё не получили его от производителя: '
         'выдумывать состав мы не станем.'),
        ('Как подобрать средство',
         'Назначение и состав написаны в карточке. Подбор под вашу кожу или волосы — '
         'это консультация: вслепую, по переписке, мы такого не делаем. '
         'Онлайн-консультация стоит 500 Kč, при покупке от 5000 Kč — бесплатная.'),
        ('Можно ли вернуть средство',
         'Да, в течение 14 дней с получения, без объяснения причин: напишите нам на почту '
         'или в WhatsApp. Косметику в запечатанной упаковке после вскрытия вернуть нельзя — '
         'так установил закон. Подробности — в условиях заказа.'),
        ('Сколько стоит консультация',
         'Онлайн-консультация с врачом-косметологом и трихологом — 500 Kč. '
         'При покупке косметики от 5000 Kč она бесплатная. Время согласуем в WhatsApp.')],
 'uk': [('Як оформити замовлення',
         'Додайте засоби в кошик, заповніть ім’я, прізвище та телефон — замовлення '
         'відкриється у WhatsApp готовим повідомленням. У відповідь надішлемо '
         'підтвердження та суму до сплати.'),
        ('Скільки коштує доставка',
         'Чехією: від 99 Kč у пункт видачі Balíkovna, від 149 Kč кур’єром на адресу. '
         'Точну суму підтвердимо при замовленні.'),
        ('Як оплатити замовлення',
         'За QR-кодом або банківським переказом. Картки ми не приймаємо.'),
        ('Що означає «під замовлення»',
         'Цього засобу зараз немає на полиці — привозимо його від постачальника. '
         'Термін підтвердимо у відповідь на замовлення.'),
        ('Де подивитися склад',
         'Склад указано в картці засобу, під описом — кнопка «Склад». Якщо його там '
         'немає, ми ще не отримали його від виробника: вигадувати склад ми не будемо.'),
        ('Як підібрати засіб',
         'Призначення і склад написані в картці. Підбір під вашу шкіру чи волосся — '
         'це консультація: наосліп, у листуванні, ми такого не робимо. '
         'Онлайн-консультація коштує 500 Kč, при купівлі від 5000 Kč — безкоштовна.'),
        ('Чи можна повернути засіб',
         'Так, протягом 14 днів з отримання, без пояснення причин: напишіть нам на пошту '
         'або у WhatsApp. Косметику в запечатаному упакуванні після розкриття повернути не '
         'можна — так установив закон. Подробиці — в умовах замовлення.'),
        ('Скільки коштує консультація',
         'Онлайн-консультація з лікарем-косметологом і трихологом — 500 Kč. '
         'При купівлі косметики від 5000 Kč вона безкоштовна. Час узгодимо у WhatsApp.')],
 'cs': [('Jak objednat',
         'Přidejte přípravky do košíku, vyplňte jméno, příjmení a telefon — objednávka '
         'se otevře ve WhatsAppu jako hotová zpráva. Odpovíme potvrzením a částkou '
         'k úhradě.'),
        ('Kolik stojí doprava',
         'Po Česku: od 99 Kč na výdejní místo Balíkovna, od 149 Kč kurýrem na adresu. '
         'Přesnou částku potvrdíme při objednávce.'),
        ('Jak zaplatit objednávku',
         'QR kódem nebo bankovním převodem. Karty nepřijímáme.'),
        ('Co znamená „na objednávku“',
         'Tento přípravek teď nemáme skladem — vozíme ho od dodavatele. Termín '
         'potvrdíme v odpovědi na objednávku.'),
        ('Kde najdu složení',
         'Složení je v kartě přípravku pod popisem — tlačítko „Složení“. Pokud tam '
         'není, zatím jsme ho od výrobce nedostali: vymýšlet ho nebudeme.'),
        ('Jak vybrat přípravek',
         'Určení a složení najdete v kartě. Výběr pro vaši pleť nebo vlasy je '
         'konzultace: naslepo po zprávách to neděláme. Online konzultace stojí '
         '500 Kč, při nákupu od 5000 Kč je zdarma.'),
        ('Lze přípravek vrátit',
         'Ano, do 14 dnů od převzetí a bez udání důvodu: napište nám e-mailem nebo na '
         'WhatsApp. Kosmetiku v uzavřeném obalu po otevření vrátit nelze — tak to stanoví '
         'zákon. Podrobnosti jsou v obchodních podmínkách.'),
        ('Kolik stojí konzultace',
         'Online konzultace s lékařkou kosmetoložkou a tricholožkou stojí 500 Kč. '
         'Při nákupu kosmetiky od 5000 Kč je zdarma. Termín domluvíme na WhatsAppu.')],
 'en': [('How do I place an order',
         'Add the products to your cart, fill in your name, surname and phone — the '
         'order opens in WhatsApp as a ready message. We reply with a confirmation '
         'and the amount to pay.'),
        ('How much is delivery',
         'Within Czechia: from 99 Kč to a Balíkovna pickup point, from 149 Kč by '
         'courier to your address. We confirm the exact amount with your order.'),
        ('How can I pay for an order',
         'By QR code or bank transfer. We do not accept cards.'),
        ('What does “to order” mean',
         'We do not have it on the shelf right now — we bring it in from the supplier. '
         'We confirm the timing when we answer your order.'),
        ('Where do I find the ingredients',
         'In the product card, under the description — the “Ingredients” button. If it '
         'is not there, we have not had it from the manufacturer yet, and we will not '
         'make it up.'),
        ('How do I choose a product',
         'What it is for and what is in it are on the card. Choosing for your own skin '
         'or hair is a consultation — we do not do that blind over messages. '
         'An online consultation is 500 Kč, and free with an order from 5000 Kč.'),
        ('Can I return a product',
         'Yes, within 14 days of receiving it and without giving a reason: write to us by '
         'e-mail or on WhatsApp. Cosmetics in sealed packaging cannot be returned once the '
         'seal is broken — that is what the law says. The details are in the order terms.'),
        ('How much is a consultation',
         'An online consultation with our doctor cosmetologist and trichologist is 500 Kč. '
         'With a cosmetics order from 5000 Kč it is free. We agree the time on WhatsApp.')],
 'es': [('Cómo hago un pedido',
         'Añade los productos al carrito, rellena nombre, apellido y teléfono: el '
         'pedido se abre en WhatsApp como un mensaje listo. Te respondemos con la '
         'confirmación y el importe a pagar.'),
        ('Cuánto cuesta el envío',
         'Dentro de Chequia: desde 99 Kč a un punto Balíkovna, desde 149 Kč por '
         'mensajero a tu dirección. El importe exacto lo confirmamos con el pedido.'),
        ('Cómo se paga un pedido',
         'Con código QR o transferencia bancaria. No aceptamos tarjetas.'),
        ('Qué significa «bajo pedido»',
         'Ahora no lo tenemos en la estantería: lo traemos del proveedor. El plazo lo '
         'confirmamos al responder a tu pedido.'),
        ('Dónde veo la composición',
         'En la ficha del producto, debajo de la descripción: el botón «Composición». '
         'Si no está, aún no la hemos recibido del fabricante y no la vamos a inventar.'),
        ('Cómo elijo un producto',
         'Para qué sirve y qué lleva está en la ficha. Elegir para tu piel o tu pelo es '
         'una consulta: a ciegas por mensajes no lo hacemos. La consulta online '
         'cuesta 500 Kč y es gratuita con un pedido desde 5000 Kč.'),
        ('Se puede devolver un producto',
         'Sí, en 14 días desde que lo recibes y sin explicar por qué: escríbenos por correo '
         'o por WhatsApp. La cosmética en envase precintado no se puede devolver una vez '
         'abierto el precinto: lo fija la ley. Los detalles, en las condiciones del pedido.'),
        ('Cuánto cuesta la consulta',
         'La consulta online con nuestra médica cosmetóloga y tricóloga cuesta 500 Kč. '
         'Con una compra de cosmética desde 5000 Kč es gratuita. La hora la acordamos '
         'por WhatsApp.')],
}


def bot_kb(lang, city):
    """Всё, что помощник умеет отвечать, одним списком."""
    out, seen = [], set()
    st = studios[city]
    syn = BOT_SYN.get(lang, {})
    hours = (st.get('hours') or {}).get(lang, '')
    cityname = st['city'].get(lang, st['city']['en'])

    # 0. Адрес, часы, телефон и запись — первыми: при равном счёте
    #    человеку нужнее они, а не случайная строка прайса
    _kb_add(out, seen, cityname + ' — ' + st['address'],
            '%s, %s. %s' % (cityname, st['address'], hours), st.get('maps', ''),
            syn.get('address', '') + ' ' + BOT_INTENT_EXTRA['address'].get(lang, ''))
    if hours:
        _kb_add(out, seen, hours, hours, '/%s/%s/%s' % (lang, city, REL['contacts']),
                syn.get('hours', '') + ' ' + BOT_INTENT_EXTRA['hours'].get(lang, ''))
    _kb_add(out, seen, st['phone'], st['phone'], 'tel:' + st['phone'].replace(' ', ''),
            syn.get('book', '') + ' ' + BOT_INTENT_EXTRA['book'].get(lang, ''))
    _kb_add(out, seen, HERO[lang]['cta'], '%s %s' % (CTABAND[lang]['p'], CTABAND[lang]['p2']),
            book_href(lang, city), syn.get('book', ''))

    # 0.5. Магазин: заказ, доставка, оплата. Только там, где корзина есть.
    if cart_on(city):
        for q, a in BOT_SHOP_QA.get(lang, []):
            _kb_add(out, seen, q, a, '/%s/%s/%s' % (lang, city, REL['cosmetics']), q + ' ' + a)

    # 1. Частые вопросы — отвечают на размытые вопросы лучше строк прайса
    fq = (ui.get('faq') or {}).get(lang) or {}
    for qa in (fq.get('faq') or []):
        _kb_add(out, seen, qa.get('q', ''), qa.get('a', ''),
                '/%s/%s/%s' % (lang, city, REL['faq']), qa.get('a', ''))

    # 2. Действующая акция — раньше прайса, иначе бот назовёт старую цену
    if promo.get('active') and city in (promo.get('cities') or []):
        pu = promo['ui'][lang]; pcur = promo['currency']
        for o in promo['offers']:
            if lang not in o.get('langs', LANGS):
                continue
            t = (o.get('title') or {}).get(lang) or ''
            if not t:
                continue
            def _p(now, was):
                # без старой цены — просто цена: экономию не с чем считать
                if not was:
                    return _money(now, pcur)
                return '%s (%s %s)' % (_money(now, pcur), pu['save'],
                                       _money(was - now, pcur))
            tiers = [t for t in (o.get('tiers') or [])
                     if lang in t.get('langs', LANGS)]
            if tiers:
                body = '; '.join('%s — %s' % ((x['label'].get(lang) or ''),
                                              _p(x['now'], x.get('was')))
                                 for x in tiers)
            elif (o.get('badge') or {}).get(lang):
                body = o['badge'][lang]
            else:
                body = _p(o['now'], o.get('was'))
            _kb_add(out, seen, '%s — %s' % (t, pu['label']),
                    '%s: %s. %s %s' % (t, body, pu['dates'], (o.get('desc') or {}).get(lang, '')),
                    '/%s/%s/' % (lang, city),
                    ' '.join([t, syn.get('price', ''), BOT_PROMO_WORDS.get(lang, '')]))

    # 2б. Подарочный сертификат — спрашивают под праздники, бот должен знать
    if gift_on(city):
        gu = gift['ui'][lang]
        gcur = gift['currency']
        sums = ', '.join(_money(a, gcur) for a in gift['amounts'])
        _kb_add(out, seen, gu['h1'],
                '%s %s: %s — %s. %s %s'
                % (gu['lead'], gu['amountsTitle'].lower(), sums, gu['anyAmount'],
                   gu['onlineShort'], gu['offlineShort']),
                '/%s/%s/%s' % (lang, city, REL['gift']),
                ' '.join([gu['h1'], gu['nav'], gu['kicker'],
                          GIFT_WORDS.get(lang, ''), syn.get('price', '')]))
        if gift_bonus_on():
            bu = gift['bonus']['ui'][lang]
            _kb_add(out, seen, '%s \u2014 %s' % (gu['h1'], bu['label']),
                    '%s %s' % (bu['rule'], bu['note']),
                    '/%s/%s/%s' % (lang, city, REL['gift']),
                    ' '.join([bu['title'], gu['h1'], gu['nav'],
                              GIFT_WORDS.get(lang, ''),
                              BOT_PROMO_WORDS.get(lang, '')]))

    # 3. Процедуры: описание + цена + ссылка на свою страницу
    for key, svc in services.items():
        if city not in (svc.get('cities') or []):
            continue
        for it in proc_list(key, city, lang):
            title = (it.get('title') or {}).get(lang) or ''
            lead = (it.get('lead') or {}).get(lang) or ''
            pr = proc_price(it, city, lang)
            text = ('%s — %s. %s' % (title, pr, lead)) if pr else ('%s. %s' % (title, lead))
            _kb_add(out, seen, title, text, '/%s/%s/%s' % (lang, city, proc_rel(it)),
                    _alias(it.get('group', ''), lang) + ' ' + lead)

    # 2. Строки прайса без отдельного описания
    cur = st['currency']
    for key, svc in services.items():
        if city not in (svc.get('cities') or []):
            continue
        for g in service_groups(key, city, lang):
            gt = (PGROUP_TITLE.get(g) or {}).get(lang) or ''
            rows = prices['groups'][g].get(lang) or prices['groups'][g].get('ru') or []
            for r in rows:
                lab = r.get('label') or ''
                val = _num(r)
                if not lab or val is None:
                    continue
                _kb_add(out, seen, lab, '%s — %d %s.%s' % (lab, val, cur,
                        (' Раздел: %s.' % gt) if gt and lang == 'ru' else (' %s.' % gt if gt else '')),
                        '/%s/%s/%s' % (lang, city, REL['prices']), gt + ' ' + _alias(g, lang))

    # 4. Услуги целиком
    for key, svc in services.items():
        if city not in (svc.get('cities') or []):
            continue
        card = (svc.get('card') or {}).get(lang) or {}
        if card.get('title'):
            gg = service_groups(key, city, lang)
            frm = next((x for x in (group_from(g, city, lang) for g in gg) if x), '')
            kw = ' '.join(_alias(g, lang) for g in gg)
            _kb_add(out, seen, card['title'],
                    '%s%s. %s' % (card['title'], (' — ' + frm) if frm else '', card.get('desc', '')),
                    '/%s/%s/%s/' % (lang, city, key), kw)

    # 5. Обучение
    for it in (courses['items'].get(lang) or []):
        if it['id'] not in (courses.get('visible') or []):
            continue
        pr = course_field(it, 'price', city)
        fmt = course_field(it, 'format', city)
        _kb_add(out, seen, it.get('title', ''),
                '%s — %s. %s' % (it.get('title', ''), pr, fmt),
                '/%s/%s/%s%s/' % (lang, city, REL['training'], it['id']),
                BOT_COURSE_WORDS.get(lang, ''), tag='course')

    _kb_expand(out, lang, cur)
    return out


def bot_data(lang, city):
    """Файл знаний для одного языка и города."""
    st = studios[city]
    digits = re.sub(r'[^0-9]', '', st['phone'])
    u = dict(BOT_UI[lang])
    u.pop('chips', None); u.pop('chips2', None)
    u.pop('shopChips', None); u.pop('shopChips2', None)
    u['hours'] = (st.get('hours') or {}).get(lang, '')
    u['stop'] = BOT_STOP.get(lang, '')
    u['red'] = BOT_RED.get(lang, '')
    u['course'] = BOT_COURSE_WORDS.get(lang, '')
    return {'ui': u,
            'esc': {'wa': 'https://wa.me/%s' % digits,
                    'viber': 'viber://chat?number=%%2B%s' % digits,
                    'tg': 'https://t.me/+%s' % digits,
                    'tel': 'tel:+%s' % digits,
                    'book': book_href(lang, city)},
            'items': bot_kb(lang, city)}


# ─────────────────────────── Сезонная акция ───────────────────────────

def _money(n, cur):
    return '%s %s' % ('{:,}'.format(n).replace(',', '\u202f'), cur)


def promo_row(o, lang, city, cur, u):
    """Строка акции: одна цена, несколько схем или скидка процентом.

    Перечёркнутую цену ставим только там, где она действительно была
    в прайсе. Пакет, которого раньше не продавали, идёт без неё:
    старую цену для него пришлось бы выдумать."""
    title = e(o['title'][lang])
    if o.get('link'):
        title = '<a href="/%s/%s/%s">%s</a>' % (lang, city, e(o['link']), title)
    head = ('<div class="ny-main"><h3>%s</h3><p>%s</p></div>'
            % (title, e(o['desc'][lang])))
    tiers = [t for t in (o.get('tiers') or []) if lang in t.get('langs', LANGS)]
    if tiers:
        li = ''.join('<li><span class="ny-t-l">%s</span>'
                     '<span class="ny-t-p"><b>%s</b>%s</span></li>'
                     % (e(t['label'][lang]), e(_money(t['now'], cur)),
                        ('<s>%s</s>' % e(_money(t['was'], cur))) if t.get('was') else '')
                     for t in tiers)
        return '<article class="ny-row">%s<ul class="ny-tiers">%s</ul></article>' % (head, li)
    badge = (o.get('badge') or {}).get(lang)
    if badge:
        return ('<article class="ny-row">%s<div class="ny-price"><b>%s</b></div>'
                '</article>' % (head, e(badge)))
    if not o.get('was'):
        return ('<article class="ny-row">%s<div class="ny-price"><b>%s</b></div>'
                '</article>' % (head, e(_money(o['now'], cur))))
    save = o['was'] - o['now']
    return ('<article class="ny-row">%s<div class="ny-price"><b>%s</b><s>%s</s>'
            '<span class="ny-save">%s %s</span></div></article>'
            % (head, e(_money(o['now'], cur)), e(_money(o['was'], cur)),
               e(u['save']), e(_money(save, cur))))


def ny_gift(lang, city):
    """Сертификат внутри новогоднего блока: справа высокое фото, и под
    кнопкой оставалось пустое место. Акция та же, что на странице
    сертификата, — тексты и суммы берём оттуда, руками не дублируем."""
    if not (gift_on(city) and gift_bonus_on()):
        return ''
    g = gift['ui'][lang]; b = gift['bonus']['ui'][lang]
    # Заголовок берём у акции, а не у сертификата: сразу под блоком идёт
    # секция «Подарочный сертификат», и два одинаковых заголовка подряд
    # читаются как ошибка вёрстки.
    return ('<aside class="ny-gift">'
            '<span class="ny-gift-tag">+%d\u202f%%</span>'
            '<span class="ny-gift-kicker">%s</span>'
            '<h3>%s</h3>'
            '<p class="ny-gift-rule">%s</p>'
            '<ul class="ny-gift-rows">%s</ul>'
            '<a class="btn ny-gift-cta" href="/%s/%s/%s">%s</a>'
            '</aside>'
            % (gift['bonus']['percent'], e(g['homeTitle']), e(b['title']), e(b['rule']),
               gift_bonus_rows(lang), lang, city, REL['gift'], e(g['cta'])))


def promo_block(lang, city):
    """Сезонная акция на главной. Выключается строкой active в promo.json."""
    if not promo.get('active') or city not in promo.get('cities', []):
        return ''
    u = promo['ui'][lang]; cur = promo['currency']
    rows = ''.join(promo_row(o, lang, city, cur, u)
                   for o in promo['offers'] if lang in o.get('langs', LANGS))
    if not rows:
        return ''
    terms = (promo.get('terms') or {}).get(lang) or []
    pix = ''
    for n, alt in (('ny-1', u.get('alt', '')), ('ny-2', '')):
        pix += ('<picture><source srcset="/assets/photos/%s.webp" type="image/webp">'
                '<img src="/assets/photos/%s.jpg" alt="%s" width="760" height="1140" '
                'loading="lazy" decoding="async"></picture>' % (n, n, e(alt)))
    return ('<section class="ny">'
            '<div class="ny-snow" aria-hidden="true"></div>'
            '<div class="ny-grid">'
            '<figure class="ny-pix">%s</figure>'
            '<div class="ny-col"><div class="ny-in">'
            '<div class="ny-head"><span class="ny-label">%s</span>'
            '<span class="ny-dates">%s</span><span class="ny-brand">HI SISTERS</span></div>'
            '<h2>%s</h2><p class="ny-lead">%s</p>'
            '<div class="ny-rows">%s</div>'
            '%s'
            '<a class="btn ny-cta" href="%s" data-book>%s</a>'
            '%s'
            '</div></div></div></section>'
            % (pix, e(u['label']), e(u['dates']), e(u['title']),
               e(u.get('lead', '')), rows,
               ('<div class="ny-terms"><h3>%s</h3><ul>%s</ul></div>'
                % (e(u.get('terms', '')), ''.join('<li>%s</li>' % e(x) for x in terms))) if terms else '',
               book_href(lang, city), e(u['cta']), ny_gift(lang, city)))


def gift_wa(lang, city):
    """WhatsApp с готовым текстом заявки на сертификат."""
    return 'https://wa.me/%s?text=%s' % (
        re.sub(r'[^0-9]', '', studios[city]['phone']),
        quote(gift['ui'][lang]['wa']))


def gift_sums(lang):
    """Номиналы-подсказки. Сумма всё равно любая — это только ориентир."""
    cur = gift['currency']
    return ''.join('<li>%s</li>' % e(_money(a, cur)) for a in gift['amounts'])


GIFT_ENOUGH = {
 'ru': {'for': 'Хватает на', 'one': 'сеанс', 'few': 'сеанса'},
 'uk': {'for': 'Вистачить на', 'one': 'сеанс', 'few': 'сеанси'},
 'cs': {'for': 'Vystačí na', 'one': 'sezení', 'few': 'sezení'},
 'en': {'for': 'Enough for', 'one': 'session', 'few': 'sessions'},
 'es': {'for': 'Alcanza para', 'one': 'sesión', 'few': 'sesiones'},
}
# фотографии к номиналам: подбираются по словам в названии позиции,
# повторов избегаем — иначе четыре карточки выглядят одинаково
GIFT_PIX = [('бикини', 'gift-laser-bikini.jpg'),
            ('голен', 'gift-laser-legs.jpg'),
            ('ноги', 'gift-laser-legs.jpg'),
            ('подмышк', 'gift-laser-underarms.jpg')]
GIFT_PIX_REST = ['gift-laser-body.jpg', 'gift-laser-underarms.jpg',
                 'gift-laser-legs.jpg', 'gift-laser-bikini.jpg']


def gift_enough(lang):
    """Что покрывает каждый номинал — считаем по нашему же прайсу, чтобы
    подпись не могла разойтись с ценами. Берём позицию, которая лучше всего
    «съедает» сумму, не больше четырёх сеансов, и не повторяем позиции."""
    rows_ru, rows_loc = [], []
    for grp, key in (('laserWomen', 'price'), ('complexes', 'now')):
        ru = prices['groups'][grp]['ru']
        loc = prices['groups'][grp].get(lang) or ru
        for i, r in enumerate(ru):
            if not r.get(key):
                continue
            lab = (loc[i].get('label') if i < len(loc) else None) or r.get('label', '')
            rows_ru.append((r.get('label', ''), r[key]))
            rows_loc.append(lab)
    out, used, pix_used = [], set(), set()
    cur = gift['currency']
    t = GIFT_ENOUGH[lang]
    for a in gift['amounts']:
        best = None
        for i, (ru_lab, pz) in enumerate(rows_ru):
            if ru_lab in used or pz > a:
                continue
            n = min(4, a // pz)
            if n < 1:
                continue
            score = n * pz
            if not best or score > best[0] or (score == best[0] and pz > best[2]):
                best = (score, ru_lab, pz, n, rows_loc[i])
        if not best:
            out.append((a, '', ''))
            continue
        used.add(best[1])
        low = best[1].lower()
        img = ''
        for word, f in GIFT_PIX:
            if word in low and f not in pix_used:
                img = f
                break
        if not img:
            img = next((f for f in GIFT_PIX_REST if f not in pix_used), GIFT_PIX_REST[0])
        pix_used.add(img)
        n = best[3]
        what = best[4] if n == 1 else '%s \u2014 %d\u202f%s' % (best[4], n, t['one'] if n == 1 else t['few'])
        out.append((a, what, img))
    return ''.join(
        '<li class="gift-sum">'
        '<img src="/assets/%s" alt="" loading="lazy" width="410" height="300">'
        '<span class="gift-sum-in"><b>%s</b><span>%s %s</span></span></li>'
        % (e(img), e(_money(a, cur)), e(t['for']), e(what))
        if img else '<li class="gift-sum gift-sum-bare"><b>%s</b></li>' % e(_money(a, cur))
        for a, what, img in out)


def gift_card(lang):
    """Карточка сертификата: рисуем вёрсткой, отдельная картинка не нужна."""
    g = gift['ui'][lang]
    cur = gift['currency']
    lo, hi = gift['amounts'][0], gift['amounts'][-1]
    # обёртка нужна ради перспективы: наклон задаётся на самой карточке,
    # а точка схода должна жить на родителе, иначе карточка плющится
    return ('<div class="gift-card-lie" data-gift-tilt>'
            '<figure class="gift-card" role="img" aria-label="%s">'
            '<span class="hero-mark gift-card-mark" aria-hidden="true">'
            '<span class="m-top"></span><span class="m-sub"></span></span>'
            '<figcaption class="gift-card-ttl">%s</figcaption>'
            '<span class="gift-card-sum">%s \u2013 %s</span>'
            '<span class="gift-card-light" aria-hidden="true"></span>'
            '<span class="gift-card-glint" aria-hidden="true"></span>'
            '</figure></div>'
            % (e(g['alt']), e(g['h1']), e(_money(lo, cur)), e(_money(hi, cur))))


def gift_bonus_on():
    """Акция включается строкой active в gift.json → bonus."""
    b = gift.get('bonus') or {}
    return bool(b.get('active'))


def gift_bonus_rows(lang):
    """Сколько платишь и сколько получаешь. Считаем, а не пишем руками:
    проценты в одном месте, иначе в пяти языках разъедутся."""
    b = gift['bonus']; u = b['ui'][lang]; cur = gift['currency']
    pct = b['percent']
    return ''.join(
        '<li><span class="gb-pay"><span class="gb-k">%s</span>%s</span>'
        '<span class="gb-arrow" aria-hidden="true">\u2192</span>'
        '<span class="gb-get"><span class="gb-k">%s</span>%s</span></li>'
        % (e(u['ex']), e(_money(a, cur)), e(u['get']),
           e(_money(a + a * pct // 100, cur)))
        for a in b['examples'])


def gift_bonus_line(lang):
    """Одна строка для главной — чтобы акцию было видно до перехода на страницу."""
    if not gift_bonus_on():
        return ''
    u = gift['bonus']['ui'][lang]
    return ('<p class="gift-bonus-line"><span class="gift-bonus-tag">+%d\u202f%%</span>%s</p>'
            % (gift['bonus']['percent'], e(u['rule'])))


def gift_bonus_block(lang):
    """Блок акции на странице сертификата."""
    if not gift_bonus_on():
        return ''
    u = gift['bonus']['ui'][lang]
    return ('<section class="gb"><div class="wrap"><div class="gb-in">'
            '<span class="gb-label">%s</span>'
            '<h2>%s</h2>'
            '<p class="gb-rule">%s</p>'
            '<ul class="gb-rows">%s</ul>'
            '<p class="gb-note">%s</p>'
            '</div></div></section>'
            % (e(u['label']), e(u['title']), e(u['rule']),
               gift_bonus_rows(lang), e(u['note'])))


def gift_block(lang, city):
    """Короткий блок на главной. Выключается строкой active в gift.json —
    а отдельно от неё строкой home: сам сертификат и его страница остаются,
    уходит только блок с главной. Анна убрала его 22.12.2026, когда акция
    по сертификатам переехала в новогодний блок и два блока про сертификат
    на одной странице стали повтором. Вернуть: home: true."""
    if not gift_on(city) or gift.get('home') is False:
        return ''
    g = gift['ui'][lang]
    addr = studios[city]['address']
    return ('<section class="gift"><div class="wrap"><div class="gift-grid">'
            '%s'
            '<div class="gift-col">'
            '<span class="kicker">%s</span>'
            '<h2>%s</h2>'
            '<p class="gift-lead">%s</p>'
            '<ul class="gift-sums">%s</ul>'
            '<p class="gift-any">%s</p>'
            '%s'
            '<div class="gift-ways">'
            '<div class="gift-way"><h3>%s</h3><p>%s</p></div>'
            '<div class="gift-way"><h3>%s</h3><p>%s</p></div>'
            '</div>'
            '<div class="cta-row">'
            '<a class="btn btn-gold" href="%s" target="_blank" rel="noopener" data-wa>%s</a>'
            '<a class="gift-more" href="/%s/%s/%s">%s</a>'
            '</div></div></div></div></section>'
            % (gift_card(lang), e(g['kicker']), e(g['homeTitle']), e(g['lead']),
               gift_sums(lang), e(g['anyAmount']), gift_bonus_line(lang),
               e(g['onlineTitle']), e(g['onlineShort']),
               e(g['offlineTitle']), e(g['offlineShort']),
               gift_wa(lang, city), e(g['cta']),
               lang, city, REL['gift'], e(g['more'])))


def build_gift(lang, city):
    """Страница сертификата: номиналы, два способа купить, условия."""
    if not gift_on(city):
        return None
    g = gift['ui'][lang]
    st = studios[city]
    cityname = st['city'].get(lang, st['city']['en'])
    steps = ''.join('<li>%s</li>' % e(s) for s in g['onlineSteps'])
    terms = ''.join('<li>%s</li>' % e(x) for x in g['terms'])
    offline = g['offlineText'].replace('{address}', st['address'])
    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(g['kicker'])} \u00b7 {e(cityname)}</div>
  <h1>{e(g['h1'])}</h1>
  <p class="lead">{e(g['lead'])}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{gift_wa(lang, city)}" target="_blank" rel="noopener" data-wa>{e(g['cta'])}</a>
  </div>
</div></section>

{gift_bonus_block(lang)}

<section class="alt"><div class="wrap">
  <div class="gift-grid">
    {gift_card(lang)}
    <div class="gift-col">
      <div class="sec-head"><h2>{e(g['amountsTitle'])}</h2></div>
      <ul class="gift-enough">{gift_enough(lang)}</ul>
      <p class="gift-any">{e(g['anyAmount'])}</p>
    </div>
  </div>
</div></section>

<section><div class="wrap">
  <div class="gift-ways gift-ways-lg">
    <div class="gift-way">
      <h3>{e(g['onlineTitle'])}</h3>
      <ol class="gift-steps">{steps}</ol>
      <a class="btn btn-gold" href="{gift_wa(lang, city)}" target="_blank" rel="noopener" data-wa>{e(g['cta'])}</a>
    </div>
    <div class="gift-way">
      <h3>{e(g['offlineTitle'])}</h3>
      <p>{e(offline)}</p>
      <p class="gift-hours"><a href="{st.get('maps', '#')}" target="_blank" rel="noopener">{nbsp_num(e(st['address']))}</a></p>
    </div>
  </div>
</div></section>

<section class="alt"><div class="wrap">
  <div class="sec-head"><h2>{e(g['termsTitle'])}</h2></div>
  <ul class="gift-terms">{terms}</ul>
</div></section>
"""
    sch = crumbs(lang, city, [(g['h1'], REL['gift'])])
    return doc(lang, city, REL['gift'], 'gift', g['seoTitle'], g['seoDesc'], main,
               cta=g['cta'], schema=sch, add_city=False, other_rel='')


DIR_LINK = {'epil': 'laser', 'cosm': 'cosmetology', 'electro': 'electro'}


REV_NAV = {'ru': ('Предыдущие отзывы', 'Следующие отзывы'),
           'uk': ('Попередні відгуки', 'Наступні відгуки'),
           'cs': ('Předchozí recenze', 'Další recenze'),
           'en': ('Previous reviews', 'Next reviews'),
           'es': ('Reseñas anteriores', 'Reseñas siguientes')}


def reviews_block(lang, n=3, alt=False, city='prague', carousel=False):
    """Отзывы: сеткой на внутренних страницах, каруселью — на главной."""
    sec = SECTIONS[lang]
    items = (reviews.get(lang) or reviews['ru'])[:n]
    cards = ''.join(f"""
      <figure class="rev"><div class="stars">★★★★★</div><p>{e(r['q'])}</p>"""
                    f"""<cite>{e(r['name'])} · Google</cite></figure>"""
                    for r in items) if carousel else ''.join(f"""
      <figure class="rev"><div class="stars">★★★★★</div><p>{e(r['q'])}</p><cite>{e(r['name'])}</cite></figure>"""
                    for r in items)
    if not carousel:
        return f"""
<section class="rose"><div class="wrap">
  <div class="sec-head"><h2>{e(sec['revs'])}</h2></div>
  {trust_link(city, lang)}
  <div class="revs">{cards}</div>
</div></section>"""
    prev_, next_ = REV_NAV[lang]
    return f"""
<section class="rose"><div class="wrap">
  <div class="sec-head"><h2>{e(sec['revs'])}</h2></div>
  {trust_link(city, lang)}
  <div class="rev-car" data-car>
    <button class="rc-btn rc-prev" type="button" aria-label="{e(prev_)}">‹</button>
    <div class="rc-track">{cards}</div>
    <button class="rc-btn rc-next" type="button" aria-label="{e(next_)}">›</button>
  </div>
</div></section>"""



# ───────────────────────────────── главная ─────────────────────────────────
# ─────────────────── иконки карточек ───────────────────
# Простые линейные иконки: по одной на карточку принципов и отличий.
ICONS = {
 'target': '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.4"/><path d="M12 1.8v2.6M12 19.6v2.6M1.8 12h2.6M19.6 12h2.6"/>',
 'talk':   '<path d="M20.5 12.3c0 3.8-3.6 6.9-8 6.9-1 0-2-.2-2.9-.5L4.5 20.5l1.3-3.4c-1.3-1.2-2.1-2.9-2.1-4.8 0-3.8 3.6-6.9 8-6.9s8.8 3.1 8.8 6.9Z"/><path d="M8.8 12h.01M12 12h.01M15.2 12h.01"/>',
 'badge':  '<path d="M12 2.6l2.6 1.9 3.2-.2.6 3.1 2.4 2.1-1.6 2.8 1.6 2.8-2.4 2.1-.6 3.1-3.2-.2L12 21.4l-2.6-1.9-3.2.2-.6-3.1L3.2 14.5l1.6-2.8-1.6-2.8 2.4-2.1.6-3.1 3.2.2Z"/><path d="M9.2 12.1l1.9 1.9 3.7-3.9"/>',
 'clock':  '<circle cx="12" cy="12" r="8.6"/><path d="M12 7.2V12l3.2 2"/>',
 'shield': '<path d="M12 2.8l7.2 2.7v5.8c0 4.3-3 8.1-7.2 9.4-4.2-1.3-7.2-5.1-7.2-9.4V5.5Z"/><path d="M9 12.1l2 2.1 4.2-4.4"/>',
 'tune':   '<path d="M4.5 7.5h10M17 7.5h2.5M4.5 16.5h3M10 16.5h9.5"/><circle cx="15.5" cy="7.5" r="2.2"/><circle cx="8.5" cy="16.5" r="2.2"/>',
}
ICO_VALUES = ('target', 'talk', 'badge')      # «Почему к нам возвращаются»
ICO_ADVANT = ('clock', 'shield', 'tune')      # «Чем мы отличаемся»


def ico(key):
    """Кружок с линейной иконкой; неизвестный ключ просто ничего не рисует."""
    body = ICONS.get(key)
    if not body:
        return ''
    return ('<div class="card-ico" aria-hidden="true"><svg viewBox="0 0 24 24">%s</svg></div>' % body)


def icon_cards(items, keys):
    """Карточки «иконка — заголовок — текст» из списка пар (title, desc)."""
    out = ''
    for n, (t_, d_) in enumerate(items):
        out += ('<div class="card">%s<h3>%s</h3><p>%s</p></div>'
                % (ico(keys[n % len(keys)]), e(t_), e(d_)))
    return out


# ─────────────────── фото-блоки ───────────────────
PHOTO_BAND = {
 'ru': ('Hi Sisters Clinic',
        'Курс считаем под ваши параметры, а не по шаблону',
        'Перед первым сеансом смотрим тип волоса, фототип кожи и гормональный фон. От этого зависят '
        'мощность, интервалы между процедурами и само число сеансов — поэтому мы не обещаем «пять '
        'процедур всем», а считаем курс лично для вас и честно говорим, сколько он займёт.'),
 'uk': ('Hi Sisters Clinic',
        'Курс рахуємо під ваші параметри, а не за шаблоном',
        'Перед першим сеансом дивимось тип волосся, фототип шкіри та гормональний фон. Від цього залежать '
        'потужність, інтервали між процедурами і саме число сеансів — тому ми не обіцяємо «п’ять процедур '
        'усім», а рахуємо курс особисто для вас і чесно кажемо, скільки він триватиме.'),
 'cs': ('Hi Sisters Clinic',
        'Kurz počítáme podle vašich parametrů, ne podle šablony',
        'Před prvním sezením se díváme na typ chloupků, fototyp pleti a hormonální pozadí. Na tom závisí '
        'výkon, intervaly mezi procedurami i samotný počet sezení — proto neslibujeme „pět procedur pro '
        'všechny“, ale kurz počítáme přímo pro vás a na rovinu řekneme, jak dlouho potrvá.'),
 'en': ('Hi Sisters Clinic',
        'Your course is calculated for you, not from a template',
        'Before the first session we look at your hair type, skin phototype and hormonal background. Power, '
        'the intervals between sessions and the number of sessions all follow from that — so we never promise '
        '“five sessions for everyone”. We calculate the course for you and tell you honestly how long it takes.'),
 'es': ('Hi Sisters Clinic',
        'El curso se calcula según tus parámetros, no según una plantilla',
        'Antes de la primera sesión valoramos el tipo de vello, el fototipo de la piel y el fondo hormonal. '
        'De ahí dependen la potencia, los intervalos entre sesiones y el número de sesiones: por eso no '
        'prometemos «cinco sesiones para todas», calculamos el curso para ti y te decimos con honestidad '
        'cuánto durará.'),
}


def photo_band(lang, city, img='/assets/photos/band-gold.jpg'):
    """Широкая полоса со студийным кадром под затемнением и призывом записаться."""
    kick, head_, text = PHOTO_BAND[lang]
    h = HERO[lang]
    return f"""
<section class="photo-band" style="--pb-img:url('{img}');--pb-img-w:url('{img.replace('.jpg', '.webp')}')"><div class="wrap">
  <div class="pb-in">
    <div class="pb-kicker">{e(kick)}</div>
    <h2>{e(head_)}</h2>
    <p>{e(text)}</p>
    <div class="cta-row">
      <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
      <span class="free">{e(h['free'])}</span>
    </div>
  </div>
</div></section>"""


def split_block(img, alt, head_, paras, points=(), sec_class='alt', rev=False):
    """Текст и фотография в две колонки: фото справа, если не указано иначе."""
    ps = ''.join('<p>%s</p>' % e(x) for x in paras)
    li = ''.join('<li>%s</li>' % e(x) for x in points)
    pic = ('<figure class="split-img"><picture>'
           '<source srcset="%s" type="image/webp">'
           '<img src="%s" alt="%s" loading="lazy" width="1100" height="780">'
           '</picture></figure>' % (e(img.replace('.jpg', '.webp')), e(img), e(alt)))
    txt = ('<div class="split-txt"><h2>%s</h2>%s%s</div>'
           % (e(head_), ps, ('<ul>%s</ul>' % li) if li else ''))
    inner = (pic + txt) if rev else (txt + pic)
    return ('\n<section class="%s"><div class="wrap"><div class="split%s">%s</div></div></section>'
            % (sec_class, ' split-rev' if rev else '', inner))


# Тексты к фотографиям: по блоку на «О нас», обучение и косметологию.
SPLIT_ABOUT = {
 'ru': ('Мы работаем с кожей, а не с прайсом',
        ['Hi Sisters — это клиника в Праге и студия в Валенсии. Начинали мы с эпиляции и остались в ней '
         'главными, а рядом выросли косметология, трихология и уход за кожей головы.',
         'Нам важно, чтобы человек уходил с планом, а не с абонементом: сколько сеансов нужно именно '
         'вам, через какие промежутки и что происходит между ними.'],
        ['Семь специалисток в Праге, включая врача-дерматолога',
         'Параметры подбираем на каждом сеансе заново',
         'Консультация перед первой процедурой — бесплатно']),
 'uk': ('Ми працюємо зі шкірою, а не з прайсом',
        ['Hi Sisters — це клініка у Празі та студія у Валенсії. Починали ми з епіляції й лишилися в ній '
         'головними, а поруч виросли косметологія, трихологія та догляд за шкірою голови.',
         'Нам важливо, щоб людина йшла з планом, а не з абонементом: скільки сеансів потрібно саме вам, '
         'через які проміжки і що відбувається між ними.'],
        ['Сім спеціалісток у Празі, включно з лікаркою-дерматологинею',
         'Параметри добираємо на кожному сеансі заново',
         'Консультація перед першою процедурою — безкоштовно']),
 'cs': ('Pracujeme s pletí, ne s ceníkem',
        ['Hi Sisters jsou klinika v Praze a studio ve Valencii. Začínali jsme epilací a ta zůstala naší '
         'hlavní službou, vedle ní vyrostla kosmetologie, trichologie a péče o pokožku hlavy.',
         'Záleží nám na tom, aby klientka odcházela s plánem, ne s předplatným: kolik sezení potřebuje '
         'právě ona, v jakých rozestupech a co se děje mezi nimi.'],
        ['Sedm specialistek v Praze včetně lékařky dermatoložky',
         'Parametry nastavujeme znovu při každém sezení',
         'Konzultace před první procedurou je zdarma']),
 'en': ('We work with your skin, not with a price list',
        ['Hi Sisters is a clinic in Prague and a studio in Valencia. We started with hair removal and it is '
         'still what we are known for, with skincare, trichology and scalp care growing alongside it.',
         'What matters to us is that you leave with a plan rather than a subscription: how many sessions '
         'you personally need, how far apart, and what happens in between.'],
        ['Seven specialists in Prague, including a dermatologist',
         'Settings are chosen afresh at every session',
         'The consultation before your first treatment is free']),
 'es': ('Trabajamos con tu piel, no con una lista de precios',
        ['Hi Sisters son una clínica en Praga y un estudio en Valencia. Empezamos con la depilación y sigue siendo '
         'lo nuestro; junto a ella crecieron la cosmetología, la tricología y el cuidado del cuero cabelludo.',
         'Nos importa que salgas con un plan y no con un bono: cuántas sesiones necesitas tú, con qué '
         'intervalos y qué ocurre entre una y otra.'],
        ['Siete especialistas en Praga, incluida una médica dermatóloga',
         'Los parámetros se ajustan en cada sesión',
         'La consulta antes del primer tratamiento es gratuita']),
}

SPLIT_TRAIN = {
 'ru': ('Учат те, кто каждый день работает с клиентами',
        ['Курсы ведут мастера Hi Sisters — на тех же аппаратах и по тем же протоколам, что и с клиентами. '
         'Поэтому разговор идёт не про идеальные случаи из учебника, а про то, что реально приходит в кабинет.',
         'Программа каждого курса расписана ниже: видно, что разбираем в теории и что отрабатываем руками.']),
 'uk': ('Навчають ті, хто щодня працює з клієнтами',
        ['Курси ведуть майстрині Hi Sisters — на тих самих апаратах і за тими самими протоколами, що й з '
         'клієнтами. Тому мова йде не про ідеальні випадки з підручника, а про те, що реально приходить у кабінет.',
         'Програма кожного курсу розписана нижче: видно, що розбираємо в теорії і що відпрацьовуємо руками.']),
 'cs': ('Učí ty, které s klientkami pracují každý den',
        ['Kurzy vedou specialistky Hi Sisters — na stejných přístrojích a podle stejných protokolů jako '
         's klientkami. Nejde tedy o ideální případy z učebnice, ale o to, co do ordinace opravdu chodí.',
         'Program každého kurzu je rozepsaný níže: je vidět, co probíráme v teorii a co si osaháte rukama.']),
 'en': ('Taught by the people who work with clients every day',
        ['The courses are run by Hi Sisters specialists, on the same machines and the same protocols they '
         'use with clients. So the conversation is about what actually walks into the room, not textbook cases.',
         'The programme of every course is listed below: you can see what we cover in theory and what you '
         'practise with your own hands.']),
 'es': ('Enseñan quienes trabajan con clientas cada día',
        ['Los cursos los imparten las especialistas de Hi Sisters, con los mismos equipos y protocolos que '
         'usan con las clientas. Por eso hablamos de lo que llega de verdad a la cabina, no de casos de manual.',
         'El programa de cada curso está detallado abajo: se ve qué vemos en teoría y qué se practica a mano.']),
}

SPLIT_COSM = {
 'ru': ('Протокол подбираем под состояние кожи',
        ['Перед процедурой смотрим на состояние кожи, а не на список популярных услуг: от этого зависит, '
         'что подойдёт именно сейчас, а что лучше отложить на потом.',
         'Препараты и концентрации подбираем под задачу — и честно говорим, если за одну процедуру нужного '
         'эффекта не будет.']),
 'uk': ('Протокол добираємо під стан шкіри',
        ['Перед процедурою дивимось на стан шкіри, а не на список популярних послуг: від цього залежить, '
         'що підійде саме зараз, а що краще відкласти.',
         'Препарати й концентрації добираємо під задачу — і чесно кажемо, якщо за одну процедуру потрібного '
         'ефекту не буде.']),
 'cs': ('Protokol volíme podle stavu pleti',
        ['Před procedurou se díváme na stav pleti, ne na seznam oblíbených služeb: podle toho se pozná, '
         'co se hodí právě teď a co je lepší odložit.',
         'Přípravky a koncentrace volíme podle cíle — a na rovinu řekneme, když jedna procedura na '
         'požadovaný výsledek stačit nebude.']),
 'en': ('The protocol follows the condition of your skin',
        ['Before a treatment we look at the state of your skin rather than at a list of popular services: '
         'that is what decides what suits you now and what is better postponed.',
         'Products and concentrations are chosen for the goal — and we say honestly when one session will '
         'not get you the result you want.']),
 'es': ('El protocolo se elige según el estado de la piel',
        ['Antes del tratamiento miramos el estado de la piel y no una lista de servicios populares: de ahí '
         'depende qué conviene ahora y qué es mejor dejar para más adelante.',
         'Los productos y las concentraciones se eligen según el objetivo, y decimos con honestidad cuando '
         'una sola sesión no dará el resultado buscado.']),
}


def build_home(lang, city):
    """Коротко: кто мы, сколько стоит, что говорят — и кнопка записи."""
    st = studios[city]
    h = HERO[lang]; pf = PROOF[lang]; sec = SECTIONS[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    price = hero_price(city, lang)
    hours = (st.get('hours') or {}).get(lang, '')

    dirs = ''
    for dkey, grp in DIR_GROUPS[city]:
        dt, dd = DIR_TEXT[lang][dkey]
        pf_ = group_from(grp, city, lang)
        tgt = DIR_LINK[dkey]
        href = ('/%s/%s/%s/' % (lang, city, tgt)
                if tgt in services and city in services[tgt]['cities'] and services[tgt]['page'].get(lang)
                else '/%s/%s/services/' % (lang, city))
        dirs += ('<a class="dir" href="%s"><b>%s</b><span>%s</span>%s</a>'
                 % (href, e(dt), e(dd), '<em>%s</em>' % e(pf_) if pf_ else ''))

    vals = (pick(ui['about'], lang).get('values') or [])[:3]
    why = icon_cards([(v['title'], v['desc']) for v in vals], ICO_VALUES)

    # цена идёт отдельным предложением, поэтому начинаем её с заглавной буквы
    price_s = (price[0].upper() + price[1:] + '. ') if price else ''
    seo = (HOME_SEO.get(city) or {}).get(lang)
    if seo:
        title, desc = seo
    else:
        title = '%s %s — Hi Sisters Clinic' % (KICKER[city][lang], cityname)
        desc = '%s %s%s.' % (h['lead'], price_s, st['address'])

    main = f"""
<section class="hero"><div class="wrap"><div class="hero-grid"><div>
  <h1 class="h1-seo">{e(H1_SEO[city][lang])}</h1>
  <p class="slogan">{slogan_html(lang)}</p>
  <p class="lead">{e(h['lead'])}</p>
  <div class="dirs">{dirs}</div>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
    <a class="btn btn-ghost" href="/{lang}/{city}/services/">{e(h['cta2'])}</a>
    <span class="free">{e(h['free'])}</span>
  </div>
  <div class="proof">
    {clients_badge(lang)}
    <div class="proof-side">
      {trust_link(city, lang)}
      <div class="proof-years"><b>7+</b> {e(pf['years'])}</div>
    </div>
  </div>
  <p class="where">{e(cityname)} · <a href="{st.get('maps','#')}" target="_blank" rel="noopener">{nbsp_num(e(st['address']))}</a>{' · ' + e(hours) if hours else ''}</p>
</div>
  <figure class="hero-pic">
    <div class="hero-mark" role="img" aria-label="Hi Sisters Clinic">
      <span class="m-top"></span><span class="m-sub"></span>
    </div>
    <figcaption>{e(studios['prague']['city'].get(lang, 'Praha'))} · {e(studios['valencia']['city'].get(lang, 'Valencia'))}</figcaption>
  </figure>
</div></div></section>
{promo_block(lang, city)}
{gift_block(lang, city)}
{services_list(lang, city)}
<section class="rose rose-photo"><div class="wrap">
  <div class="sec-head"><h2>{e(sec['why'])}</h2></div>
  <div class="cards">{why}</div>
</div></section>
{team_mini(lang, city)}
{advantages_block(lang, city)}
{photo_band(lang, city)}
""" + reviews_block(lang, 24, city=city, carousel=True)
    return doc(lang, city, '', 'home', title, desc, main,
               schema=jld(biz_schema(lang, city)) + org_schema(lang, city))


# ──────────────────────────────── услуги ────────────────────────────────
SLIDE_UI = {
 'ru': {'kick': 'Прайс', 'hint': 'Листайте вбок', 'prev': 'Назад', 'next': 'Вперёд'},
 'uk': {'kick': 'Прайс', 'hint': 'Гортайте вбік', 'prev': 'Назад', 'next': 'Вперед'},
 'cs': {'kick': 'Ceník', 'hint': 'Posouvejte do strany', 'prev': 'Zpět', 'next': 'Dál'},
 'en': {'kick': 'Price list', 'hint': 'Swipe sideways', 'prev': 'Back', 'next': 'Next'},
 'es': {'kick': 'Tarifa', 'hint': 'Desliza a un lado', 'prev': 'Atrás', 'next': 'Siguiente'},
}

SLIDES_JS = """
(function(){
  var box=document.getElementById('pslides'); if(!box) return;
  function step(d){
    var c=box.querySelector('.pslide'); if(!c) return;
    box.scrollBy({left:d*(c.offsetWidth+14),behavior:'smooth'});
  }
  var p=document.getElementById('pprev'), n=document.getElementById('pnext');
  if(p) p.addEventListener('click',function(){step(-1);});
  if(n) n.addEventListener('click',function(){step(1);});
})();
"""


def price_slides(lang, city):
    """Прайс карточками, которые листаются вбок: одна услуга — один слайд."""
    u = SLIDE_UI[lang]
    h = HERO[lang]
    cards = ''
    for grp in pgroups(city, lang):
        rows = price_rows(grp, city, lang, order=False)
        if not rows:
            continue
        t_ = (PGROUP_TITLE.get(grp) or {}).get(lang, grp)
        cards += ('<article class="pslide"><div class="pslide-in">'
                  '<div class="pslide-kick">%s</div><h3>%s</h3>%s'
                  '<div class="pslide-cta"><a class="btn btn-sm" href="%s" data-book>%s</a></div>'
                  '</div></article>'
                  % (e(u['kick']), e(t_), rows, book_href(lang, city), e(h['cta'])))
    if not cards:
        return ''
    return ('<div class="pslides" id="pslides">%s</div>'
            '<div class="pnav"><button id="pprev" type="button" aria-label="%s">\u2039</button>'
            '<button id="pnext" type="button" aria-label="%s">\u203a</button>'
            '<span class="pnav-hint">%s</span></div>'
            '<script>%s</script>'
            % (cards, e(u['prev']), e(u['next']), e(u['hint']), SLIDES_JS))


def service_blocks(lang, city):
    """Короткий разбор каждой услуги: кому, как идёт курс, чего ждать."""
    t = svcblocks['title'][lang]
    more = svcblocks['more'][lang]
    out = ''
    for it in svcblocks['items']:
        key = it['key']
        if key not in services or city not in services[key]['cities']:
            continue
        d = it.get(lang) or it['ru']
        price = group_from(SERVICE_GROUP.get(city, {}).get(key, ''), city, lang)
        link = ('<a class="btn btn-sm btn-ghost" href="/%s/%s/%s/">%s</a>'
                % (lang, city, key, e(more))) if services[key]['page'].get(lang) else ''
        out += ('<article class="svc-block"><h3>%s</h3><p>%s</p><ul>%s</ul>'
                '<div class="svc-block-foot">%s%s</div></article>'
                % (e(d['h']), e(d['p']),
                   ''.join('<li>%s</li>' % e(x) for x in d['li']),
                   ('<span class="svc-price">%s</span>' % e(price)) if price else '',
                   link))
    if not out:
        return ''
    return ('<section class="lilac"><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2></div>'
            '<div class="svc-blocks">%s</div></div></section>' % (e(t), out))


PROC_INDEX = {'ru': 'Процедуры по направлениям',
              'uk': 'Процедури за напрямами',
              'cs': 'Procedury podle oborů',
              'en': 'Treatments by area',
              'es': 'Tratamientos por área'}


def procedures_index(lang, city):
    """Перечень всех процедур города со ссылками: и клиенту удобнее, и поиску понятнее."""
    out = ''
    for key, svc in services.items():
        if city not in svc.get('cities', []) or not svc.get('page', {}).get(lang):
            continue
        items = proc_list(key, city, lang)
        if not items:
            continue
        card = svc['card'].get(lang) or svc['card']['ru']
        links = ''.join('<a href="/%s/%s/%s">%s</a>' % (lang, city, proc_rel(it), e(it['title'][lang]))
                        for it in items)
        out += ('<div class="proc-idx"><h3><a href="/%s/%s/%s/">%s</a></h3>'
                '<div class="more-list">%s</div></div>'
                % (lang, city, key, e(card['title']), links))
    if not out:
        return ''
    return ('<section class="tint"><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2></div>%s</div></section>'
            % (e(PROC_INDEX[lang]), out))


def build_services(lang, city):
    """Все услуги города и полный прайс одной страницей."""
    st = studios[city]
    h = HERO[lang]; sec = SECTIONS[lang]; sp = SERVICES_PAGE[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    u_faq = pick(ui['faq'], lang)

    cards = ''
    flat = []
    for k, s in services.items():
        if city not in s['cities']:
            continue
        c = s['card'].get(lang)
        if not c:
            continue
        if not s['page'].get(lang):
            flat.append(c.get('title', ''))
            continue
        svc_price = group_from(SERVICE_GROUP.get(city, {}).get(k, ''), city, lang)
        img = s['image'] or ''
        imgtag = ('<img src="/assets/%s" alt="%s" loading="lazy" width="520" height="390">'
                  % (e(img.split('/')[-1]), e(c['title']))) if img else ''
        cards += f"""
      <article class="svc-card">{imgtag}
        <div class="svc-body">
          <h3>{e(c['title'])}</h3>
          <p>{e(c['desc'])}</p>
          <div class="svc-foot">
            <span class="svc-price">{e(svc_price or '')}</span>
            <a class="btn btn-sm btn-ghost" href="/{lang}/{city}/{k}/">{e(MORE_LABEL[lang])}</a>
          </div>
        </div>
      </article>"""
    more = ''.join('<span class="more-flat">%s</span>' % e(t) for t in flat)

    blocks = price_slides(lang, city)

    faqs = ''.join('<details><summary>%s</summary><div class="ans">%s</div></details>'
                   % (e(f['q']), e(f['a'])) for f in u_faq.get('faq', []))

    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(nav_label('services', lang))} · {e(cityname)}</div>
  <h1>{e(sp['h1'])}</h1>
  <p class="lead">{e(sp['lead'])}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
    <span class="free">{e(h['free'])}</span>
  </div>
</div></section>

<section class="alt"><div class="wrap">
  <div class="sec-head"><h2>{e(sec['services'])}</h2></div>
  <div class="svc">{cards}</div>
  {'<div class="more-list">' + more + '</div>' if more else ''}
</div></section>

<section id="prices" class="tint"><div class="wrap">
  <div class="sec-head"><h2>{e(sec['allPrices'])}</h2><p>{e(sec['pricesNote'])}</p></div>
  {blocks}
</div></section>

{procedures_index(lang, city)}
{service_blocks(lang, city)}
{'<section class="alt"><div class="wrap"><div class="sec-head"><h2>' + e(u_faq.get('title','')) + '</h2></div><div class="faq">' + faqs + '</div></div></section>' if faqs else ''}
"""
    title = '%s — %s, Hi Sisters Clinic' % (sp['h1'], cityname)
    sch = (jld(biz_schema(lang, city)) + faq_schema(u_faq.get('faq', []))
           + crumbs(lang, city, [(sp['h1'], REL['services'])]))
    return doc(lang, city, REL['services'], 'services', title, sp['lead'], main, schema=sch)


# ──────────────────────────────── косметика ────────────────────────────────
COSM_NOTE_ES = {
 'ru': 'В студии в Валенсии средства подбираем на консультации. Полка с косметикой для дома — в пражской клинике.',
 'uk': 'У студії у Валенсії засоби добираємо на консультації. Полиця з косметикою для дому — у празькій клініці.',
 'cs': 'Ve studiu ve Valencii přípravky vybíráme na konzultaci. Police s domácí kosmetikou je v pražské klinice.',
 'en': 'At the Valencia studio we choose products during the consultation. The home-care shelf is at the Prague clinic.',
 'es': 'En el estudio de Valencia elegimos los productos durante la consulta. La estantería de cosmética para casa está en la clínica de Praga.',
}


SHOP_CATS = ['hair-loss', 'hair-wash', 'hair-care', 'face', 'body', 'intimate']
SHOP_CAT_NAME = {
 'ru': {'hair-loss':'Против выпадения волос','hair-wash':'Шампуни и очищение',
        'hair-care':'Уход за волосами','face':'Уход за лицом','body':'Уход за телом',
        'intimate':'Интимный уход'},
 'uk': {'hair-loss':'Проти випадіння волосся','hair-wash':'Шампуні та очищення',
        'hair-care':'Догляд за волоссям','face':'Догляд за обличчям','body':'Догляд за тілом',
        'intimate':'Інтимний догляд'},
 'cs': {'hair-loss':'Proti vypadávání vlasů','hair-wash':'Šampony a čištění',
        'hair-care':'Péče o vlasy','face':'Péče o pleť','body':'Péče o tělo',
        'intimate':'Intimní péče'},
 'en': {'hair-loss':'Against hair loss','hair-wash':'Shampoos and cleansing',
        'hair-care':'Hair care','face':'Facial care','body':'Body care',
        'intimate':'Intimate care'},
 'es': {'hair-loss':'Anticaída del cabello','hair-wash':'Champús y limpieza',
        'hair-care':'Cuidado del cabello','face':'Cuidado facial','body':'Cuidado corporal',
        'intimate':'Cuidado íntimo'},
}
SHOP_CAT_SHORT = {
 'ru': {'hair-loss':'Против выпадения','hair-wash':'Шампуни','hair-care':'Волосы',
        'face':'Лицо','body':'Тело','intimate':'Интим'},
 'uk': {'hair-loss':'Проти випадіння','hair-wash':'Шампуні','hair-care':'Волосся',
        'face':'Обличчя','body':'Тіло','intimate':'Інтим'},
 'cs': {'hair-loss':'Proti vypadávání','hair-wash':'Šampony','hair-care':'Vlasy',
        'face':'Pleť','body':'Tělo','intimate':'Intim'},
 'en': {'hair-loss':'Hair loss','hair-wash':'Shampoos','hair-care':'Hair',
        'face':'Face','body':'Body','intimate':'Intimate'},
 'es': {'hair-loss':'Anticaída','hair-wash':'Champús','hair-care':'Cabello',
        'face':'Rostro','body':'Cuerpo','intimate':'Íntimo'},
}

CAT_SHORT = {
 'ru': {'loss':'Против выпадения','scalp':'Шампуни','care':'Уход','body':'Тело'},
 'uk': {'loss':'Проти випадіння','scalp':'Шампуні','care':'Догляд','body':'Тіло'},
 'cs': {'loss':'Proti vypadávání','scalp':'Šampony','care':'Péče','body':'Tělo'},
 'en': {'loss':'Hair loss','scalp':'Shampoos','care':'Care','body':'Body'},
 'es': {'loss':'Anticaída','scalp':'Champús','care':'Cuidado','body':'Cuerpo'},
}

SHOP_UI = {
 'ru': {'title':'Каталог','brand':'Бренд','cat':'Назначение','all':'Все','sort':'Сортировка',
        'def':'По подбору','asc':'Сначала дешевле','desc':'Сначала дороже',
        'count':'Товаров: ','empty':'По этим фильтрам ничего нет — снимите один из них.',
        'body':'Уход за телом'},
 'uk': {'title':'Каталог','brand':'Бренд','cat':'Призначення','all':'Усі','sort':'Сортування',
        'def':'За добором','asc':'Спочатку дешевші','desc':'Спочатку дорожчі',
        'count':'Товарів: ','empty':'За цими фільтрами нічого немає — зніміть один із них.',
        'body':'Догляд за тілом'},
 'cs': {'title':'Katalog','brand':'Značka','cat':'Určení','all':'Vše','sort':'Řazení',
        'def':'Dle výběru','asc':'Od nejlevnějšího','desc':'Od nejdražšího',
        'count':'Produktů: ','empty':'S těmito filtry nic nenajdeme — jeden z nich zrušte.',
        'body':'Péče o tělo'},
 'en': {'title':'Catalogue','brand':'Brand','cat':'Purpose','all':'All','sort':'Sort',
        'def':'Recommended','asc':'Price, low to high','desc':'Price, high to low',
        'count':'Products: ','empty':'Nothing matches these filters — clear one of them.',
        'body':'Body care'},
 'es': {'title':'Catálogo','brand':'Marca','cat':'Para qué','all':'Todos','sort':'Orden',
        'def':'Recomendado','asc':'Precio, de menor a mayor','desc':'Precio, de mayor a menor',
        'count':'Productos: ','empty':'Nada coincide con estos filtros: quita uno.',
        'body':'Cuidado corporal'},
}

NAV_JS = """(function(){
  var cars=[].slice.call(document.querySelectorAll('[data-car]'));
  cars.forEach(function(car){
    var track=car.querySelector('.rc-track');
    var prev=car.querySelector('.rc-prev');
    var next=car.querySelector('.rc-next');
    if(!track||!prev||!next) return;
    function step(){
      var card=track.firstElementChild;
      return card?card.getBoundingClientRect().width+16:320;
    }
    function sync(){
      prev.disabled=track.scrollLeft<=2;
      next.disabled=track.scrollLeft+track.clientWidth>=track.scrollWidth-2;
    }
    prev.addEventListener('click',function(){track.scrollLeft-=step()*2;});
    next.addEventListener('click',function(){track.scrollLeft+=step()*2;});
    track.addEventListener('scroll',sync,{passive:true});
    window.addEventListener('resize',sync);
    sync();
  });
})();
(function(){
  var subs=[].slice.call(document.querySelectorAll('.has-sub'));
  subs.forEach(function(el){
    var btn=el.querySelector('.nav-x');
    if(!btn) return;
    btn.addEventListener('click',function(ev){
      ev.preventDefault();
      var open=el.classList.toggle('is-open');
      btn.setAttribute('aria-expanded',open?'true':'false');
    });
  });
  document.addEventListener('click',function(ev){
    subs.forEach(function(el){
      if(!el.contains(ev.target)) el.classList.remove('is-open');
    });
  });
})();
(function(){
  /* Фоновое видео блока: подгружаем и запускаем, когда блок подъезжает к экрану. */
  var vs=[].slice.call(document.querySelectorAll('video[data-vband]'));
  if(!vs.length) return;
  var mq=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)');
  var conn=navigator.connection||navigator.webkitConnection;
  if((mq&&mq.matches)||(conn&&conn.saveData)) return;
  function start(v){
    if(v.dataset.on) return;
    v.dataset.on='1';
    var s=document.createElement('source');
    s.src=v.dataset.vband; s.type='video/mp4';
    v.appendChild(s); v.load();
    var p=v.play();
    if(p&&p.catch) p.catch(function(){});
  }
  if(!('IntersectionObserver' in window)){ vs.forEach(start); return; }
  var io=new IntersectionObserver(function(es){
    es.forEach(function(en){
      if(!en.isIntersecting) return;
      start(en.target); io.unobserve(en.target);
    });
  },{rootMargin:'300px 0px'});
  vs.forEach(function(v){ io.observe(v); });
})();
(function(){
  /* схему крутим, пока она на экране, и ставим на паузу, когда ушла */
  var as=[].slice.call(document.querySelectorAll('[data-anim]'));
  if(!as.length) return;
  function on(el){ el.classList.add('is-on'); el.classList.remove('is-idle'); }
  if(!('IntersectionObserver' in window)){ as.forEach(on); return; }
  var ao=new IntersectionObserver(function(es){
    es.forEach(function(en){
      if(en.intersectionRatio>=.3){ on(en.target); }
      else if(!en.isIntersecting){ en.target.classList.add('is-idle'); }
    });
  },{threshold:[0,.3]});
  as.forEach(function(el){ ao.observe(el); });
})();
(function(){
  /* ссылка из прайса ведёт к процедуре: раскрываем её и подводим к экрану */
  function openTarget(){
    var h=location.hash; if(!h||h.length<2) return;
    var el=null;
    try{ el=document.querySelector(h); }catch(e){ return; }
    if(!el) return;
    if(el.tagName==='DETAILS'){ el.open=true; }
    setTimeout(function(){ el.scrollIntoView({block:'start'}); },0);
  }
  addEventListener('hashchange',openTarget);
  addEventListener('load',openTarget);
  document.addEventListener('click',function(ev){
    var a=ev.target.closest('a[href^="#"]'); if(!a) return;
    var id=a.getAttribute('href'); if(id.length<2) return;
    var el=null;
    try{ el=document.querySelector(id); }catch(e){ return; }
    if(el&&el.tagName==='DETAILS'){ el.open=true; }
  });
  openTarget();
})();
(function(){
  var w=document.querySelector('[data-hlp]'); if(!w) return;
  var box=w.querySelector('.hlp-box'), btn=w.querySelector('[data-hlp-open]');
  var log=w.querySelector('[data-hlp-log]'), form=w.querySelector('[data-hlp-form]');
  var inp=w.querySelector('[data-hlp-input]'), chips=w.querySelector('[data-hlp-chips]');
  var more=w.querySelector('[data-hlp-more]');
  var ev=(typeof gtag==='function')?gtag:function(){};
  var db=null, loading=false;

  function stem(x){ return x.length>5?x.slice(0,x.length-2):x; }
  var STOP={};
  function toks(x){
    return (x||'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').split(' ')
      .filter(function(t){return t.length>2 && !STOP[t];}).map(stem);
  }
  function say(who,html){
    var d=document.createElement('div'); d.className='hlp-m hlp-'+who; d.innerHTML=html;
    log.appendChild(d); log.scrollTop=log.scrollHeight; return d;
  }
  function esc(t){ var d=document.createElement('div'); d.textContent=t; return d.innerHTML; }

  var RED=[], CRS=[];
  function answer(q){
    var low=' '+q.toLowerCase()+' ';
    if(RED.some(function(r){return low.indexOf(r)>-1;})){
      say('bot', esc(db.ui.none));
      ev('event','helper_medical',{q:q.slice(0,80),lang:document.documentElement.lang});
      return;
    }
    var qt=toks(q); if(!qt.length){ return; }
    var uniq=qt.filter(function(t,n){return qt.indexOf(t)===n;});
    var need=uniq.length>1?2:1, rows=[], cnt={};
    /* курс обучения стоит 62 500 Kč — такой ответ на «сколько стоит эпиляция»
       отпугнёт клиента, поэтому обучение отвечает только на вопрос об обучении */
    var wantC=CRS.some(function(w){
      return uniq.some(function(t){return w.indexOf(t)===0||t.indexOf(w)===0;});
    });
    db.items.forEach(function(it){
      if(it.g==='course'&&!wantC) return;
      var sc=0, hit=0, got=[];
      uniq.forEach(function(t){
        var p=function(x){return x.indexOf(t)===0||t.indexOf(x)===0;};
        if(it._t.some(p)){ sc+=3; hit++; got.push(t); }
        else if(it._k.some(p)){ sc+=1; hit++; got.push(t); }
      });
      if(hit){ rows.push({s:sc,h:hit,g:got,it:it}); got.forEach(function(t){ cnt[t] = (cnt[t]||0)+1; }); }
    });
    /* редкое слово, встретившееся ровно в одной карточке, считаем за попадание */
    var best=rows.filter(function(r){
      return r.h>=need || r.g.some(function(t){return cnt[t]===1;});
    }).map(function(r){return [r.s + r.h*2, r.it];});
    best.sort(function(a,b){return b[0]-a[0];});
    /* второй ответ показываем, только если он так же уместен, как первый */
    var top=best.slice(0,1).concat(best.slice(1,2).filter(function(x){return x[0]>=best[0][0];}));
    if(!best.length) top=[];
    if(!top.length){
      say('bot', esc(db.ui.none));
      ev('event','helper_miss',{q:q.slice(0,80),lang:document.documentElement.lang});
      return;
    }
    top.forEach(function(x){
      var it=x[1];
      say('bot', esc(it.a) + (it.u?(' <a href="'+it.u+'">'+esc(db.ui.more)+'</a>'):''));
    });
    ev('event','helper_answer',{q:q.slice(0,80),lang:document.documentElement.lang});
  }

  function ask(q){
    say('you', esc(q));
    if(more&&more.hidden) more.hidden=false;
    if(!db){ say('bot','…'); return; }
    answer(q);
  }

  function load(){
    if(db||loading) return; loading=true;
    fetch(w.dataset.bot).then(function(r){return r.json();}).then(function(j){
      (j.ui.stop||'').split(' ').forEach(function(t){ if(t) STOP[t]=1; });
      RED=(j.ui.red||'').split(' ').filter(Boolean);
      CRS=toks(j.ui.course||'');
      j.items.forEach(function(it){ it._t=toks(it.t); it._k=toks(it.k); });
      db=j; loading=false;
      if(!log.children.length) say('bot', esc(j.ui.hi));
    }).catch(function(){ loading=false; });
  }

  function open(how){
    if(!box.hidden) return;
    box.hidden=false; w.classList.add('is-open'); btn.setAttribute('aria-expanded','true');
    load();
    ev('event','helper_open',{how:how,lang:document.documentElement.lang});
  }
  function close(){
    box.hidden=true; w.classList.remove('is-open'); btn.setAttribute('aria-expanded','false');
    try{sessionStorage.setItem('hs-hlp','off');}catch(e){}
  }
  btn.addEventListener('click',function(){open('button');});
  w.querySelector('[data-hlp-close]').addEventListener('click',close);
  addEventListener('keydown',function(e){ if(e.key==='Escape'&&!box.hidden) close(); });
  form.addEventListener('submit',function(e){
    e.preventDefault(); var q=inp.value.trim(); if(!q) return; inp.value=''; ask(q);
  });
  function chipClick(e){
    var c=e.target.closest('[data-hlp-chip]'); if(!c) return;
    ask(c.getAttribute('data-q')||c.textContent);
  }
  chips.addEventListener('click',chipClick);
  if(more) more.addEventListener('click',chipClick);
  w.querySelectorAll('[data-hlp-act]').forEach(function(a){
    a.addEventListener('click',function(){
      ev('event','helper_click',{choice:a.dataset.hlpAct,lang:document.documentElement.lang});
      try{sessionStorage.setItem('hs-hlp','off');}catch(e){}
    });
  });
  var off=false; try{off=sessionStorage.getItem('hs-hlp')==='off';}catch(e){}
  /* на подборе пакета окошко закрыло бы левую колонку подписей — там только по кнопке */
  if(document.getElementById('pk')) off=true;
  if(!off) setTimeout(function(){ open('auto'); }, 25000);
})();
(function(){
  /* Карточка сертификата наклоняется за курсором, как на планшете: перспектива
     задана на обёртке, поворот — на карточке. На телефоне — пока палец на ней. */
  var lie=document.querySelector('[data-gift-tilt]'); if(!lie) return;
  var card=lie.querySelector('.gift-card'); if(!card) return;
  if(matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var raf=0, active=false;
  function set(x,y){
    card.style.setProperty('--ry',((x-.5)*14).toFixed(2)+'deg');
    card.style.setProperty('--rx',((.5-y)*11).toFixed(2)+'deg');
    card.style.setProperty('--mx',((x-.5)*100).toFixed(1)+'%');
    card.style.setProperty('--my',((y-.5)*100).toFixed(1)+'%');
  }
  function move(e){
    var r=card.getBoundingClientRect();
    var x=Math.min(1,Math.max(0,(e.clientX-r.left)/r.width));
    var y=Math.min(1,Math.max(0,(e.clientY-r.top)/r.height));
    cancelAnimationFrame(raf); raf=requestAnimationFrame(function(){set(x,y);});
  }
  function off(){ active=false; card.classList.remove('is-live');
    cancelAnimationFrame(raf); set(.5,.5); }
  card.addEventListener('pointerdown',function(e){
    active=true; card.classList.add('is-live'); move(e); });
  card.addEventListener('pointermove',function(e){
    if(active||e.pointerType==='mouse'){ card.classList.add('is-live'); move(e); } });
  ['pointerup','pointercancel','pointerleave'].forEach(function(n){
    card.addEventListener(n,off); });
  /* перелив по золоту — один раз, когда карточку увидели */
  var gl=card.querySelector('.gift-card-glint');
  if(gl&&gl.animate&&window.IntersectionObserver){
    var seen=new IntersectionObserver(function(es){
      if(!es.some(function(x){return x.isIntersecting;})) return;
      seen.disconnect();
      gl.animate([{transform:'translateX(-130%) skewX(-18deg)',opacity:0},
                  {opacity:1,offset:.2},{opacity:1,offset:.7},
                  {transform:'translateX(330%) skewX(-18deg)',opacity:0}],
                 {duration:1500,delay:420,easing:'cubic-bezier(.4,.1,.5,1)'});
    },{threshold:.4});
    seen.observe(card);
  }
})();
(function(){
  var b=document.querySelector('[data-gotop]'); if(!b) return;
  var fly=document.querySelector('[data-flycta]');
  var shown=false;
  function sync(){
    var need=(window.pageYOffset||document.documentElement.scrollTop)>600;
    if(need!==shown){ shown=need; b.classList.toggle('is-on',need);
                      if(fly) fly.classList.toggle('is-on',need); }
  }
  addEventListener('scroll',sync,{passive:true});
  b.addEventListener('click',function(){
    var soft=!window.matchMedia||!window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo(soft?{top:0,behavior:'smooth'}:{top:0});
  });
  sync();
})();
"""

SHOP_JS = """
(function(){
  var grid=document.getElementById('shop-grid'); if(!grid) return;
  var cards=[].slice.call(grid.children);
  var nEl=document.getElementById('shop-n');
  var empty=document.getElementById('shop-empty');
  var sel=document.getElementById('shop-sort');
  var f={brand:'',cat:'',stock:'',top:'',q:[]};
  cards.forEach(function(c){
    var a=c.querySelector('.prod-order'); if(!a) return;
    if(!a.dataset.base) a.dataset.base=a.getAttribute('href');
    var tpl=grid.dataset[c.dataset.stock==='pre'?'msgpre':'msg']||'{p}';
    a.href=a.dataset.base+'?text='+encodeURIComponent(tpl.replace('{p}',a.dataset.p));
  });
  var more=document.getElementById('shop-more'), rowsEl=document.getElementById('shop-rows');
  if(more&&rowsEl){ more.addEventListener('click',function(){
    var open=rowsEl.classList.toggle('is-open');
    more.setAttribute('aria-expanded',open?'true':'false');
    more.classList.toggle('is-on',open); }); }
  var q=document.getElementById('shop-q');
  function stem(w){ return w.length>5?w.slice(0,w.length-2):(w.length>3?w.slice(0,w.length-1):w); }
  function terms(v){
    return v.toLowerCase().replace(/[^0-9a-zа-яёіїєáčďéěíňóřšťúůýžäöüñ]+/g,' ')
            .split(' ').filter(function(w){return w.length>1;}).map(stem);
  }
  if(q){ var t; q.addEventListener('input',function(){
    clearTimeout(t); t=setTimeout(function(){ f.q=terms(q.value); apply(); },150); }); }
  function apply(){
    var n=0;
    cards.forEach(function(c){
      var ok=(!f.brand||c.dataset.brand===f.brand)&&(!f.cat||c.dataset.cat===f.cat)
             &&(!f.stock||(c.dataset.stocks||c.dataset.stock||'').split(' ').indexOf(f.stock)>=0)&&(!f.top||c.dataset.top==='1')
             &&(!f.q||!f.q.length||f.q.every(function(w){
                 return (c.querySelector('.prod-pic').dataset.q||'').indexOf(w)>=0; }));
      c.hidden=!ok; if(ok) n++;
    });
    if(nEl) nEl.textContent=n;
    if(empty) empty.hidden=n>0;
  }
  function sort(){
    var v=sel?sel.value:'def';
    var a=cards.slice();
    if(v==='asc') a.sort(function(x,y){return x.dataset.price-y.dataset.price;});
    else if(v==='desc') a.sort(function(x,y){return y.dataset.price-x.dataset.price;});
    else a.sort(function(x,y){return x.dataset.ord-y.dataset.ord;});
    a.forEach(function(c){grid.appendChild(c);});
  }
  [].forEach.call(document.querySelectorAll('.chips'),function(box){
    box.addEventListener('click',function(ev){
      var b=ev.target.closest('.chip'); if(!b) return;
      [].forEach.call(box.children,function(x){x.classList.remove('is-on');});
      b.classList.add('is-on');
      f[box.dataset.f]=b.dataset.v||'';
      apply();
    });
  });
  if(sel) sel.addEventListener('change',sort);
  apply();
})();
"""


def shop_block(lang, city, cur):
    """Каталог с фильтрами по бренду и назначению и сортировкой по цене."""
    u = SHOP_UI[lang]
    cu = cosm['ui'][lang]
    cat_name = dict(cu['cats'])
    cat_name['body'] = u['body']
    short = dict(CAT_SHORT[lang])

    if city == 'prague':
        order = {c: n for n, c in enumerate(SHOP_CATS)}
        items = sorted(shop_items, key=lambda it: (0 if it.get('top') else 1,
                                                   -(it.get('top') or 0),
                                                   order.get(it['cat'], 9), it['brand'],
                                                   it['price']))
        cat_name = dict(SHOP_CAT_NAME[lang])
        short = dict(SHOP_CAT_SHORT[lang])
    else:
        items = [dict(p, cat='body') for p in cosm['body'].get(city, [])]
        cat_name['body'] = SHOP_CAT_NAME[lang]['body']
        short = dict(CAT_SHORT[lang])
        short['body'] = SHOP_CAT_SHORT[lang]['body']
    if not items:
        return ''

    brands, cats = [], []
    for it in items:
        b = it.get('brand')
        if b and b not in brands:
            brands.append(b)
        if it['cat'] not in cats:
            cats.append(it['cat'])

    def chips(key, vals, label):
        if len(vals) < 2:
            return ''
        bs = '<button class="chip is-on" type="button" data-v="">%s</button>' % e(u['all'])
        bs += ''.join('<button class="chip" type="button" data-v="%s">%s</button>' % (e(v), e(t))
                      for v, t in vals)
        return ('<div class="shop-row"><span class="shop-lbl">%s</span>'
                '<div class="chips" data-f="%s">%s</div></div>' % (e(label), key, bs))

    su = STOCK_UI[lang]
    stocks = [k for k in ('in', 'pre') if any(it.get('stock') == k for it in items)]
    bar = ('<div class="shop-row shop-find"><input type="search" id="shop-q" '
           'placeholder="%s" autocomplete="off" aria-label="%s">'
           '<button class="chip shop-toggle" type="button" id="shop-more" '
           'aria-expanded="false" aria-controls="shop-rows">%s</button></div>'
           % (e(SHOP_SEARCH[lang]), e(SHOP_SEARCH[lang]), e(SHOP_FILTERS[lang])))
    rows = chips('brand', [(b, b) for b in brands], u['brand'])
    rows += chips('cat', [(c, cat_name.get(c, c)) for c in cats], u['cat'])
    rows += chips('stock', [(k, su['in'] if k == 'in' else su['pre']) for k in stocks], su['label'])
    if any(it.get('top') for it in items):
        tf = TOP_FILTER[lang]
        rows += ('<div class="shop-row"><span class="shop-lbl">%s</span>'
                '<div class="chips" data-f="top">'
                '<button class="chip is-on" type="button" data-v="">%s</button>'
                '<button class="chip" type="button" data-v="1">%s</button></div></div>'
                % (e(tf[0]), e(u['all']), e(tf[1])))
    rows += ('<div class="shop-row"><label class="shop-lbl" for="shop-sort">%s</label>'
            '<select class="shop-sort" id="shop-sort">'
            '<option value="def">%s</option><option value="asc">%s</option>'
            '<option value="desc">%s</option></select></div>'
            % (e(u['sort']), e(u['def']), e(u['asc']), e(u['desc'])))
    bar += '<div class="shop-rows" id="shop-rows">%s</div>' % rows

    groups = vol_groups(items, city)
    cards = ''.join(prod_card(head, lang, city, cur, n, short.get(head['cat'], ''), vs)
                    for n, (head, vs) in enumerate(groups))
    if len(brands) > 2 and city == 'prague':
        links = ', '.join('<a href="/%s/%s/%s%s/">%s</a>'
                          % (lang, city, REL['cosmetics'], brand_slug(b), e(b))
                          for b in sorted(brands, key=lambda x: x.lower()))
        brands_line = '<p class="shop-brands">%s: %s.</p>' % (e(SHOP_BRANDS_LEAD[lang]), links)
    elif len(brands) > 2:
        brands_line = ('<p class="shop-brands">%s: %s.</p>'
                       % (e(SHOP_BRANDS_LEAD[lang]),
                          e(', '.join(sorted(brands, key=lambda x: x.lower())))))
    else:
        brands_line = ''
    return ("""
<section class="rose" id="catalog"><div class="wrap">
  <div class="sec-head"><h2>%s</h2>%s</div>
  <div class="shop-bar">%s</div>
  <div class="shop-count">%s<span id="shop-n">%d</span></div>
  <div class="prods" id="shop-grid" data-msg="%s" data-msgpre="%s">%s</div>
  <p class="shop-empty" id="shop-empty" hidden>%s</p>
</div></section>
<script>%s</script>""" % (e(u['title']), brands_line, bar, e(u['count']), len(groups),
                          e(ORDER_UI[lang]['msg']), e(STOCK_UI[lang]['msgPre']), cards,
                          e(u['empty']), SHOP_JS))


SHOP_FILTERS = {"ru": "Фильтры", "uk": "Фільтри", "cs": "Filtry", "en": "Filters", "es": "Filtros"}

SHOP_SEARCH = {
  "ru": "Поиск по названию или бренду",
  "uk": "Пошук за назвою або брендом",
  "cs": "Hledat podle názvu nebo značky",
  "en": "Search by name or brand",
  "es": "Buscar por nombre o marca"
 }

BRAND_UI = {
  "ru": {
   "buy": "купить в Праге",
   "all": "Весь каталог",
   "items": "Средств в каталоге",
   "lead": "Профессиональная косметика %s, с которой мы работаем в клинике. Подбираем после консультации, привозим под заказ."
  },
  "uk": {
   "buy": "купити в Празі",
   "all": "Увесь каталог",
   "items": "Засобів у каталозі",
   "lead": "Професійна косметика %s, з якою ми працюємо в клініці. Добираємо після консультації, привозимо під замовлення."
  },
  "cs": {
   "buy": "koupit v Praze",
   "all": "Celý katalog",
   "items": "Přípravků v katalogu",
   "lead": "Profesionální kosmetika %s, se kterou pracujeme na klinice. Vybíráme po konzultaci, vozíme na objednávku."
  },
  "en": {
   "buy": "buy in Prague",
   "all": "Full catalogue",
   "items": "Products in the catalogue",
   "lead": "Professional %s skincare we work with at the clinic. Chosen after a consultation, brought in to order."
  },
  "es": {
   "buy": "comprar en Praga",
   "all": "Catálogo completo",
   "items": "Productos en el catálogo",
   "lead": "Cosmética profesional %s con la que trabajamos en la clínica. La elegimos tras una consulta y la traemos bajo pedido."
  }
 }

SHOP_BRANDS_LEAD = {"ru": "Бренды в каталоге", "uk": "Бренди в каталозі", "cs": "Značky v katalogu", "en": "Brands in the catalogue", "es": "Marcas del catálogo"}

STOCK_UI = {
 'ru': {'label': 'Наличие', 'in': 'В наличии', 'pre': 'Под заказ', 'btnPre': 'Предзаказ',
        'msgPre': 'Здравствуйте! Хочу оформить предзаказ: {p}'},
 'uk': {'label': 'Наявність', 'in': 'В наявності', 'pre': 'Під замовлення',
        'btnPre': 'Передзамовлення', 'msgPre': 'Вітаю! Хочу оформити передзамовлення: {p}'},
 'cs': {'label': 'Dostupnost', 'in': 'Skladem', 'pre': 'Na objednávku',
        'btnPre': 'Předobjednat', 'msgPre': 'Dobrý den! Chtěla bych předobjednat: {p}'},
 'en': {'label': 'Availability', 'in': 'In stock', 'pre': 'To order',
        'btnPre': 'Pre-order', 'msgPre': 'Hello! I would like to pre-order: {p}'},
 'es': {'label': 'Disponibilidad', 'in': 'En stock', 'pre': 'Bajo pedido',
        'btnPre': 'Reservar', 'msgPre': '¡Hola! Me gustaría reservar: {p}'},
}

TOP_UI = {'ru': 'Хит', 'uk': 'Хіт', 'cs': 'Hit', 'en': 'Bestseller', 'es': 'Top ventas'}
TOP_FILTER = {'ru': ('Подборка', 'Хиты продаж'), 'uk': ('Добірка', 'Хіти продажів'),
              'cs': ('Výběr', 'Nejprodávanější'), 'en': ('Picks', 'Bestsellers'),
              'es': ('Selección', 'Más vendidos')}

PRICE_ASK = {'ru': 'Цена — на консультации', 'uk': 'Ціна — на консультації',
             'cs': 'Cena — na konzultaci', 'en': 'Price on consultation',
             'es': 'Precio en la consulta'}
# То же самое для строки таблицы, где слева уже стоит слово «Цена».
PRICE_ASK_SHORT = {'ru': 'на консультации', 'uk': 'на консультації',
                   'cs': 'na konzultaci', 'en': 'on consultation',
                   'es': 'en la consulta'}

ORDER_UI = {
 'ru': {'btn': 'Заказать', 'ing': 'Состав', 'full': 'Полный состав — на упаковке.',
        'msg': 'Здравствуйте! Хочу заказать: {p}'},
 'uk': {'btn': 'Замовити', 'ing': 'Склад', 'full': 'Повний склад — на упаковці.',
        'msg': 'Вітаю! Хочу замовити: {p}'},
 'cs': {'btn': 'Objednat', 'ing': 'Složení', 'full': 'Úplné složení najdete na obalu.',
        'msg': 'Dobrý den! Chtěla bych objednat: {p}'},
 'en': {'btn': 'Order', 'ing': 'Ingredients', 'full': 'The full ingredient list is on the pack.',
        'msg': 'Hello! I would like to order: {p}'},
 'es': {'btn': 'Pedir', 'ing': 'Composición', 'full': 'La composición completa está en el envase.',
        'msg': '¡Hola! Me gustaría pedir: {p}'},
}


PROD_UI = {
 'ru': {'vol': 'Объём', 'brand': 'Бренд', 'avail': 'Наличие', 'price': 'Цена',
        'ing': 'Ключевые активы', 'more': 'Другие средства марки',
        'all': 'Все средства %s', 'terms': 'Доставка, оплата и возврат',
        'pick': 'Подобрать на консультации',
        'picklead': 'Домашний уход подбираем после осмотра кожи или волос: средство '
                    'работает в связке с процедурами, а не вместо них.'},
 'uk': {'vol': "Об'єм", 'brand': 'Бренд', 'avail': 'Наявність', 'price': 'Ціна',
        'ing': 'Ключові активи', 'more': 'Інші засоби марки',
        'all': 'Усі засоби %s', 'terms': 'Доставка, оплата та повернення',
        'pick': 'Дібрати на консультації',
        'picklead': 'Домашній догляд добираємо після огляду шкіри або волосся: засіб '
                    'працює у зв’язці з процедурами, а не замість них.'},
 'cs': {'vol': 'Objem', 'brand': 'Značka', 'avail': 'Dostupnost', 'price': 'Cena',
        'ing': 'Klíčové látky', 'more': 'Další přípravky značky',
        'all': 'Všechny přípravky %s', 'terms': 'Doprava, platba a vrácení',
        'pick': 'Vybrat na konzultaci',
        'picklead': 'Domácí péči vybíráme po prohlídce pleti nebo vlasů: přípravek '
                    'pracuje společně s ošetřením, ne místo něj.'},
 'en': {'vol': 'Size', 'brand': 'Brand', 'avail': 'Availability', 'price': 'Price',
        'ing': 'Key actives', 'more': 'More from this brand',
        'all': 'All %s products', 'terms': 'Delivery, payment and returns',
        'pick': 'Choose it at a consultation',
        'picklead': 'We choose home care after looking at the skin or hair: a product '
                    'works alongside the treatments, not instead of them.'},
 'es': {'vol': 'Tamaño', 'brand': 'Marca', 'avail': 'Disponibilidad', 'price': 'Precio',
        'ing': 'Activos clave', 'more': 'Más productos de la marca',
        'all': 'Todos los productos %s', 'terms': 'Envío, pago y devolución',
        'pick': 'Elegirlo en la consulta',
        'picklead': 'El cuidado en casa lo elegimos tras mirar la piel o el cabello: '
                    'el producto trabaja junto a los tratamientos, no en su lugar.'},
}

# Условия магазина со слов Анны 22.12.2026: отправка по Чехии, оплата по
# QR-коду или переводом по реквизитам, возврат возможен. Срока доставки и
# числа дней на возврат она не называла — их здесь нет и выдумывать их нельзя:
# это то, что клиент потом предъявит.
# Цены доставки — публичный тариф Balíkovna (balikovna.cz, проверено
# 22.12.2026): 99 Kč на выдачу, 149 Kč на адрес, до 15 кг и 50×50×50 см.
# Поэтому «от»: у Анны может быть договорная цена ниже, и тогда клиент
# заплатит меньше обещанного, а не больше.
SHOP_TERMS = {
 'ru': ['Отправляем по Чехии. Забрать можно в клинике в Праге.',
        'Доставка — от 99 Kč в пункт выдачи Balíkovna, от 149 Kč курьером '
        'на адрес. Точную сумму подтверждаем при заказе.',
        'Оплата по QR-коду или переводом по реквизитам.',
        'Возврат в течение 14 дней — подробности в условиях заказа.'],
 'uk': ['Надсилаємо по Чехії. Забрати можна в клініці в Празі.',
        'Доставка — від 99 Kč у пункт видачі Balíkovna, від 149 Kč кур’єром '
        'на адресу. Точну суму підтверджуємо при замовленні.',
        'Оплата за QR-кодом або переказом за реквізитами.',
        'Повернення протягом 14 днів — подробиці в умовах замовлення.'],
 'cs': ['Posíláme po České republice. Vyzvednout lze na klinice v Praze.',
        'Doprava — od 99 Kč na výdejní místo Balíkovna, od 149 Kč kurýrem '
        'na adresu. Přesnou částku potvrdíme při objednávce.',
        'Platba QR kódem nebo převodem na účet.',
        'Vrácení do 14 dnů — podrobnosti v obchodních podmínkách.'],
 'en': ['We ship within Czechia. You can also collect it at the Prague clinic.',
        'Delivery from 99 CZK to a Balíkovna pickup point, from 149 CZK by '
        'courier to your address. We confirm the exact amount when you order.',
        'Payment by QR code or bank transfer.',
        'Returns within 14 days — the details are in the order terms.'],
 'es': ['Enviamos dentro de Chequia. También se puede recoger en la clínica de Praga.',
        'Envío desde 99 CZK a un punto de recogida Balíkovna, desde 149 CZK '
        'por mensajero a su dirección. Confirmamos el importe exacto al pedir.',
        'Pago con código QR o transferencia bancaria.',
        'Devolución en 14 días: los detalles, en las condiciones del pedido.'],
}


def order_href(city, lang, product, pre=False):
    """Кнопка заказа ведёт в WhatsApp с уже набранным сообщением."""
    st = studios[city]
    phone = re.sub(r'[^0-9]', '', st['phone'])
    tpl = STOCK_UI[lang]['msgPre'] if pre else ORDER_UI[lang]['msg']
    text = tpl.format(p=product)
    return 'https://wa.me/%s?text=%s' % (phone, quote(text))


# ───────── запись через WhatsApp: текст подставляется сам ─────────
# Формулировки по ТЗ: сообщение зависит от языка, а на страницах услуг
# в него подставляются название процедуры и город.
WA_BOOK = {
 'ru': {'btn': 'Написать в WhatsApp', 'msg': 'Здравствуйте! Хочу записаться на процедуру.',
        'ctx': 'Здравствуйте! Хочу записаться: {p}. Город: {c}.'},
 'uk': {'btn': 'Написати у WhatsApp', 'msg': 'Добрий день! Хочу записатися на процедуру.',
        'ctx': 'Добрий день! Хочу записатися: {p}. Місто: {c}.'},
 'cs': {'btn': 'Napsat na WhatsApp', 'msg': 'Dobrý den! Chtěla bych se objednat na proceduru.',
        'ctx': 'Dobrý den! Chtěla bych se objednat: {p}. Město: {c}.'},
 'en': {'btn': 'Message on WhatsApp', 'msg': 'Hello! I would like to book a treatment.',
        'ctx': 'Hello! I would like to book: {p}. City: {c}.'},
 'es': {'btn': 'Escribir por WhatsApp', 'msg': '¡Hola! Quiero pedir una cita para un tratamiento.',
        'ctx': '¡Hola! Quiero pedir una cita: {p}. Ciudad: {c}.'},
}


def wa_book(lang, city, what=None):
    """Ссылка на WhatsApp с готовым текстом; если известна процедура — с её названием."""
    w = WA_BOOK[lang]
    cityname = studios[city]['city'].get(lang, studios[city]['city']['en'])
    text = w['ctx'].format(p=what, c=cityname) if what else w['msg']
    return 'https://wa.me/%s?text=%s' % (re.sub(r'[^0-9]', '', studios[city]['phone']), quote(text))


def wa_btn(lang, city, what=None):
    return ('<a class="btn btn-wa" href="%s" target="_blank" rel="noopener" data-wa>%s</a>'
            % (wa_book(lang, city, what), e(WA_BOOK[lang]['btn'])))


def wa_base(city):
    return 'https://wa.me/%s' % re.sub(r'[^0-9]', '', studios[city]['phone'])


def article_block(key, lang, sec_class='tint'):
    """Разъяснительный текст: заголовок, вводка и несколько подзаголовков."""
    a = (articles.get(key) or {}).get(lang) or (articles.get(key) or {}).get('ru')
    if not a:
        return ''
    body = ''.join('<article class="art-item"><h3>%s</h3><p>%s</p></article>'
                   % (e(x['h']), e(x['p'])) for x in a.get('items', []))
    return ('<section class="%s"><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2><p>%s</p></div>'
            '<div class="art-grid">%s</div>'
            '</div></section>' % (sec_class, e(a['h']), e(a.get('lead', '')), body))


def tight(html):
    """Убираем отступы разметки: на 400 карточках это сотни килобайт."""
    return re.sub(r'\n\s+', '\n', html).strip()


def _fold_latin(t):
    """á→a, č→c, ř→r, ñ→n. Кириллицу не трогаем: «й» разложилось бы в «и»."""
    out = []
    for ch in t:
        d = unicodedata.normalize('NFKD', ch)
        if len(d) > 1 and 'a' <= d[0].lower() <= 'z':
            out.append(d[0])
        else:
            out.append(ch)
    return ''.join(out)


def search_key(*parts):
    """Строка для поиска: без знаков препинания, чтобы «шампунь против перхоти» находился.

    Рядом кладём написание без диакритики: чешское «šampon» ищут и как «sampon».
    """
    t = ' '.join(x for x in parts if x).lower()
    t = re.sub(r'\s+', ' ', re.sub(r'[^0-9a-zа-яёіїєáčďéěíňóřšťúůýžäöüñ]+', ' ', t)).strip()
    extra = [w for w in dict.fromkeys(t.split()) if _fold_latin(w) != w]
    return (t + ' ' + ' '.join(_fold_latin(w) for w in extra)).strip() if extra else t


def prod_name(p, lang):
    """В СРМ часть названий записана по-русски — на других языках подменяем.

    Знаки ™ и ® из прайса убираем: в заголовке страницы и в выдаче Google они
    читаются как мусор, а на принадлежность марки не влияют.
    """
    row = shop_names.get(p['name'])
    nm = (row or {}).get(lang) or p['name']
    return re.sub(r'\s*[™®]', '', nm).strip()


def prod_vol(vol, lang):
    for a, b in (VOL_UNITS.get(lang) or {}).items():
        if vol.endswith(a):
            return vol[:-len(a)] + b
    return vol


def prod_full(brand, name):
    """Полное название товара: бренд + имя, но без удвоения.

    В каталоге часть позиций уже названа вместе с маркой («DMK Acu Klenz»),
    поэтому слепое склеивание давало «DMK DMK Acu Klenz» — и в alt картинки,
    и в разметке товара, и в тексте заказа, который уходит в WhatsApp.
    """
    name = (name or '').strip()
    brand = (brand or '').strip()
    if not brand:
        return name
    if name.lower().startswith(brand.lower()):
        return name
    # Производитель называет линейки по второй половине марки: «Marini Luminate
    # Face Lotion» от Jan Marini. Слепое склеивание давало «Jan Marini Marini
    # Luminate» — приставляем только недостающее начало марки.
    head = brand.split()
    if len(head) > 1 and re.match(r'(?i)%s\b' % re.escape(head[-1]), name):
        return (' '.join(head[:-1]) + ' ' + name).strip()
    return (brand + ' ' + name).strip()


def prod_title(brand, name):
    """Заголовок карточки: марка уже напечатана чипом над названием,
    поэтому «Orising Orising Luce Illuminante» на экране не нужно —
    в заголовке оставляем только само название."""
    name = (name or '').strip()
    brand = (brand or '').strip()
    if not brand or not name.lower().startswith(brand.lower()):
        return name
    tail = name[len(brand):]
    if tail[:1].isalnum():       # «ORISINGLUCE» — отдельное слово линейки, не марка
        return name
    rest = tail.lstrip(' -–—·:')
    return rest if len(rest) >= 3 else name


def prod_for(title, desc):
    """Назначение под названием: «Body Lotion» + «Lotion — увлажнение тела» читается
    как «Lotion Lotion». Если описание начинается тем же словом, которым кончается
    название, это слово убираем — остаётся «Увлажнение тела»."""
    m = re.match(r'^(\S+)\s+[—–-]\s+(.+)$', (desc or '').strip())
    if not m:
        return desc
    first, rest = m.group(1), m.group(2)
    words = (title or '').split()
    if not words or first.strip('.,').lower() != words[-1].strip('.,').lower():
        return desc
    return rest[:1].upper() + rest[1:]


def vol_groups(items, city):
    """Один товар — одна карточка. Раньше три объёма шампуня стояли тремя
    плитками подряд, и человек листал одно и то же вместо выбора.

    Внутри группы объёмы идут по возрастанию, а открываем карточку на том,
    который лежит на полке и стоит дешевле: его можно забрать сегодня."""
    groups, seen = [], {}
    for it in items:
        k = ((it.get('brand') or '').lower(),
             re.sub(r'\s+', ' ', (it.get('name') or '').strip().lower())
             ) if city == 'prague' else len(groups)
        if k in seen:
            groups[seen[k]].append(it)
        else:
            seen[k] = len(groups)
            groups.append([it])
    out = []
    for vs in groups:
        vs = sorted(vs, key=lambda v: (vol_num(v.get('volume') or '') or 0, v.get('price') or 0))
        on = [v for v in vs if v.get('stock') == 'in' and v.get('price')] or vs
        out.append((min(on, key=lambda v: v.get('price') or 0), vs))
    return out


VOL_MORE = {'ru': 'Другие объёмы', 'uk': "Інші об'єми", 'cs': 'Další objemy',
            'en': 'Other sizes', 'es': 'Otros tamaños'}

VOL_PICK = {'ru': 'Объём', 'uk': "Об'єм", 'cs': 'Objem', 'en': 'Size', 'es': 'Tamaño'}


def vol_btns(vs, lang, city, cur, cur_i):
    """Переключатель объёма: одно средство — одна карточка, а не три.

    Все данные другого объёма лежат прямо на кнопке, поэтому переключение
    ничего не грузит: меняются цена, фото, ссылка и кнопка заказа."""
    su = STOCK_UI[lang]
    out = ''
    for i, v in enumerate(vs):
        vol = prod_vol(v.get('volume', '') or '', lang)
        hidden = v.get('priceHidden') or not v.get('price')
        out += ('<button type="button" class="vol%s" data-i="%d" data-v="%s" data-p="%s"'
                ' data-pt="%s" data-un="%s" data-u="%s" data-img="%s" data-id="%s"'
                ' data-t="%s" data-st="%s" data-sl="%s">%s</button>'
                % (' is-on' if i == cur_i else '', i, e(vol),
                   '' if hidden else e(int(v['price'])),
                   e(PRICE_ASK[lang]) if hidden else e('%s %s' % (nbsp_num(str(v['price'])), cur)),
                   '' if hidden else e(unit_price(v['price'], v.get('volume') or '', lang, cur)),
                   e('/%s/%s/%s' % (lang, city, prod_rel(v))) if prod_has_page(v) else '',
                   e(v.get('img') or ''), e(cart_id(v)),
                   e(prod_full(v.get('brand', ''), prod_name(v, lang))),
                   e(v.get('stock') or ''),
                   e(su['pre'] if v.get('stock') == 'pre' else su['in']),
                   e(vol or '—')))
    return ('<div class="prod-vols" role="group" aria-label="%s">%s</div>'
            % (e(VOL_PICK[lang]), out))


def prod_card(p, lang, city, cur, ord_=0, cat_label='', variants=None):
    """Фото, назначение, цена и кнопка заказа — всё в одной карточке.

    Состав здесь больше не раскрываем: он есть на странице товара, а в
    каталоге 419 полных составов весили 110 КБ — на телефоне это ощутимо."""
    u = ORDER_UI[lang]
    brand = p.get('brand', '')
    name = prod_name(p, lang)
    full = prod_full(brand, name)
    vol = prod_vol(p.get('volume', '') or '', lang)
    img = p.get('img')
    pic = ('<img src="/assets/shop/%s" alt="%s" loading="lazy" width="520" height="390">'
           % (e(img), e(full))) if img else ('<span class="prod-ph">%s</span>' % e(name[:2].upper()))
    desc = (p.get('desc') or {}).get(lang) or (p.get('desc') or {}).get('ru', '')
    ing = (p.get('ing') or {}).get(lang) or (p.get('ing') or {}).get('ru', '')
    # для поиска хватает начала состава: активные стоят в нём первыми,
    # а целиком 419 составов добавляли к странице почти 100 КБ
    ing_q = ing[:140]
    label = full + ((', ' + vol) if vol else '')
    su = STOCK_UI[lang]
    stock = p.get('stock')
    pre = stock == 'pre'
    badge = ('<span class="prod-stock is-%s">%s</span>'
             % ('pre' if pre else 'in', e(su['pre'] if pre else su['in']))) if stock else ''
    if p.get('top'):
        badge += '<span class="prod-top">%s</span>' % e(TOP_UI[lang])
    btn = su['btnPre'] if pre else u['btn']
    # Название ведёт на страницу товара там, где она есть: без этого витрина
    # остаётся тупиком — и для человека, и для обхода.
    h3 = e(prod_title(brand, name))
    if prod_has_page(p):
        h3 = '<a href="/%s/%s/%s">%s</a>' % (lang, city, prod_rel(p), h3)
    vs = variants or [p]
    cur_i = next((i for i, v in enumerate(vs) if v is p), 0)
    picker = vol_btns(vs, lang, city, cur, cur_i) if len(vs) > 1 else ''
    # в поиск идут все объёмы группы, иначе «250» перестанет находить банку
    q_vol = ' '.join(prod_vol(v.get('volume', '') or '', lang) for v in vs)
    # фильтр по наличию смотрит на все объёмы: 50 мл на полке, 200 мл под заказ
    stocks = ' '.join(dict.fromkeys(v.get('stock') or '' for v in vs))
    unit = unit_price(p.get('price'), p.get('volume') or '', lang, cur) \
        if not p.get('priceHidden') else ''
    return tight(f"""
      <article class="prod" data-brand="{e(brand)}" data-cat="{e(p.get('cat',''))}"
               data-stock="{e(stock or '')}" data-stocks="{e(stocks)}"
               data-top="{'1' if p.get('top') else ''}"
               data-price="{p.get('prank') or p.get('price') or 0}" data-ord="{ord_}">
        <figure class="prod-pic" data-q="{e(search_key(brand, name, q_vol, desc, ing_q))}">{'<span class="prod-cat">' + e(cat_label) + '</span>' if cat_label else ''}{badge}{pic}</figure>
        {'<div class="brand">' + e(brand) + '</div>' if brand else ''}
        <h3>{h3}</h3>
        <p class="prod-for">{e(prod_for(prod_title(brand, name), desc))}</p>
        {picker}
        <div class="pm"><span>{e(vol)}</span>{'<b>' + e(nbsp_num(str(p['price']))) + ' ' + e(cur) + '</b>' if not p.get('priceHidden') else '<i class="pm-ask">' + e(PRICE_ASK[lang]) + '</i>'}</div>
        <div class="pm-unit">{e(unit)}</div>
        {cart_btn(p, lang, city) or
          f'<a class="btn btn-sm btn-gold prod-order" href="{wa_base(city)}" data-p="{e(label)}" target="_blank" rel="noopener">{e(btn)}</a>'}
      </article>""")


# ─────────────────────────────── корзина ───────────────────────────────
# Пока весь заказ уходил одной кнопкой в WhatsApp, человек мог взять только
# одно средство за раз: на три позиции — три переписки. Корзина собирает
# заказ целиком и отдаёт его одним сообщением.
#
# Тарифы доставки — те же, что в SHOP_TERMS: публичный прайс Balíkovna,
# поэтому «от». Самовывоз из клиники бесплатный.
# Корзина только для Праги: в Валенсии другая валюта и другая логистика.
DELIVERY = [
 {'id': 'pickup', 'price': 0,
  'name': {'ru': 'Забрать в клинике в Праге', 'uk': 'Забрати в клініці у Празі',
           'cs': 'Vyzvednout na klinice v Praze', 'en': 'Pick up at the clinic in Prague',
           'es': 'Recoger en la clínica de Praga'}},
 {'id': 'box', 'price': 99,
  'name': {'ru': 'Пункт выдачи Balíkovna', 'uk': 'Пункт видачі Balíkovna',
           'cs': 'Výdejní místo Balíkovna', 'en': 'Balíkovna pickup point',
           'es': 'Punto de recogida Balíkovna'}},
 {'id': 'courier', 'price': 149,
  'name': {'ru': 'Курьером на адрес', 'uk': "Кур'єром на адресу",
           'cs': 'Kurýrem na adresu', 'en': 'Courier to your address',
           'es': 'Mensajero a tu dirección'}},
]

CART_UI = {
 'ru': {'add': 'В корзину', 'added': 'В корзине', 'nav': 'Корзина', 'order': 'Оформить заказ',
        'h1': 'Корзина', 'empty': 'Пока пусто. Загляните в каталог косметики.',
        'back': 'В каталог косметики', 'goods': 'Товары', 'delivery': 'Доставка',
        'total': 'Итого', 'remove': 'Убрать', 'qty': 'Количество',
        'dTitle': 'Как доставить', 'addr': 'Адрес или пункт выдачи',
        'name': 'Имя', 'surname': 'Фамилия', 'phone': 'Телефон', 'note': 'Комментарий к заказу',
        'submit': 'Отправить заказ в WhatsApp', 'orderNo': 'Заказ',
        'hint': 'Заказ откроется в WhatsApp — останется нажать «Отправить». '
                'В ответ пришлём подтверждение и сумму к оплате.',
        'payTitle': 'Оплата', 'payText': 'По QR-коду или переводом по реквизитам. '
                'Карты не принимаем.',
        'need': 'Заполните имя и телефон',
        'qrTitle': 'Оплатить сразу', 'qrHint': 'Отсканируйте код в банковском приложении. Можно и не платить сейчас — дождитесь нашего подтверждения.', 'qrAcc': 'Счёт', 'qrVs': 'Переменный символ',
        'seoTitle': 'Корзина — Hi Sisters', 'pcs': 'шт.'},
 'uk': {'add': 'У кошик', 'added': 'У кошику', 'nav': 'Кошик', 'order': 'Оформити замовлення',
        'h1': 'Кошик', 'empty': 'Поки порожньо. Зазирніть до каталогу косметики.',
        'back': 'До каталогу косметики', 'goods': 'Товари', 'delivery': 'Доставка',
        'total': 'Разом', 'remove': 'Прибрати', 'qty': 'Кількість',
        'dTitle': 'Як доставити', 'addr': 'Адреса або пункт видачі',
        'name': "Ім'я", 'surname': 'Прізвище', 'phone': 'Телефон', 'note': 'Коментар до замовлення',
        'submit': 'Надіслати замовлення у WhatsApp', 'orderNo': 'Замовлення',
        'hint': 'Замовлення відкриється у WhatsApp — лишиться натиснути «Надіслати». '
                'У відповідь надішлемо підтвердження і суму до сплати.',
        'payTitle': 'Оплата', 'payText': 'За QR-кодом або переказом за реквізитами. '
                'Картки не приймаємо.',
        'need': "Заповніть ім'я і телефон",
        'qrTitle': 'Сплатити одразу', 'qrHint': 'Відскануйте код у банківському застосунку. Можна й не платити зараз — дочекайтеся нашого підтвердження.', 'qrAcc': 'Рахунок', 'qrVs': 'Змінний символ',
        'seoTitle': 'Кошик — Hi Sisters', 'pcs': 'шт.'},
 'cs': {'add': 'Do košíku', 'added': 'V košíku', 'nav': 'Košík', 'order': 'Dokončit objednávku',
        'h1': 'Košík', 'empty': 'Zatím prázdno. Podívejte se do katalogu kosmetiky.',
        'back': 'Do katalogu kosmetiky', 'goods': 'Zboží', 'delivery': 'Doprava',
        'total': 'Celkem', 'remove': 'Odebrat', 'qty': 'Počet',
        'dTitle': 'Způsob doručení', 'addr': 'Adresa nebo výdejní místo',
        'name': 'Jméno', 'surname': 'Příjmení', 'phone': 'Telefon', 'note': 'Poznámka k objednávce',
        'submit': 'Odeslat objednávku na WhatsApp', 'orderNo': 'Objednávka',
        'hint': 'Objednávka se otevře ve WhatsAppu — stačí stisknout „Odeslat“. '
                'Odpovíme potvrzením a částkou k úhradě.',
        'payTitle': 'Platba', 'payText': 'QR kódem nebo převodem na účet. '
                'Karty nepřijímáme.',
        'need': 'Vyplňte jméno a telefon',
        'qrTitle': 'Zaplatit hned', 'qrHint': 'Naskenujte kód v bankovní aplikaci. Platit hned nemusíte — počkejte na naše potvrzení.', 'qrAcc': 'Účet', 'qrVs': 'Variabilní symbol',
        'seoTitle': 'Košík — Hi Sisters', 'pcs': 'ks'},
 'en': {'add': 'Add to cart', 'added': 'In cart', 'nav': 'Cart', 'order': 'Checkout',
        'h1': 'Cart', 'empty': 'Empty so far. Have a look at the cosmetics catalogue.',
        'back': 'To the cosmetics catalogue', 'goods': 'Items', 'delivery': 'Delivery',
        'total': 'Total', 'remove': 'Remove', 'qty': 'Quantity',
        'dTitle': 'Delivery method', 'addr': 'Address or pickup point',
        'name': 'First name', 'surname': 'Last name', 'phone': 'Phone', 'note': 'Note for the order',
        'submit': 'Send the order on WhatsApp', 'orderNo': 'Order',
        'hint': 'The order opens in WhatsApp — you only press Send. '
                'We reply with a confirmation and the amount to pay.',
        'payTitle': 'Payment', 'payText': 'By QR code or bank transfer. '
                'We do not take cards.',
        'need': 'Please fill in your name and phone',
        'qrTitle': 'Pay now', 'qrHint': 'Scan the code in your banking app. You do not have to pay yet — wait for our confirmation.', 'qrAcc': 'Account', 'qrVs': 'Variable symbol',
        'seoTitle': 'Cart — Hi Sisters', 'pcs': 'pcs'},
 'es': {'add': 'Añadir', 'added': 'En el carrito', 'nav': 'Carrito', 'order': 'Finalizar pedido',
        'h1': 'Carrito', 'empty': 'De momento está vacío. Echa un vistazo al catálogo.',
        'back': 'Al catálogo de cosmética', 'goods': 'Productos', 'delivery': 'Envío',
        'total': 'Total', 'remove': 'Quitar', 'qty': 'Cantidad',
        'dTitle': 'Forma de entrega', 'addr': 'Dirección o punto de recogida',
        'name': 'Nombre', 'surname': 'Apellidos', 'phone': 'Teléfono', 'note': 'Comentario al pedido',
        'submit': 'Enviar el pedido por WhatsApp', 'orderNo': 'Pedido',
        'hint': 'El pedido se abre en WhatsApp — solo tienes que pulsar Enviar. '
                'Respondemos con la confirmación y el importe a pagar.',
        'payTitle': 'Pago', 'payText': 'Con código QR o transferencia bancaria. '
                'No aceptamos tarjetas.',
        'need': 'Rellena el nombre y el teléfono',
        'qrTitle': 'Pagar ahora', 'qrHint': 'Escanea el código en tu app bancaria. No hace falta pagar ya — espera nuestra confirmación.', 'qrAcc': 'Cuenta', 'qrVs': 'Símbolo variable',
        'seoTitle': 'Carrito — Hi Sisters', 'pcs': 'uds'},
}


def cart_on(city):
    return city == 'prague'


def cart_id(p):
    """Ключ позиции в корзине. Берём тот же slug, что у страницы товара,
    чтобы корзина и каталог говорили об одном и том же."""
    return _slugify('%s %s %s' % (p.get('brand', ''), prod_name(p, 'ru'),
                                  p.get('volume', '') or ''))


def cart_addable(p):
    """В корзину идёт только то, у чего есть видимая цена. ДМК — никогда:
    по договору с поставщиком цену на сайте не показываем и не продаём."""
    return bool(p.get('price')) and not p.get('priceHidden')


def cart_btn(p, lang, city, big=False):
    if not (cart_on(city) and cart_addable(p)):
        return ''
    cu = CART_UI[lang]
    name = prod_full(p.get('brand', ''), prod_name(p, lang))
    vol = prod_vol(p.get('volume', '') or '', lang)
    return ('<button type="button" class="btn btn-gold%s cart-add" data-id="%s" '
            'data-t="%s" data-p="%d" data-v="%s" data-u="%s">%s</button>'
            % ('' if big else ' btn-sm', e(cart_id(p)), e(name), int(p['price']),
               e(vol), e('/%s/%s/%s' % (lang, city, prod_rel(p))) if prod_has_page(p) else '',
               e(cu['add'])))


def cart_fab(lang, city):
    """Плавающая кнопка корзины. Скрыта, пока корзина пуста."""
    if not cart_on(city):
        return ''
    cu = CART_UI[lang]
    return ('<a class="cart-fab" href="/%s/%s/%s" hidden>'
            '<span class="cart-fab-i" aria-hidden="true"></span>'
            '<span class="cart-fab-t">%s</span>'
            '<span class="cart-fab-n">0</span></a>'
            % (lang, city, REL['cart'], e(cu['nav'])))


CUR_CODE = {'prague': 'CZK', 'valencia': 'EUR'}


QR_JS = r"""
/* QR-код: байтовый режим, уровень коррекции M, версии 1-10.
   Пишем сами, а не тянем библиотеку с CDN: на страницу оплаты нельзя
   пускать чужой скрипт, который видит сумму и реквизиты.
   Все счётчики циклов объявлены локально — общий на модуль счётчик
   затирается во вложенных вызовах, и блоки коррекции считаются не все. */
var HSQR=(function(){
  var EC=[null,
   [10,1,16,0,0,14],[16,1,28,0,0,26],[26,1,44,0,0,42],[18,2,32,0,0,62],
   [24,2,43,0,0,84],[16,4,27,0,0,106],[18,4,31,0,0,122],[22,2,38,2,39,152],
   [22,3,36,2,37,180],[26,4,43,1,44,213]];
  var AL=[null,[],[6,18],[6,22],[6,26],[6,30],[6,34],[6,22,38],[6,24,42],[6,26,46],[6,28,50]];
  var EXP=new Uint8Array(512),LOG=new Uint8Array(256);
  (function(){var x=1,i;
    for(i=0;i<255;i++){EXP[i]=x;LOG[x]=i;x<<=1;if(x&256)x^=285;}
    for(i=255;i<512;i++)EXP[i]=EXP[i-255];})();
  function mul(a,b){return (a&&b)?EXP[LOG[a]+LOG[b]]:0;}
  function genPoly(n){var p=[1],i,j;
    for(i=0;i<n;i++){var q=p.concat([0]);
      for(j=0;j<p.length;j++)q[j+1]^=mul(p[j],EXP[i]);
      p=q;}
    return p;}
  function ecBytes(data,n){var g=genPoly(n),r=[],i,j;
    for(i=0;i<n;i++)r.push(0);
    for(i=0;i<data.length;i++){var f=data[i]^r[0];r.shift();r.push(0);
      for(j=0;j<n;j++)r[j]^=mul(g[j+1],f);}
    return r;}
  function utf8(s){var o=[],c,i;
    for(i=0;i<s.length;i++){c=s.charCodeAt(i);
      if(c<128)o.push(c);
      else if(c<2048)o.push(192|c>>6,128|c&63);
      else if(c<55296||c>57343)o.push(224|c>>12,128|c>>6&63,128|c&63);
      else{c=65536+((c&1023)<<10)+(s.charCodeAt(++i)&1023);
        o.push(240|c>>18,128|c>>12&63,128|c>>6&63,128|c&63);}}
    return o;}
  function build(text){
    var b=utf8(text),v=1,i,j;
    while(v<=10&&EC[v][5]<b.length)v++;
    if(v>10)throw new Error('QR: слишком длинная строка');
    var e=EC[v],cntBits=v<10?8:16,bits=[];
    function put(val,n){var k;for(k=n-1;k>=0;k--)bits.push((val>>k)&1);}
    put(4,4);put(b.length,cntBits);
    for(i=0;i<b.length;i++)put(b[i],8);
    var totalData=e[1]*e[2]+e[3]*e[4],cap=totalData*8;
    put(0,Math.min(4,cap-bits.length));
    while(bits.length%8)bits.push(0);
    var cw=[];
    for(i=0;i<bits.length;i+=8){var n=0;
      for(j=0;j<8;j++)n=(n<<1)|bits[i+j];
      cw.push(n);}
    var pad=[236,17],p=0;
    while(cw.length<totalData)cw.push(pad[p++%2]);
    var blocks=[],ecs=[],pos=0;
    for(i=0;i<e[1];i++){blocks.push(cw.slice(pos,pos+e[2]));pos+=e[2];}
    for(i=0;i<e[3];i++){blocks.push(cw.slice(pos,pos+e[4]));pos+=e[4];}
    for(i=0;i<blocks.length;i++)ecs.push(ecBytes(blocks[i],e[0]));
    var out=[],maxd=Math.max(e[2],e[4]);
    for(i=0;i<maxd;i++)for(j=0;j<blocks.length;j++)
      if(i<blocks[j].length)out.push(blocks[j][i]);
    for(i=0;i<e[0];i++)for(j=0;j<ecs.length;j++)out.push(ecs[j][i]);
    return {v:v,cw:out};
  }
  function matrix(v,cw){
    var n=17+v*4,m=[],res=[],i,j,r,c;
    for(i=0;i<n;i++){m.push(new Int8Array(n).fill(-1));res.push(new Uint8Array(n));}
    function fin(r0,c0){var a,b2;
      for(a=-1;a<8;a++)for(b2=-1;b2<8;b2++){
        var rr=r0+a,cc=c0+b2;
        if(rr<0||cc<0||rr>=n||cc>=n)continue;
        var on=(a>=0&&a<=6&&(b2===0||b2===6))||(b2>=0&&b2<=6&&(a===0||a===6))
               ||(a>=2&&a<=4&&b2>=2&&b2<=4);
        m[rr][cc]=on?1:0;res[rr][cc]=1;}}
    fin(0,0);fin(0,n-7);fin(n-7,0);
    for(i=8;i<n-8;i++){var bit=(i%2===0)?1:0;
      m[6][i]=bit;res[6][i]=1;m[i][6]=bit;res[i][6]=1;}
    var al=AL[v];
    for(i=0;i<al.length;i++)for(j=0;j<al.length;j++){
      var cr=al[i],cc2=al[j];
      if((cr===6&&cc2===6)||(cr===6&&cc2===n-7)||(cr===n-7&&cc2===6))continue;
      for(r=-2;r<=2;r++)for(c=-2;c<=2;c++){
        var on2=(Math.max(Math.abs(r),Math.abs(c))!==1);
        m[cr+r][cc2+c]=on2?1:0;res[cr+r][cc2+c]=1;}}
    for(i=0;i<9;i++){
      if(m[8][i]<0)m[8][i]=0;res[8][i]=1;
      if(m[i][8]<0)m[i][8]=0;res[i][8]=1;}
    for(i=0;i<8;i++){
      if(m[8][n-1-i]<0)m[8][n-1-i]=0;res[8][n-1-i]=1;
      if(m[n-1-i][8]<0)m[n-1-i][8]=0;res[n-1-i][8]=1;}
    m[n-8][8]=1;res[n-8][8]=1;
    if(v>=7)for(i=0;i<18;i++){var a2=Math.floor(i/3),b3=i%3;
      if(m[a2][n-11+b3]<0)m[a2][n-11+b3]=0;res[a2][n-11+b3]=1;
      if(m[n-11+b3][a2]<0)m[n-11+b3][a2]=0;res[n-11+b3][a2]=1;}
    var bitN=0,up=true,col=n-1,total=cw.length*8;
    function bitAt(k){return (cw[k>>3]>>(7-(k&7)))&1;}
    while(col>0){
      if(col===6)col--;
      for(i=0;i<n;i++){
        r=up?n-1-i:i;
        for(j=0;j<2;j++){
          c=col-j;
          if(res[r][c])continue;
          m[r][c]=bitN<total?bitAt(bitN):0;bitN++;}}
      up=!up;col-=2;}
    return {m:m,res:res,n:n};
  }
  function penalty(g,n){
    var p=0,r,c,run,last,dark=0,i;
    for(r=0;r<n;r++){run=0;last=-1;
      for(c=0;c<n;c++){var v2=g[r][c];dark+=v2;
        if(v2===last)run++;else{if(run>=5)p+=run-2;run=1;last=v2;}}
      if(run>=5)p+=run-2;}
    for(c=0;c<n;c++){run=0;last=-1;
      for(r=0;r<n;r++){var v3=g[r][c];
        if(v3===last)run++;else{if(run>=5)p+=run-2;run=1;last=v3;}}
      if(run>=5)p+=run-2;}
    for(r=0;r<n-1;r++)for(c=0;c<n-1;c++){
      var s=g[r][c]+g[r][c+1]+g[r+1][c]+g[r+1][c+1];
      if(s===0||s===4)p+=3;}
    var pA=[1,0,1,1,1,0,1,0,0,0,0],pB=[0,0,0,0,1,0,1,1,1,0,1];
    function look(get){var s2,ok1,ok2;
      for(s2=0;s2+11<=n;s2++){ok1=true;ok2=true;
        for(i=0;i<11;i++){var gg=get(s2+i);
          if(gg!==pA[i])ok1=false;
          if(gg!==pB[i])ok2=false;}
        if(ok1)p+=40;if(ok2)p+=40;}}
    for(r=0;r<n;r++)(function(rr){look(function(k){return g[rr][k];});})(r);
    for(c=0;c<n;c++)(function(cc){look(function(k){return g[k][cc];});})(c);
    p+=Math.floor(Math.abs(dark*100/(n*n)-50)/5)*10;
    return p;
  }
  function maskFn(k,r,c){
    switch(k){
      case 0:return (r+c)%2===0;
      case 1:return r%2===0;
      case 2:return c%3===0;
      case 3:return (r+c)%3===0;
      case 4:return (Math.floor(r/2)+Math.floor(c/3))%2===0;
      case 5:return ((r*c)%2+(r*c)%3)===0;
      case 6:return (((r*c)%2+(r*c)%3)%2)===0;
      default:return ((((r+c)%2)+((r*c)%3))%2)===0;}
  }
  function fmtBits(mask){
    var d=(0<<3)|mask,rem=d<<10,g=0x537,i;
    for(i=4;i>=0;i--)if(rem&(1<<(i+10)))rem^=g<<i;
    return ((d<<10)|(rem&0x3FF))^0x5412;
  }
  function verBits(v){
    var rem=v<<12,g=0x1F25,i;
    for(i=5;i>=0;i--)if(rem&(1<<(i+12)))rem^=g<<i;
    return (v<<12)|(rem&0xFFF);
  }
  function make(text){
    var b=build(text),mm=matrix(b.v,b.cw),n=mm.n,best=null,bestP=Infinity,bestK=0,k,r,c,i;
    for(k=0;k<8;k++){
      var g=[];
      for(r=0;r<n;r++){g.push(new Uint8Array(n));
        for(c=0;c<n;c++)
          g[r][c]=mm.res[r][c]?mm.m[r][c]:(mm.m[r][c]^(maskFn(k,r,c)?1:0));}
      var f=fmtBits(k);
      /* Раскладка бит формата выписана по стандарту буквально, а не формулой:
         формулу я уже один раз перепутал, и код не читался ни одним сканером.
         bit(j) — j-й бит, считая от младшего. */
      var bitOf=function(j){return (f>>j)&1;};
      for(i=0;i<=5;i++)g[8][i]=bitOf(14-i);
      g[8][7]=bitOf(8);g[8][8]=bitOf(7);g[7][8]=bitOf(6);
      for(i=0;i<=5;i++)g[i][8]=bitOf(i);
      for(i=0;i<=6;i++)g[n-1-i][8]=bitOf(14-i);
      for(i=0;i<=7;i++)g[8][n-8+i]=bitOf(7-i);
      g[n-8][8]=1;
      if(b.v>=7){var vb=verBits(b.v);
        for(i=0;i<18;i++){var vbit=(vb>>i)&1;
          g[Math.floor(i/3)][n-11+i%3]=vbit;
          g[n-11+i%3][Math.floor(i/3)]=vbit;}}
      var p=penalty(g,n);
      if(p<bestP){bestP=p;best=g;bestK=k;}
    }
    return {n:n,v:b.v,g:best,mask:bestK};
  }
  return {make:make};
})();

"""


VOL_JS = r"""
(function(){
  /* Переключатель объёма. Все данные лежат на самой кнопке, поэтому ничего
     не грузим: меняем цену, фото, ссылку и то, что уйдёт в корзину. */
  document.addEventListener('click',function(ev){
    var t=ev.target,b=t&&t.closest?t.closest('.prod-vols .vol'):null;
    if(!b||b.classList.contains('is-on'))return;
    var card=b.closest('.prod');if(!card)return;
    var d=b.dataset;
    [].forEach.call(b.parentNode.children,function(x){
      x.classList.toggle('is-on',x===b);});
    var img=card.querySelector('.prod-pic img');
    if(img&&d.img)img.src='/assets/shop/'+d.img;
    var a=card.querySelector('h3 a');
    if(a&&d.u)a.href=d.u;
    var pm=card.querySelector('.pm');
    if(pm){
      var sp=pm.querySelector('span');if(sp)sp.textContent=d.v;
      var old=pm.querySelector('b,.pm-ask');
      if(old){
        var el=document.createElement(d.p?'b':'i');
        if(!d.p)el.className='pm-ask';
        el.textContent=d.pt;
        pm.replaceChild(el,old);
      }
    }
    var un=card.querySelector('.pm-unit');
    if(un)un.textContent=d.un||'';
    var badge=card.querySelector('.prod-stock');
    if(badge&&d.st){badge.className='prod-stock is-'+d.st;badge.textContent=d.sl;}
    card.dataset.stock=d.st||'';
    var add=card.querySelector('.cart-add');
    if(add&&d.p){add.dataset.id=d.id;add.dataset.t=d.t;add.dataset.p=d.p;
      add.dataset.v=d.v;add.dataset.u=d.u||'';
      if(window.HSCart)window.HSCart.paint();}
    var wa=card.querySelector('.prod-order');
    if(wa){wa.dataset.p=d.t+(d.v?', '+d.v:'');
      var grid=document.getElementById('shop-grid');
      if(grid&&wa.dataset.base){
        var tpl=grid.dataset[d.st==='pre'?'msgpre':'msg']||'{p}';
        wa.href=wa.dataset.base+'?text='+encodeURIComponent(tpl.replace('{p}',wa.dataset.p));
      }}
  });
})();
"""


CART_JS = r"""
(function(){
  var K='hs_cart_v1';
  function read(){try{return JSON.parse(localStorage.getItem(K))||{};}catch(e){return {};}}
  function save(c){try{localStorage.setItem(K,JSON.stringify(c));}catch(e){} paint();}
  function count(c){var n=0,k;for(k in c)n+=c[k].n;return n;}
  function paint(){
    var c=read(),n=count(c),f=document.querySelector('.cart-fab');
    /* на самой странице корзины плавающая кнопка не нужна: перекрывает итоги */
    if(f){f.hidden=!n||!!document.getElementById('cart-box');
      /* Кнопка «наверх» стоит в том же нижнем углу и на телефоне налезала на
         корзину — закрывала её правый край вместе со словом «Корзина», и палец
         попадал по прокрутке вместо заказа. Пока корзина видна, поднимаем
         «наверх» над ней. */
      /* На телефоне в магазине плавающую корзину прячет CSS — там её место
         занимает нижняя полоса. Значит и «наверх» поднимать не надо. */
      document.body.classList.toggle('has-cart-fab',
        !f.hidden && !document.querySelector('.sticky-cart'));
      var e=f.querySelector('.cart-fab-n');if(e)e.textContent=n;}
    /* Нижняя полоса в магазине — та же корзина. Показываем в ней число,
       чтобы человек видел, сколько набрал, не открывая её. */
    var bar=document.querySelector('[data-cart-bar]');
    if(bar){if(!bar.dataset.t)bar.dataset.t=bar.textContent;
      bar.textContent=n?bar.dataset.t+' \u00b7 '+n:bar.dataset.t;}
    [].forEach.call(document.querySelectorAll('.cart-add'),function(b){
      var on=!!c[b.dataset.id];
      b.classList.toggle('is-in',on);
      b.textContent=on?HS.added:HS.add;});
    if(window.HSCartPage)window.HSCartPage(c);
  }
  document.addEventListener('click',function(ev){
    var t=ev.target,b=t&&t.closest?t.closest('.cart-add'):null;
    if(!b)return;
    ev.preventDefault();
    var c=read(),id=b.dataset.id;
    if(c[id])delete c[id];
    else c[id]={n:1,t:b.dataset.t,p:+b.dataset.p,v:b.dataset.v||'',u:b.dataset.u||''};
    save(c);
  });
  window.HSCart={read:read,save:save,count:count,paint:paint};
  paint();
})();
"""

CART_PAGE_JS = r"""
(function(){
  var box=document.getElementById('cart-box');if(!box)return;
  var rows=document.getElementById('cart-rows'),
      empty=document.getElementById('cart-empty'),
      form=document.getElementById('cart-form'),
      gEl=document.getElementById('cart-goods'),
      dEl=document.getElementById('cart-dp'),
      tEl=document.getElementById('cart-total');
  function money(n){return String(n).replace(/\B(?=(\d{3})+(?!\d))/g,'\u202f')+' '+HS.cur;}
  function dsel(){var r=document.querySelector('input[name=dlv]:checked');
    return r?HS.dlv[r.value]:HS.dlv[HS.dlvOrder[0]];}
  function render(c){
    var ids=Object.keys(c),html='',goods=0;
    rows.innerHTML='';
    if(!ids.length){empty.hidden=false;form.hidden=true;box.hidden=true;return;}
    empty.hidden=true;form.hidden=false;box.hidden=false;
    ids.forEach(function(id){
      var it=c[id],sum=it.p*it.n;goods+=sum;
      var ttl=it.u?('<a href="'+it.u+'">'+esc(it.t)+'</a>'):esc(it.t);
      html+='<li class="cart-row"><div class="cart-nm">'+ttl+
        (it.v?'<span class="cart-v">'+esc(it.v)+'</span>':'')+'</div>'+
        '<div class="cart-q"><button type="button" data-m="'+id+'" aria-label="-">\u2212</button>'+
        '<span>'+it.n+'</span>'+
        '<button type="button" data-pl="'+id+'" aria-label="+">+</button></div>'+
        '<div class="cart-s">'+money(sum)+'</div>'+
        '<button type="button" class="cart-x" data-x="'+id+'" aria-label="'+esc(HS.remove)+'">\u00d7</button></li>';
    });
    rows.innerHTML=html;
    var d=dsel();
    gEl.textContent=money(goods);
    dEl.textContent=d.price?money(d.price):'0 '+HS.cur;
    tEl.textContent=money(goods+d.price);
    var ad=document.getElementById('cart-addr-w');
    if(ad)ad.hidden=(d.price===0);
  }
  function esc(x){return String(x).replace(/[&<>"]/g,function(m){
    return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[m];});}
  window.HSCartPage=render;
  rows.addEventListener('click',function(ev){
    var t=ev.target,c=HSCart.read(),id;
    if((id=t.getAttribute&&t.getAttribute('data-pl'))){ c[id].n++;}
    else if((id=t.getAttribute&&t.getAttribute('data-m'))){
      c[id].n--;if(c[id].n<1)delete c[id];}
    else if((id=t.getAttribute&&t.getAttribute('data-x'))){delete c[id];}
    else return;
    HSCart.save(c);
  });
  [].forEach.call(document.querySelectorAll('input[name=dlv]'),function(r){
    r.addEventListener('change',function(){render(HSCart.read());});});
  function orderNo(){
    var d=new Date(),p=function(x){return (x<10?'0':'')+x;};
    return 'HS-'+String(d.getFullYear()).slice(2)+p(d.getMonth()+1)+p(d.getDate())
           +'-'+String(Math.floor(1000+Math.random()*9000));
  }
  var ORD=orderNo(), VS=ORD.replace(/[^0-9]/g,'').slice(-10);
  function qr(total){
    if(!HS.acc||typeof HSQR==='undefined')return;
    var spd='SPD*1.0*ACC:'+HS.acc+'*AM:'+total+'.00*CC:'+HS.cur2
            +'*MSG:HI SISTERS '+ORD+'*X-VS:'+VS;
    var m=HSQR.make(spd),S=6,Q=4,px=(m.n+Q*2)*S;
    var cv=document.getElementById('cart-qr');
    cv.width=px;cv.height=px;
    var g=cv.getContext('2d');
    g.fillStyle='#fff';g.fillRect(0,0,px,px);g.fillStyle='#000';
    for(var r=0;r<m.n;r++)for(var k=0;k<m.n;k++)
      if(m.g[r][k])g.fillRect((k+Q)*S,(r+Q)*S,S,S);
    document.getElementById('cart-qr-sum').textContent=money(total);
    document.getElementById('cart-qr-acc').textContent=HS.qrAcc+': '+HS.acc;
    document.getElementById('cart-qr-vs').textContent=HS.qrVs+': '+VS;
    document.getElementById('cart-qr-w').hidden=false;
  }
  document.getElementById('cart-send').addEventListener('click',function(){
    var nm=document.getElementById('cart-name').value.trim(),
        sn=document.getElementById('cart-surname').value.trim(),
        ph=document.getElementById('cart-phone').value.trim();
    var warn=document.getElementById('cart-warn');
    if(!nm||!sn||!ph){warn.hidden=false;return;}
    warn.hidden=true;
    var c=HSCart.read(),d=dsel(),goods=0,lines=[],k;
    for(k in c){var it=c[k];goods+=it.p*it.n;
      lines.push('\u2022 '+it.t+(it.v?', '+it.v:'')+' \u2014 '+it.n+' '+HS.pcs+' \u00d7 '+it.p+' '+HS.cur);}
    var addr=document.getElementById('cart-addr').value.trim(),
        note=document.getElementById('cart-note').value.trim();
    var txt=HS.hello+' '+HS.orderNo+' '+ORD+'\n'+lines.join('\n')
      +'\n'+HS.goods+': '+goods+' '+HS.cur
      +'\n'+HS.delivery+': '+d.name+' \u2014 '+d.price+' '+HS.cur
      +'\n'+HS.total+': '+(goods+d.price)+' '+HS.cur
      +'\n'+HS.name+': '+nm+' '+sn+'\n'+HS.phone+': '+ph
      +(addr?'\n'+HS.addr+': '+addr:'')
      +(note?'\n'+HS.note+': '+note:'');
    if(HS.mail){
      /* Копия письмом через formsubmit.co: сайт статический, своей
         отправки писем у него нет. Падение сервиса не должно ломать
         заказ — поэтому ошибку глотаем, WhatsApp открывается в любом случае. */
      try{
        fetch('https://formsubmit.co/ajax/'+HS.mail,{
          method:'POST',
          /* keepalive: письмо уходит, даже если человек сразу закроет
             вкладку и уйдёт в WhatsApp. Ответа не ждём. */
          keepalive:true,
          headers:{'Content-Type':'application/json','Accept':'application/json'},
          body:JSON.stringify({_subject:'Hi Sisters \u2014 '+HS.orderNo+' '+ORD,
            _template:'table',_captcha:'false',
            zakaz:ORD,imya:nm,familiya:sn,telefon:ph,
            dostavka:d.name+' \u2014 '+d.price+' '+HS.cur,
            adres:addr||'\u2014',
            tovary:lines.join('\n'),
            summa:(goods+d.price)+' '+HS.cur,
            kommentariy:note||'\u2014'})
        }).catch(function(){});
      }catch(e){}
    }
    window.open('https://wa.me/'+HS.wa+'?text='+encodeURIComponent(txt),'_blank','noopener');
    qr(goods+d.price);
  });
  /* общий скрипт корзины отрисовался раньше, чем появился этот обработчик,
     поэтому просим его нарисовать ещё раз — уже со страницей */
  HSCart.paint();
})();
"""


def cart_cfg(lang, city):
    """Настройки корзины для страницы: тексты и тарифы одним объектом."""
    cu = CART_UI[lang]
    dl = { d['id']: {'price': d['price'], 'name': d['name'][lang]} for d in DELIVERY}
    cfg = {'add': cu['add'], 'added': cu['added'], 'cur': studios[city]['currency'],
           'cur2': CUR_CODE[city],
           'pcs': cu['pcs'], 'remove': cu['remove'],
           'goods': cu['goods'], 'delivery': cu['delivery'], 'total': cu['total'],
           'name': cu['name'], 'phone': cu['phone'], 'addr': cu['addr'],
           'note': cu['note'], 'orderNo': cu['orderNo'],
           'hello': WA_BOOK[lang]['msg'].split('!')[0] + '!',
           'wa': re.sub(r'[^0-9]', '', studios[city]['phone']),
           'dlv': dl, 'dlvOrder': [d['id'] for d in DELIVERY],
           'surname': cu['surname'],
           'qrAcc': cu['qrAcc'], 'qrVs': cu['qrVs'],
           'mail': studios[city].get('email') or '',
           'acc': studios[city].get('iban') or '',
           'payee': studios[city].get('payee') or ''}
    return 'var HS=%s;' % json.dumps(cfg, ensure_ascii=False)


def cookie_bar(lang, city):
    """Полоска согласия на cookie. Отказ — такая же кнопка, как согласие:
    иначе это не выбор. Пока ответа нет, Google ничего не пишет."""
    pr = privacy[lang]
    return ('\n<div class="ccb" data-ccb hidden role="dialog" aria-label="%s">'
            '<p>%s <a href="/%s/%s/%s">%s</a></p>'
            '<div class="ccb-btn">'
            '<button type="button" class="btn btn-ghost btn-sm" data-cc="no">%s</button>'
            '<button type="button" class="btn btn-gold btn-sm" data-cc="all">%s</button>'
            '</div></div>'
            '<script>(function(){'
            'var b=document.querySelector("[data-ccb]");if(!b)return;'
            'function put(v){try{localStorage.setItem("hs-cc",v);}catch(e){}'
            ' var g=v==="all"?"granted":"denied";'
            # Отказ после согласия тоже надо передать: иначе до перезагрузки
            # страницы Google продолжал бы считать, что согласие есть.
            ' if(typeof gtag==="function")gtag("consent","update",'
            '{ad_storage:g,ad_user_data:g,ad_personalization:g,analytics_storage:g});'
            ' b.hidden=true;}'
            'var had=null;try{had=localStorage.getItem("hs-cc");}catch(e){}'
            'if(!had)b.hidden=false;'
            'b.addEventListener("click",function(e){var t=e.target.closest("[data-cc]");'
            'if(t)put(t.dataset.cc);});'
            'document.addEventListener("click",function(e){'
            'var o=e.target.closest("[data-cc-open]");if(!o)return;e.preventDefault();'
            'b.hidden=false;});'
            '})();</script>'
            % (e(pr['cookieNav']), e(pr['banner']), lang, city, REL['privacy'],
               e(pr['more']), e(pr['no']), e(pr['yes'])))


def build_privacy(lang, city):
    """Политика конфиденциальности: одна на весь сайт, в каждом городе своя копия,
    чтобы ссылка в подвале не уводила из раздела."""
    pr = privacy[lang]
    st = studios[city]
    cityname = st['city'].get(lang, st['city']['en'])
    secs = ''.join(
        '<section class="%s"><div class="wrap"><div class="prose"><h2>%s</h2><ul>%s</ul></div>'
        '</div></section>'
        % ('alt' if n % 2 else 'tint', e(x['h']),
           ''.join('<li>%s</li>' % nbsp_num(e(i)) for i in x['items']))
        for n, x in enumerate(pr['sections']))
    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(cityname)}</div>
  <h1>{e(pr['h1'])}</h1>
  <p class="lead">{e(pr['lead'])}</p>
</div></section>
{secs}
<section><div class="wrap">
  <p class="note">{e(pr['from'])}</p>
  <p class="note"><a href="#" data-cc-open>{e(pr['cookieNav'])}</a></p>
</div></section>
"""
    title = '%s — Hi Sisters Clinic' % pr['h1']
    return doc(lang, city, REL['privacy'], 'privacy', title, pr['lead'], main,
               with_band=False, add_city=False,
               schema=crumbs(lang, city, [(pr['h1'], REL['privacy'])]))


def terms_href_label(lang):
    """Подпись ссылки на условия: тот же текст, что в подвале."""
    return terms[lang]['nav']


def build_terms(lang, city):
    """Условия заказа, доставки и возврата. Только там, где есть витрина:
    в Валенсии магазина нет, и обещать по нему нечего."""
    if not cart_on(city):
        return ''
    t = terms[lang]
    st = studios[city]
    cityname = st['city'].get(lang, st['city']['en'])
    secs = ''.join(
        '<section class="%s"><div class="wrap"><div class="prose"><h2>%s</h2><ul>%s</ul></div>'
        '</div></section>'
        % ('alt' if n % 2 else 'tint', e(x['h']),
           ''.join('<li>%s</li>' % nbsp_num(e(i)) for i in x['items']))
        for n, x in enumerate(t['sections']))
    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker"><a href="/{lang}/{city}/{REL['cosmetics']}">{e(nav_label('cosmetics', lang))}</a> · {e(cityname)}</div>
  <h1>{e(t['h1'])}</h1>
  <p class="lead">{e(t['lead'])}</p>
</div></section>
{secs}
<section><div class="wrap"><p class="note">{e(t['from'])}</p></div></section>
"""
    title = '%s — Hi Sisters Clinic' % t['h1']
    return doc(lang, city, REL['terms'], 'cosmetics', title, t['lead'], main,
               other_rel=REL['cosmetics'], add_city=False,
               schema=crumbs(lang, city, [(nav_label('cosmetics', lang), REL['cosmetics']),
                                          (t['h1'], REL['terms'])]))


def build_cart(lang, city):
    """Страница корзины. Пустая в HTML — наполняет её скрипт из localStorage,
    поэтому индексировать её нечего и незачем."""
    if not cart_on(city):
        return None
    cu = CART_UI[lang]
    st = studios[city]
    dl = ''.join(
        '<label class="cart-d"><input type="radio" name="dlv" value="%s"%s>'
        '<span class="cart-d-n">%s</span><span class="cart-d-p">%s</span></label>'
        % (d['id'], ' checked' if i == 0 else '', e(d['name'][lang]),
           e(_money(d['price'], st['currency'])) if d['price'] else '0 ' + e(st['currency']))
        for i, d in enumerate(DELIVERY))
    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(nav_label('cosmetics', lang))}</div>
  <h1>{e(cu['h1'])}</h1>
</div></section>

<section><div class="wrap">
  <p id="cart-empty" class="cart-empty" hidden>{e(cu['empty'])}</p>
  <div id="cart-box" hidden>
    <ul id="cart-rows" class="cart-list"></ul>
    <div class="cart-sums">
      <p><span>{e(cu['goods'])}</span><span id="cart-goods"></span></p>
      <p><span>{e(cu['delivery'])}</span><span id="cart-dp"></span></p>
      <p class="cart-tot"><span>{e(cu['total'])}</span><span id="cart-total"></span></p>
    </div>
  </div>
  <form id="cart-form" class="cart-form" hidden onsubmit="return false">
    <h2>{e(cu['dTitle'])}</h2>
    <div class="cart-ds">{dl}</div>
    <p id="cart-addr-w" hidden><label>{e(cu['addr'])}
      <input id="cart-addr" type="text" autocomplete="street-address"></label></p>
    <div class="cart-f2">
      <label>{e(cu['name'])}<input id="cart-name" type="text" autocomplete="given-name" required></label>
      <label>{e(cu['surname'])}<input id="cart-surname" type="text" autocomplete="family-name" required></label>
      <label>{e(cu['phone'])}<input id="cart-phone" type="tel" autocomplete="tel" required></label>
    </div>
    <label>{e(cu['note'])}<textarea id="cart-note" rows="2"></textarea></label>
    <p id="cart-warn" class="cart-warn" hidden>{e(cu['need'])}</p>
    <button type="button" id="cart-send" class="btn btn-gold cart-send">{e(cu['submit'])}</button>
    <p class="cart-hint">{e(cu['hint'])} <a href="/{lang}/{city}/{REL['terms']}">{e(terms_href_label(lang))}</a></p>
    <div class="cart-pay"><h3>{e(cu['payTitle'])}</h3><p>{e(cu['payText'])}</p></div>
    <div id="cart-qr-w" class="cart-qr" hidden>
      <h3>{e(cu['qrTitle'])}</h3>
      <canvas id="cart-qr" width="300" height="300"></canvas>
      <p class="cart-qr-t"><b id="cart-qr-sum"></b><br>
        <span id="cart-qr-acc"></span><br><span id="cart-qr-vs"></span></p>
      <p class="cart-qr-h">{e(cu['qrHint'])}</p>
    </div>
  </form>
  <p class="cart-back"><a href="/{lang}/{city}/{REL['cosmetics']}">{e(cu['back'])}</a></p>
</div></section>
"""
    return doc(lang, city, REL['cart'], 'cosmetics', cu['seoTitle'], cu['empty'], main,
               noindex=True, add_city=False, other_rel='',
               extra_js=((QR_JS + CART_PAGE_JS) if studios[city].get('iban')
                         else CART_PAGE_JS))


# Товарная выгрузка для Google Merchant Center: только то, что лежит на полке.
# «Под заказ» туда не отдаём — Google для предзаказа требует дату поставки,
# а её мы не знаем и выдумывать не будем. ДМК не попадает сюда никогда:
# у него нет видимой цены, и продавать его через сайт нам нельзя.
# Штрихкодов (GTIN) у нас нет ни у одного средства, поэтому честно пишем
# identifier_exists=no, а не подставляем выдуманный номер.
FEED_GCAT = {
 'hair-wash': 'Health & Beauty > Personal Care > Hair Care',
 'hair-loss': 'Health & Beauty > Personal Care > Hair Care',
 'hair-care': 'Health & Beauty > Personal Care > Hair Care',
 'face': 'Health & Beauty > Personal Care > Cosmetics > Skin Care',
 'body': 'Health & Beauty > Personal Care > Cosmetics > Skin Care',
}

FEED_HEAD = {
 'cs': ('Hi Sisters Clinic \u2014 kosmetika skladem',
        'Profesion\u00e1ln\u00ed kosmetika, kterou pou\u017e\u00edv\u00e1me na klinice v Praze. '
        'Ve v\u00fdpisu jsou jen p\u0159\u00edpravky, kter\u00e9 m\u00e1me skladem.'),
}


def feed_items(lang, city):
    """Позиции для выгрузки: в наличии, с ценой и с фотографией."""
    out = []
    for it in city_products(city):
        if it.get('stock') != 'in' or it.get('priceHidden') or not it.get('price'):
            continue
        if not it.get('img'):
            continue
        out.append(it)
    return out


def shop_feed(lang, city):
    """RSS-выгрузка товаров для Google Merchant Center."""
    st = studios[city]
    title, desc = FEED_HEAD.get(lang, FEED_HEAD['cs'])
    rows = []
    for it in feed_items(lang, city):
        brand = it['brand']
        name = prod_name(it, lang)
        full = prod_full(brand, name)
        vol = prod_vol(it.get('volume', '') or '', lang)
        ttl = full + ((', ' + vol) if vol else '')
        d = (it.get('desc') or {}).get(lang) or (it.get('desc') or {}).get('ru', '')
        ing = (it.get('ing') or {}).get(lang) or ''
        body = d.rstrip('. ') + '.'
        if ing:
            cut = ing if len(ing) <= 900 else ing[:900].rsplit(',', 1)[0]
            body += ' ' + cut.rstrip('., ') + '.'
        url_ = '%s/%s/%s/%s' % (BASE, lang, city, prod_rel(it))
        row = [('g:id', cart_id(it)),
               ('g:title', ttl[:150]),
               ('g:description', body[:4900]),
               ('g:link', url_),
               ('g:image_link', '%s/assets/shop/%s' % (BASE, it['img'])),
               ('g:availability', 'in_stock'),
               # Google ждёт код валюты по ISO (CZK), а не знак «Kč».
               ('g:price', '%.2f %s' % (float(it['price']), CUR_CODE[city])),
               ('g:brand', brand),
               ('g:condition', 'new'),
               ('g:identifier_exists', 'no')]
        gcat = FEED_GCAT.get(it.get('cat'))
        if gcat:
            row.append(('g:google_product_category', gcat))
        rows.append('<item>%s</item>'
                    % ''.join('<%s>%s</%s>' % (k, e(v), k) for k, v in row))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>'
            '<title>%s</title><link>%s/%s/%s/%s</link><description>%s</description>'
            '%s</channel></rss>\n'
            % (e(title), BASE, lang, city, REL['cosmetics'], e(desc), ''.join(rows)))


def shop_schema(lang, city):
    """Разметка товаров: Google показывает цену и наличие прямо в выдаче."""
    items = list(shop_items) if city == 'prague' else \
        [dict(x, cat='body') for x in cosm['body'].get(city, [])]
    if not items:
        return ''
    out = []
    for n, it in enumerate(items, 1):
        brand = it.get('brand', '')
        name = prod_full(brand, prod_name(it, lang))
        desc = (it.get('desc') or {}).get(lang) or (it.get('desc') or {}).get('ru', '')
        st = it.get('stock')
        if it.get('priceHidden'):      # цену этого бренда публиковать нельзя
            prod = {'@type': 'Product', 'name': name}
            if brand:
                prod['brand'] = {'@type': 'Brand', 'name': brand}
            out.append({'@type': 'ListItem', 'position': n, 'item': prod})
            continue
        offer = {
            '@type': 'Offer',
            'price': str(it['price']),
            'priceCurrency': CUR_CODE[city],
        }
        if st != 'pre':
            offer['url'] = '%s/%s/%s/%s' % (BASE, lang, city, REL['cosmetics'])
        if st:
            offer['availability'] = ('https://schema.org/InStock' if st == 'in'
                                     else 'https://schema.org/PreOrder')
        prod = {'@type': 'Product', 'name': name, 'offers': offer}
        if brand:
            prod['brand'] = {'@type': 'Brand', 'name': brand}
        # у позиций под заказ оставляем только суть: разметка на 400 товаров
        # иначе весит больше самой страницы
        if st != 'pre':
            if desc:
                prod['description'] = desc
            if it.get('img'):
                prod['image'] = '%s/assets/shop/%s' % (BASE, it['img'])
        out.append({'@type': 'ListItem', 'position': n, 'item': prod})
    return jld({'@context': 'https://schema.org', '@type': 'ItemList',
                'itemListElement': out})


def brand_slug(b):
    return re.sub(r'[^a-z0-9]+', '-', b.lower()).strip('-')


def city_brands(city):
    """Бренды витрины города: у каждого своя страница для поиска по марке."""
    if city != 'prague':
        return []
    out = []
    for it in shop_items:
        b = it.get('brand')
        if b and b not in out:
            out.append(b)
    return sorted(out, key=lambda x: x.lower())


# Витрина с 358 товарами жила на 11 страницах брендов: человек искал
# «jan marini duality», попадал на страницу с 44 средствами подряд и уходил.
# У каждого товара должен быть свой адрес. Пилот на Jan Marini Анна приняла
# 22.12.2026 — развёрнуто на все марки витрины. Марка попадает сюда целиком,
# а показывать или нет конкретную позицию решает prod_has_page.
PROD_PAGE_BRANDS = {b.lower() for b in
                    {it.get('brand') for it in shop_items if it.get('brand')}}

_CYR2LAT = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'ґ': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
    'є': 'ie', 'ж': 'zh', 'з': 'z', 'и': 'i', 'і': 'i', 'ї': 'i', 'й': 'i', 'к': 'k',
    'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't',
    'у': 'u', 'ф': 'f', 'х': 'h', 'ц': 'c', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
    'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'iu', 'я': 'ia',
}


def _slugify(t):
    """Адрес из названия: диакритику складываем, кириллицу передаём латиницей."""
    t = ''.join(_CYR2LAT.get(c, c) for c in (t or '').lower())
    return re.sub(r'[^a-z0-9]+', '-', _fold_latin(t)).strip('-')


def _prod_slug_base(it):
    nm = prod_title(it.get('brand', ''), it['name'])
    return _slugify(nm) or _slugify(it['name'])


# Два товара одной марки часто отличаются только объёмом («Herb & Mineral Mist»
# 60 и 120 ml). Объём идём в адрес обоим, а не одному: иначе адрес зависел бы
# от порядка строк в json и менялся бы при вставке новой позиции.
PROD_SLUG = {}
PROD_BY_SLUG = {}
# Позиции, которые внутри марки отличаются только объёмом: у них объём нельзя
# выбрасывать из заголовка — иначе два разных адреса получают один и тот же
# <title>, и Google считает их дублями.
PROD_VOL_KEY = set()
for _b in sorted({it.get('brand') for it in shop_items if it.get('brand')}):
    _rows = [x for x in shop_items if x.get('brand') == _b]
    _seen = {}
    for _it in _rows:
        _seen[_prod_slug_base(_it)] = _seen.get(_prod_slug_base(_it), 0) + 1
    _taken = set()
    for _it in _rows:
        _s = _prod_slug_base(_it)
        if _seen[_s] > 1:
            PROD_VOL_KEY.add(id(_it))
            _s = ('%s-%s' % (_s, _slugify(_it.get('volume') or ''))).strip('-')
        _n = 2
        while _s in _taken:
            _s = '%s-%d' % (_prod_slug_base(_it), _n)
            _n += 1
        _taken.add(_s)
        PROD_SLUG[id(_it)] = _s
        PROD_BY_SLUG[(brand_slug(_b), _s)] = _it


# Единицы пишем так же, как в объёме товара: по всему сайту стоит «ml»,
# и «250 ml» рядом с «за 100 мл» читалось бы как разные вещи.
UNIT_LBL = {
 'ru': ('за 100 ml', 'за 100 г'), 'uk': ('за 100 ml', 'за 100 г'),
 'cs': ('za 100 ml', 'za 100 g'), 'en': ('per 100 ml', 'per 100 g'),
 'es': ('por 100 ml', 'por 100 g'),
}


def vol_num(vol):
    """Объём числом в мл или граммах. None — если это не объём: ампулы,
    капсулы, наборы. Выдумывать для них цену за 100 мл нельзя."""
    m = re.search(r'(\d+(?:[.,]\d+)?)\s*(ml|мл|g|г|гр|l|л)\b', (vol or '').lower())
    if not m:
        return None
    n = float(m.group(1).replace(',', '.'))
    if m.group(2) in ('l', 'л'):
        n *= 1000
    return n if n > 0 else None


def unit_price(price, vol, lang, cur):
    """Цена за 100 мл или 100 г — чтобы банки разного объёма можно было
    сравнить. Там, где объём ровно 100, не пишем: это та же цена."""
    n = vol_num(vol)
    if not price or not n or abs(n - 100) < 0.01:
        return ''
    gram = bool(re.search(r'(g|г|гр)\b', (vol or '').lower())) \
        and not re.search(r'(ml|мл)\b', (vol or '').lower())
    per = int(round(float(price) / n * 100))
    return '%s %s %s' % (nbsp_num(str(per)), cur, UNIT_LBL[lang][1 if gram else 0])


def prod_has_page(it):
    """Страница товара заводится только там, где есть что на ней показать:
    фото или состав. Карточка без того и другого — пустая страница, Google
    такие не индексирует, а мы бы получили 358 адресов ни о чём."""
    if (it.get('brand') or '').lower() not in PROD_PAGE_BRANDS:
        return False
    return bool(it.get('img') or (it.get('ing') or {}).get('ru'))


def prod_rel(it):
    """Путь страницы товара относительно /<язык>/<город>/."""
    return '%s%s/%s/' % (REL['cosmetics'], brand_slug(it['brand']), PROD_SLUG[id(it)])


def city_products(city, brand=None):
    if city != 'prague':
        return []
    return [it for it in shop_items
            if prod_has_page(it) and (brand is None or it.get('brand') == brand)]


def cosmetics_hero_style():
    """Шапка магазина: своё фото витрины с домашним уходом, а не общий баннер.

    Один и тот же файл на каталоге и на страницах брендов — браузер берёт его
    из кэша, так что страницы брендов не тяжелеют. webp отдаём первым,
    jpg остаётся запасным для старых браузеров.
    """
    grad = ('linear-gradient(176deg,rgba(16,27,82,.86) 0%,'
            'rgba(16,27,82,.66) 42%,rgba(11,19,64,.72) 100%)')
    return (' style="background-image:%s,url(/assets/photos/hero-cosmetics.jpg);'
            'background-image:%s,image-set('
            "url(/assets/photos/hero-cosmetics.webp) type('image/webp'),"
            "url(/assets/photos/hero-cosmetics.jpg) type('image/jpeg'));"
            'background-position:center,50%% 74%%"' % (grad, grad))


def build_brand(lang, city, brand):
    """Страница одного бренда: по запросам «марка + город» ищут чаще всего."""
    st = studios[city]
    h = HERO[lang]; u = BRAND_UI[lang]; su = SHOP_UI[lang]
    cur = st['currency']
    cityname = st['city'].get(lang, st['city']['en'])
    items = [it for it in shop_items if it.get('brand') == brand]
    order = {c: n for n, c in enumerate(SHOP_CATS)}
    items.sort(key=lambda it: (0 if it.get('top') else 1, order.get(it['cat'], 9), it['price']))
    short = dict(SHOP_CAT_SHORT[lang])
    cards = ''.join(prod_card(head, lang, city, cur, n, short.get(head['cat'], ''), vs)
                    for n, (head, vs) in enumerate(vol_groups(items, city)))
    lead = u['lead'] % brand
    hero_style = cosmetics_hero_style()
    main = f"""
<section class="hero hero-sm has-img"{hero_style}><div class="wrap">
  <div class="kicker"><a href="/{lang}/{city}/{REL['cosmetics']}">{e(nav_label('cosmetics', lang))}</a> · {e(cityname)}</div>
  <h1>{e(brand)} — {e(u['buy'])}</h1>
  <p class="lead">{e(lead)}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
    <a class="btn btn-ghost" href="/{lang}/{city}/{REL['cosmetics']}">{e(u['all'])}</a>
  </div>
</div></section>

<section class="rose"><div class="wrap">
  <h2 class="shop-count">{e(u['items'])}: {len(items)}</h2>
  <div class="prods">{cards}</div>
</div></section>"""
    title = '%s — %s' % (brand, u['buy'])
    desc = lead
    return doc(lang, city, REL['cosmetics'] + brand_slug(brand) + '/', 'cosmetics',
               title, desc, main, other_rel=REL['cosmetics'], add_city=False,
               og_image='/assets/photos/hero-cosmetics.jpg',
               crumb=[(nav_label('cosmetics', lang), REL['cosmetics']),
                      (brand, REL['cosmetics'] + brand_slug(brand) + '/')])


def product_schema(lang, city, p, url_):
    """Разметка одного средства. У брендов из PRICE_HIDDEN_BRANDS договор с
    поставщиком запрещает публиковать цену и продавать через сайт — у них
    остаются название, марка и фото, без предложения и цены."""
    brand = p.get('brand', '')
    desc = (p.get('desc') or {}).get(lang) or (p.get('desc') or {}).get('ru', '')
    obj = {'@context': 'https://schema.org', '@type': 'Product',
           '@id': url_ + '#product', 'url': url_,
           'name': prod_full(brand, prod_name(p, lang))}
    if desc:
        obj['description'] = desc
    if brand:
        obj['brand'] = {'@type': 'Brand', 'name': brand}
    if p.get('img'):
        obj['image'] = BASE + '/assets/shop/' + p['img']
    if p.get('volume'):
        obj['size'] = p['volume']
    if p.get('priceHidden'):
        return jld(obj)
    obj['offers'] = {
        '@type': 'Offer', 'url': url_,
        'price': str(p['price']), 'priceCurrency': CUR_CODE[city],
        'availability': ('https://schema.org/PreOrder' if p.get('stock') == 'pre'
                         else 'https://schema.org/InStock'),
        'itemCondition': 'https://schema.org/NewCondition',
        'seller': {'@id': '%s/%s/%s/#business' % (BASE, lang, city)},
    }
    return jld(obj)


def build_product(lang, city, p):
    """Страница одного средства.

    Запросы вроде «jan marini duality» или «phytic serum alphascience» — это
    запросы одного флакона. До этого они приземлялись на страницу марки с
    четырьмя десятками средств подряд: показы были, кликов не было.
    """
    st = studios[city]
    hero = HERO[lang]; u = PROD_UI[lang]; ou = ORDER_UI[lang]
    bu = BRAND_UI[lang]; su = STOCK_UI[lang]
    brand = p['brand']
    name = prod_name(p, lang)
    full = prod_full(brand, name)
    vol = prod_vol(p.get('volume', '') or '', lang)
    cityname = st['city'].get(lang, st['city']['en'])
    desc = (p.get('desc') or {}).get(lang) or (p.get('desc') or {}).get('ru', '')
    lead = prod_for(prod_title(brand, name), desc)
    ing = (p.get('ing') or {}).get(lang) or (p.get('ing') or {}).get('ru', '')
    pre = p.get('stock') == 'pre'
    rel = prod_rel(p)
    url_ = '%s/%s/%s/%s' % (BASE, lang, city, rel)
    brel = REL['cosmetics'] + brand_slug(brand) + '/'

    price_txt = (('%s %s' % (p['price'], st['currency']))
                 if not p.get('priceHidden') else PRICE_ASK[lang])
    rows = [(u['brand'], brand)]
    if vol:
        rows.append((u['vol'], vol))
    rows.append((u['avail'], su['pre'] if pre else su['in']))
    unit = unit_price(p.get('price'), p.get('volume') or '', lang, st['currency']) \
        if not p.get('priceHidden') else ''
    rows.append((u['price'],
                 ((p['price'] and '%s %s' % (nbsp_num(str(p['price'])), st['currency']))
                  + (' · ' + unit if unit else ''))
                 if not p.get('priceHidden') else PRICE_ASK_SHORT[lang]))
    facts = ''.join('<div class="pd-row"><dt>%s</dt><dd>%s</dd></div>' % (e(a), e(b))
                    for a, b in rows)
    # Другие объёмы того же средства — отдельной строкой, а не вперемешку с
    # соседями по марке: человек, который пришёл за 50 мл, должен видеть, что
    # есть 200 мл, и сразу сколько они стоят.
    _nm = lambda x: re.sub(r'\s+', ' ', (x.get('name') or '').strip().lower())
    vsibs = sorted((x for x in city_products(city)
                    if x is not p and prod_has_page(x)
                    and (x.get('brand') or '').lower() == (brand or '').lower()
                    and _nm(x) == _nm(p)),
                   key=lambda x: vol_num(x.get('volume') or '') or 0)
    vol_line = ''
    if vsibs:
        vol_line = ('<p class="pd-vols-l">%s: %s</p>'
                    % (e(VOL_MORE[lang]),
                       ', '.join('<a href="/%s/%s/%s">%s</a>'
                                 % (lang, city, prod_rel(x),
                                    e(prod_vol(x.get('volume') or '', lang)
                                      + ((' — %s %s' % (nbsp_num(str(x['price'])), st['currency']))
                                         if x.get('price') and not x.get('priceHidden') else '')))
                                 for x in vsibs)))
    pic = ('<figure class="pd-pic"><img src="/assets/shop/%s" alt="%s" '
           'width="520" height="390"></figure>' % (e(p['img']), e(full))) if p.get('img') else ''
    label = full + ((', ' + vol) if vol else '')
    btn = su['btnPre'] if pre else ou['btn']
    terms = ''.join('<li>%s</li>' % e(t) for t in SHOP_TERMS[lang])
    terms_nav = terms_href_label(lang)

    ing_sec = ('<section class="tint"><div class="wrap"><div class="sec-head"><h2>%s</h2></div>'
               '<p>%s</p><p class="prod-note">%s</p></div></section>'
               % (e(u['ing']), e(ing), e(ou['full']))) if ing else ''

    # Соседи по марке: сначала средства того же назначения, потом остальные
    sibs = [x for x in city_products(city, brand) if x is not p]
    sibs.sort(key=lambda x: (0 if x.get('cat') == p.get('cat') else 1,
                             0 if x.get('top') else 1,
                             abs((x.get('price') or 0) - (p.get('price') or 0))))
    def _sib_label(x):
        t = prod_full(x['brand'], prod_name(x, lang))
        if id(x) in PROD_VOL_KEY and x.get('volume'):
            t += ', ' + prod_vol(x['volume'], lang)
        return t
    more = ''.join('<a href="/%s/%s/%s">%s</a>'
                   % (lang, city, prod_rel(x), e(_sib_label(x)))
                   for x in sibs[:6])
    more_sec = ('<section class="alt"><div class="wrap">'
                '<div class="sec-head"><h2>%s</h2></div><div class="more-list">%s</div>'
                '<p class="jr-back"><a href="/%s/%s/%s">%s</a></p>'
                '</div></section>'
                % (e(u['more']), more, lang, city, brel, e(u['all'] % brand))) if more else ''

    main = f"""
<section class="hero hero-sm has-img"{cosmetics_hero_style()}><div class="wrap">
  <div class="kicker"><a href="/{lang}/{city}/{REL['cosmetics']}">{e(nav_label('cosmetics', lang))}</a> · <a href="/{lang}/{city}/{brel}">{e(brand)}</a> · {e(cityname)}</div>
  <h1>{e(full)}</h1>
  <p class="lead">{e(lead)}</p>
</div></section>

<section class="rose"><div class="wrap">
  <div class="pd">
    {pic}
    <div>
      <dl class="pd-facts">{facts}</dl>
      <p class="pd-cta">{cart_btn(p, lang, city, big=True)}<a class="btn{' btn-ghost' if cart_btn(p, lang, city) else ' btn-gold'}" href="{e(order_href(city, lang, label, pre))}"
         target="_blank" rel="noopener">{e(btn)}</a></p>
      <h2 class="pd-th">{e(u['terms'])}</h2>
      <ul class="pd-terms">{terms}</ul>
      {vol_line}
    <p class="pd-terms-l"><a href="/{lang}/{city}/{REL['terms']}">{e(terms_nav)}</a></p>
    </div>
  </div>
</div></section>
{ing_sec}
<section><div class="wrap">
  <div class="sec-head"><h2>{e(u['pick'])}</h2><p>{e(u['picklead'])}</p></div>
  <p class="pd-cta"><a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(hero['cta'])}</a></p>
</div></section>
{more_sec}"""

    # Заголовок подбираем по длине, но у позиций, которые различаются только
    # объёмом, объём не выбрасываем ни на каком шаге.
    vkey = bool(vol) and id(p) in PROD_VOL_KEY
    cands = []
    if vol:
        cands.append('%s, %s — %s' % (full, vol, bu['buy']))
    if not vkey:
        cands.append('%s — %s' % (full, bu['buy']))
    if vol:
        cands.append('%s, %s' % (full, vol))
    if not vkey:
        cands.append(full)
    ttl = next((c for c in cands if len(c) <= 64), cands[-1])
    # В описании стоит полное название, а не одна марка: иначе у средств с
    # одинаковым назначением, объёмом и ценой описания совпадают дословно.
    d_ = '%s. %s%s. %s.' % (lead.rstrip('. '), full, (', ' + vol) if vol else '', price_txt)
    ship1 = SHOP_TERMS[lang][0].split('. ')[0].rstrip('.') + '.'
    if len(d_) + 1 + len(ship1) <= 158:
        d_ = d_ + ' ' + ship1
    return doc(lang, city, rel, 'cosmetics', ttl, d_, main,
               other_rel=REL['cosmetics'], add_city=False,
               og_image=('/assets/shop/' + p['img']) if p.get('img')
                        else '/assets/photos/hero-cosmetics.jpg',
               schema=product_schema(lang, city, p, url_),
               crumb=[(nav_label('cosmetics', lang), REL['cosmetics']),
                      (brand, brel), (full, rel)])


def build_cosmetics(lang, city):
    """Каталог домашнего ухода: линейка для тела + косметика для волос."""
    st = studios[city]
    h = HERO[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    hd = cosm['head'][lang]; cu = cosm['ui'][lang]; bt = cosm['bodyText'][lang]
    cur = st['currency']

    shop = shop_block(lang, city, cur)
    intro = f"""
<section class="tint"><div class="wrap">
  <div class="sec-head"><h2>{e(bt['title'])}</h2><p>{e(bt['desc'])}</p></div>
</div></section>""" if cosm['body'].get(city) else ''

    if city == 'prague':
        note = cu.get('note', '')
        # Косметолог для кожи, трихолог для волос: по одной кнопке половина
        # людей не поймёт, к кому им. Но четырьмя кнопками подряд эти ссылки
        # уводили каталог на полтора экрана вниз, поэтому они идут строкой
        # под кнопками, а не кнопками.
        def _spec(key, rel, label):
            return ('<a href="/%s/%s/%s/">%s</a>'
                    % (lang, city, rel, e(label))) if (
                        services.get(key, {}).get('page', {}).get(lang) and label) else ''
        _links = [x for x in (_spec('cosmetology', 'cosmetology', cu.get('pickCosm', '')),
                              _spec('trichology', 'trichology', cu.get('pickTrich', ''))) if x]
        cta_link = ('<p class="hero-spec">%s: %s</p>'
                    % (e(cu.get('pick', '')), ' · '.join(_links))) if _links else ''
    else:
        note = COSM_NOTE_ES[lang]
        cta_link = ''

    # На эту страницу приходят за средством. Раньше обе кнопки вели на запись,
    # и купить с верхнего экрана было нельзя — каталог идёт первым.
    # У Валенсии витрины нет, там кнопке вести некуда.
    shop_cta = ('<a class="btn btn-gold" href="#catalog">%s</a>'
                % e(cu.get('browse', '')) if city == 'prague' and cu.get('browse') else '')
    hero_style = cosmetics_hero_style()
    main = f"""
<section class="hero hero-sm has-img"{hero_style}><div class="wrap">
  <div class="kicker">{e(nav_label('cosmetics', lang))} · {e(cityname)}</div>
  <h1>{e(hd['h1'])}</h1>
  <p class="lead">{e(hd['lead'])}</p>
  <div class="cta-row">
    {shop_cta}<a class="btn {'btn-ghost' if shop_cta else 'btn-gold'}" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
  </div>
  {cta_link}
</div></section>
{quick_list(QUICK_SHOP[lang], lang)}
{intro}
{shop}
<section class="{'alt' if shop else ''}"><div class="wrap"><p class="note">{e(note)}</p></div></section>
"""
    title = '%s — %s, Hi Sisters Clinic' % (hd['h1'], cityname)
    # Где есть витрина — внизу предложение подбора, а не «первая консультация
    # бесплатно»: бесплатный первый визит про процедуры, а не про средства.
    return doc(lang, city, REL['cosmetics'], 'cosmetics', title, hd['lead'], main,
               og_image='/assets/photos/hero-cosmetics.jpg',
               band_html=shop_consult_band(lang, city) if cart_on(city) else '',
               schema=crumbs(lang, city, [(hd['h1'], REL['cosmetics'])])
                      + shop_schema(lang, city))


# ───────────────────────────────── о нас ─────────────────────────────────
def build_about(lang, city):
    """Кто мы, принципы, команда и как проходит курс."""
    st = studios[city]
    h = HERO[lang]; sec = SECTIONS[lang]; ab = ABOUT[lang]
    u_ab = pick(ui['about'], lang); u_hiw = pick(ui['howItWorks'], lang)
    cityname = st['city'].get(lang, st['city']['en'])

    # оценки Google идут сразу за первым абзацем и собираются из данных студий
    body = list(ab['paras'])
    body.insert(1, rating_sentence(lang))
    paras = ''.join('<p>%s</p>' % e(x) for x in body)
    stats = ''.join('<div><b>%s</b>%s</div>' % (e(n), e(t)) for n, t in ab['stats'])
    vals = icon_cards([(v['title'], v['desc']) for v in (u_ab.get('values') or [])], ICO_VALUES)
    mates = ''
    for m in city_team(city):
        nm = m['name'].get(lang) or m['name']['ru']
        img = m.get('img')
        ava = ('<img class="ava" src="/assets/team/%s" alt="%s" loading="lazy" width="200" height="200">'
               % (e(img), e(nm))) if img else \
              ('<div class="ava ava-let" aria-hidden="true">%s</div>' % e(nm.strip()[:1]))
        mates += f"""
      <article class="mate">
        {ava}
        <h3>{e(nm)}</h3>
        <div class="role">{e(m['role'].get(lang) or m['role']['ru'])}</div>
        <p>{e(m['desc'].get(lang) or m['desc']['ru'])}</p>
      </article>"""
    steps = ''.join('<div class="step"><div class="step-n">%s</div><h3>%s</h3><p>%s</p></div>'
                    % (e(s['n']), e(s['t']), e(s['d'])) for s in u_hiw.get('steps', []))

    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(nav_label('about', lang))} · {e(cityname)}</div>
  <h1>{e(ab['h1'])}</h1>
  <p class="lead">{e(ab['lead'])}</p>
</div></section>

<section class="alt"><div class="wrap">
  <div class="prose">{paras}</div>
  <div class="stats">{stats}</div>
</div></section>
{split_block('/assets/photos/glam.jpg', ab['h1'], SPLIT_ABOUT[lang][0], SPLIT_ABOUT[lang][1],
             SPLIT_ABOUT[lang][2], sec_class='tint')}

<section class="rose"><div class="wrap">
  <div class="sec-head"><h2>{e(u_ab.get('valuesTitle', sec['why']))}</h2></div>
  <div class="cards">{vals}</div>
</div></section>

<section class="alt"><div class="wrap">
  <div class="sec-head"><h2>{e(u_ab.get('teamTitle', sec['team']))}</h2></div>
  <div class="team">{mates}</div>
</div></section>

<section class="lilac"><div class="wrap">
  <div class="sec-head"><h2>{e(u_hiw.get('title',''))}</h2></div>
  <div class="steps">{steps}</div>
</div></section>
{article_block('choose', lang, 'tint')}
""" + reviews_block(lang, 3, alt=True, city=city)
    title = '%s — Hi Sisters Clinic' % ab['h1']
    return doc(lang, city, REL['about'], 'about', title, ab['lead'], main,
               schema=crumbs(lang, city, [(ab['h1'], REL['about'])])
                      + org_schema(lang, city) + team_schema(lang, city))


# ──────────────────────────────── контакты ────────────────────────────────
FAQ_PAGE = {
 'ru': {'h1': 'Вопросы и ответы',
        'lead': 'Всё, что чаще всего спрашивают перед первым визитом: про боль, число сеансов, '
                'подготовку, противопоказания и результат. Ответы — те же, что вы услышите на консультации.',
        'all': 'Подробнее об услуге'},
 'uk': {'h1': 'Запитання та відповіді',
        'lead': 'Усе, що найчастіше питають перед першим візитом: про біль, кількість сеансів, '
                'підготовку, протипоказання і результат. Відповіді — ті самі, що ви почуєте на консультації.',
        'all': 'Докладніше про послугу'},
 'cs': {'h1': 'Otázky a odpovědi',
        'lead': 'To, na co se ptáte nejčastěji před první návštěvou: bolest, počet sezení, '
                'příprava, kontraindikace a výsledek. Odpovědi jsou stejné, jaké uslyšíte na konzultaci.',
        'all': 'Více o službě'},
 'en': {'h1': 'Questions and answers',
        'lead': 'What people ask most before a first visit: pain, number of sessions, preparation, '
                'contraindications and results. The answers are the same ones you hear at a consultation.',
        'all': 'More about this service'},
 'es': {'h1': 'Preguntas y respuestas',
        'lead': 'Lo que más se pregunta antes de la primera visita: dolor, número de sesiones, '
                'preparación, contraindicaciones y resultados. Las respuestas son las mismas que '
                'escucharás en la consulta.',
        'all': 'Más sobre el servicio'},
}


# Заголовки вкладки для страниц, где название раздела само по себе ничего не говорит
# поиску: «Цены» и слоган про обучение не содержат слов, которые люди набирают.
SEO_TITLE = {
 'prices': {
  'prague': {'ru': 'Цены на эпиляцию и косметологию в Праге',
             'uk': 'Ціни на епіляцію та косметологію у Празі',
             'cs': 'Ceník epilace a kosmetologie v Praze',
             'en': 'Hair removal and skin care prices in Prague',
             'es': 'Precios de depilación y cosmetología en Praga'},
  'valencia': {'ru': 'Цены на эпиляцию в Валенсии',
               'uk': 'Ціни на епіляцію у Валенсії',
               'cs': 'Ceník epilace ve Valencii',
               'en': 'Hair removal prices in Valencia',
               'es': 'Precios de depilación en Valencia'}},
 'training': {
  'prague': {'ru': 'Обучение лазерной и электроэпиляции в Праге',
             'uk': 'Навчання лазерній та електроепіляції у Празі',
             'cs': 'Kurzy laserové a elektroepilace v Praze',
             'en': 'Laser and electrolysis courses in Prague',
             'es': 'Cursos de depilación láser y electrólisis en Praga'},
  'valencia': {'ru': 'Обучение лазерной и электроэпиляции в Валенсии',
               'uk': 'Навчання лазерній та електроепіляції у Валенсії',
               'cs': 'Kurzy laserové a elektroepilace ve Valencii',
               'en': 'Laser and electrolysis courses in Valencia',
               'es': 'Cursos de láser y electrólisis en Valencia'}},
 'faq': {
  'prague': {'ru': 'Вопросы об эпиляции и уходе за кожей в Праге',
             'uk': 'Питання про епіляцію та догляд за шкірою у Празі',
             'cs': 'Otázky o epilaci a péči o pleť v Praze',
             'en': 'Questions about hair removal and skin care in Prague',
             'es': 'Preguntas sobre depilación y cuidado facial'},
  'valencia': {'ru': 'Вопросы об эпиляции в Валенсии',
               'uk': 'Питання про епіляцію у Валенсії',
               'cs': 'Otázky o epilaci ve Valencii',
               'en': 'Questions about hair removal in Valencia',
               'es': 'Preguntas sobre depilación en Valencia'}},
}


def seo_title(key, city, lang, fallback):
    """Заголовок вкладки со словами, которые люди набирают в поиске.

    «Цены» и слоган про обучение сами по себе ничего поисковику не говорят.
    Марку дописываем коротко — длинный заголовок поиск всё равно обрежет."""
    t = ((SEO_TITLE.get(key) or {}).get(city) or {}).get(lang)
    return '%s — Hi Sisters' % t if t else fallback


PRICES_PAGE = {
 'ru': {'h1': 'Цены', 'kicker': 'Прайс',
        'lead': 'Весь наш прайс на одной странице: эпиляция, уход за кожей, трихология и курсы. '
                'Цены указаны за один сеанс, если рядом не написано иное.',
        'note': 'Точную стоимость курса называем на бесплатной консультации — после осмотра '
                'зоны и подбора параметров.'},
 'uk': {'h1': 'Ціни', 'kicker': 'Прайс',
        'lead': 'Увесь наш прайс на одній сторінці: епіляція, догляд за шкірою, трихологія та курси. '
                'Ціни вказані за один сеанс, якщо поруч не написано інше.',
        'note': 'Точну вартість курсу називаємо на безкоштовній консультації — після огляду '
                'зони та підбору параметрів.'},
 'cs': {'h1': 'Ceník', 'kicker': 'Ceník',
        'lead': 'Celý náš ceník na jedné stránce: epilace, péče o pleť, trichologie a kurzy. '
                'Ceny jsou za jedno ošetření, pokud není uvedeno jinak.',
        'note': 'Přesnou cenu kúry řekneme na bezplatné konzultaci — po prohlídce zóny '
                'a nastavení parametrů.'},
 'en': {'h1': 'Prices', 'kicker': 'Price list',
        'lead': 'The whole price list on one page: hair removal, skin care, trichology and courses. '
                'Prices are per session unless stated otherwise.',
        'note': 'The exact price of a course is given at the free consultation, after we look '
                'at the area and set the parameters.'},
 'es': {'h1': 'Precios', 'kicker': 'Tarifas',
        'lead': 'Todas nuestras tarifas en una página: depilación, cuidado de la piel, '
                'tricología y formación. Los precios son por sesión salvo que se indique otra cosa.',
        'note': 'El precio exacto de la pauta se dice en la consulta gratuita, después de ver '
                'la zona y ajustar los parámetros.'},
}


COMPARE_PAGE = {
 'ru': {'kicker': 'Сравнение',
        'q1': 'Когда лучше лазер', 'q2': 'Когда нужна электроэпиляция',
        'q3': 'Можно ли совмещать',
        'a3': 'Да, и чаще всего так и делаем: лазером снимаем основную массу тёмных волос, '
              'а электроэпиляцией закрываем то, что лазер не берёт — светлые, седые и пушковые. '
              'Какой порядок подойдёт именно вам, решаем на консультации.',
        'more': 'Подробнее о методе'},
 'uk': {'kicker': 'Порівняння',
        'q1': 'Коли краще лазер', 'q2': 'Коли потрібна електроепіляція',
        'q3': 'Чи можна поєднувати',
        'a3': 'Так, і найчастіше саме так і робимо: лазером знімаємо основну масу темного волосся, '
              'а електроепіляцією закриваємо те, що лазер не бере — світле, сиве й пушкове. '
              'Який порядок підійде саме вам, вирішуємо на консультації.',
        'more': 'Докладніше про метод'},
 'cs': {'kicker': 'Srovnání',
        'q1': 'Kdy je lepší laser', 'q2': 'Kdy je potřeba elektroepilace',
        'q3': 'Dá se to kombinovat',
        'a3': 'Ano, a většinou to tak děláme: laserem sundáme hlavní množství tmavých chloupků '
              'a elektroepilací dořešíme to, na co laser nestačí — světlé, šedivé a jemné chmýří. '
              'Jaké pořadí sedne vám, určíme na konzultaci.',
        'more': 'Více o metodě'},
 'en': {'kicker': 'Comparison',
        'q1': 'When laser is the better choice', 'q2': 'When electrolysis is needed',
        'q3': 'Can they be combined',
        'a3': 'Yes, and usually that is exactly what we do: the laser removes the bulk of the dark '
              'hair and electrolysis finishes what the laser cannot see — blond, grey and vellus hair. '
              'Which order suits you we decide at the consultation.',
        'more': 'More about the method'},
 'es': {'kicker': 'Comparativa',
        'q1': 'Cuándo conviene el láser', 'q2': 'Cuándo hace falta la electrólisis',
        'q3': 'Se pueden combinar',
        'a3': 'Sí, y normalmente es lo que hacemos: el láser quita el grueso del vello oscuro y la '
              'electrólisis termina lo que el láser no ve — rubio, canoso y vello fino. '
              'Qué orden te conviene lo decidimos en la consulta.',
        'more': 'Más sobre el método'},
}


# ───────────────────────── Подбор пакета на 3D-фигуре ─────────────────────────
# Фигура, раскладка подписей и сам движок перенесены с планшета клиники
# (assets/pkg/*). Цены и названия зон берутся ТОЛЬКО из нашего прайса —
# поэтому разъехаться с /prices/ они не могут. Соответствие «строка прайса →
# часть модели» задано по русской подписи: языковые массивы в группе
# параллельны, значит номер строки у всех языков один.
PKG_VER = '1'

PKG_FACE_PARTS = {'forehead', 'brows', 'eyes', 'nose', 'cheeks', 'upper_lip',
                  'lips', 'chin', 'jaw', 'sideburns', 'face_full', 'scalp'}

PKG_PART = {
    # тело, женский прайс
    'Подмышки': 'underarms', 'Глубокое бикини': 'bikini_deep',
    'Частичное бикини': 'bikini_classic', 'Классическое бикини': 'bikini_classic',
    'Голени с коленями': 'shins', 'Голени с коленями и пальцами': 'shins',
    'Ноги полностью': 'legs_full', 'Бёдра полностью': 'thighs', 'Бёдра': 'thighs',
    'Бёдра, задняя часть': 'thighs_back',
    'Руки по локоть': 'forearms', 'Руки полностью': 'arms_full',
    'Ареолы': 'areola', 'Белая линия живота': 'abdomen_line', 'Ягодицы': 'buttocks',
    'Лицо (1 зона)': 'face_full', 'Задняя часть шеи': 'neck_back',
    # тело, мужской прайс
    'Плечи': 'shoulders', 'Грудь': 'chest', 'Торс полностью': 'chest',
    'Живот полностью': 'abdomen', 'Лопатки': 'back', 'Спина полностью': 'back',
    'Поясница': 'lower_back', 'Тотальное бикини': 'bikini_deep',
    'Бикини полностью': 'bikini_deep', 'Шея полностью': 'neck',
    # лицо
    'Межбровье': 'brows', 'Зона лба': 'forehead', 'Зона щёк': 'cheeks',
    'Бакенбарды': 'sideburns', 'Нижняя челюсть': 'jaw',
    'Верхняя губа': 'upper_lip', 'Подбородок': 'chin',
    # «Половина бедра» и «Половина шеи» (Валенсия) намеренно не сопоставлены:
    # таких частей на модели нет, и гадать за прайс нельзя. Они видны в списке.
}

# из каких зон состоит готовый комплекс — по русской подписи комплекса
PKG_BUNDLE = {
    'Подмышки + глубокое бикини': ['underarms', 'bikini_deep'],
    'Подмышки + глубокое бикини + ноги полностью': ['underarms', 'bikini_deep', 'legs_full'],
    'Подмышки + глубокое бикини + голени с коленями': ['underarms', 'bikini_deep', 'shins'],
    'Подмышки + глубокое бикини + голени': ['underarms', 'bikini_deep', 'shins'],
    'Лоб + межбровье': ['forehead', 'brows'],
    'Верхняя губа + подбородок + нижняя челюсть': ['upper_lip', 'chin', 'jaw'],
    'Щёки + бакенбарды': ['cheeks', 'sideburns'],
    'Всё лицо (без шеи)': ['forehead', 'brows', 'cheeks', 'sideburns', 'jaw',
                           'upper_lip', 'chin'],
}

# какие группы прайса собираются в фигуру: (женские, мужские, лицо, комплексы тела, комплексы лица)
PKG_GROUPS = {
    'prague':   {'f': ['laserWomen'], 'm': ['laserMen', 'menFaceItems'],
                 'bundles': {'f': ['complexes'], 'm': ['menFacePackages']}},
    'valencia': {'f': ['laserWomenEs'], 'm': ['laserMenEs'],
                 'bundles': {'f': ['laserPackagesEs'], 'm': []}},
}

PKG_UI = {
 'ru': {'h1': 'Соберите свой пакет',
        'lead': 'Коснитесь зоны на фигуре — она попадёт в пакет, и вы сразу увидите сумму. '
                'Готовые комплексы уже со скидкой.',
        'women': 'Женщинам', 'men': 'Мужчинам',
        'front': 'Спереди', 'back': 'Сзади', 'face': 'Лицо', 'list': 'Списком',
        'laser': 'Лазер', 'electro': 'Электроэпиляция',
        'yourPackage': 'Ваш пакет', 'emptyHint': 'Пока пусто. Выберите зоны на фигуре или откройте список.',
        'remove': 'убрать', 'perSession': 'За сеанс', 'asBundle': 'Комплексом',
        'readyMade': 'Готовые комплексы', 'book': 'Записаться с этим пакетом',
        'exactAtConsult': 'Точное число сеансов и итоговую сумму называем на бесплатной консультации — до того, как вы заплатите.',
        'electroByTime': 'Электроэпиляция считается по времени работы, а не по зонам:',
        'min': 'мин',
        'elOnlyTag': 'только электро',
        'elOnlyNote': 'Лицо женщинам мы делаем только электроэпиляцией — переключила направление.',
        'waText': 'Здравствуйте! Собрала пакет на сайте: {what}. Ориентировочно {sum}. Хочу записаться.'},
 'uk': {'h1': 'Зберіть свій пакет',
        'lead': 'Торкніться зони на фігурі — вона потрапить у пакет, і ви одразу побачите суму. '
                'Готові комплекси вже зі знижкою.',
        'women': 'Жінкам', 'men': 'Чоловікам',
        'front': 'Спереду', 'back': 'Ззаду', 'face': 'Обличчя', 'list': 'Списком',
        'laser': 'Лазер', 'electro': 'Електроепіляція',
        'yourPackage': 'Ваш пакет', 'emptyHint': 'Поки порожньо. Оберіть зони на фігурі або відкрийте список.',
        'remove': 'прибрати', 'perSession': 'За сеанс', 'asBundle': 'Комплексом',
        'readyMade': 'Готові комплекси', 'book': 'Записатися з цим пакетом',
        'exactAtConsult': 'Точну кількість сеансів і підсумкову суму називаємо на безкоштовній консультації — до того, як ви заплатите.',
        'electroByTime': 'Електроепіляція рахується за часом роботи, а не за зонами:',
        'min': 'хв',
        'elOnlyTag': 'тільки електро',
        'elOnlyNote': 'Обличчя жінкам ми робимо лише електроепіляцією — перемкнула напрямок.',
        'waText': 'Вітаю! Зібрала пакет на сайті: {what}. Орієнтовно {sum}. Хочу записатися.'},
 'cs': {'h1': 'Sestavte si balíček',
        'lead': 'Dotkněte se zóny na postavě — přidá se do balíčku a hned uvidíte částku. '
                'Hotové balíčky jsou už se slevou.',
        'women': 'Pro ženy', 'men': 'Pro muže',
        'front': 'Zepředu', 'back': 'Zezadu', 'face': 'Obličej', 'list': 'Seznamem',
        'laser': 'Laser', 'electro': 'Elektroepilace',
        'yourPackage': 'Váš balíček', 'emptyHint': 'Zatím prázdné. Vyberte zóny na postavě nebo otevřete seznam.',
        'remove': 'odebrat', 'perSession': 'Za sezení', 'asBundle': 'Jako balíček',
        'readyMade': 'Hotové balíčky', 'book': 'Objednat se s tímto balíčkem',
        'exactAtConsult': 'Přesný počet sezení a konečnou částku řekneme na bezplatné konzultaci — dřív, než zaplatíte.',
        'electroByTime': 'Elektroepilace se počítá podle času práce, ne podle zón:',
        'min': 'min',
        'elOnlyTag': 'jen elektroepilace',
        'elOnlyNote': 'Obličej ženám děláme výhradně elektroepilací — přepnuli jsme směr.',
        'waText': 'Dobrý den! Sestavila jsem si na webu balíček: {what}. Orientačně {sum}. Chci se objednat.'},
 'en': {'h1': 'Build your package',
        'lead': 'Tap a zone on the figure — it goes into the package and you see the amount at once. '
                'Ready-made sets already include the discount.',
        'women': 'For women', 'men': 'For men',
        'front': 'Front', 'back': 'Back', 'face': 'Face', 'list': 'As a list',
        'laser': 'Laser', 'electro': 'Electrolysis',
        'yourPackage': 'Your package', 'emptyHint': 'Empty so far. Pick zones on the figure or open the list.',
        'remove': 'remove', 'perSession': 'Per session', 'asBundle': 'As a set',
        'readyMade': 'Ready-made sets', 'book': 'Book with this package',
        'exactAtConsult': 'The exact number of sessions and the final amount are named at the free consultation — before you pay.',
        'electroByTime': 'Electrolysis is priced by working time, not by zones:',
        'min': 'min',
        'elOnlyTag': 'electrolysis only',
        'elOnlyNote': 'For women we treat the face with electrolysis only — switched over for you.',
        'waText': 'Hello! I put together a package on your site: {what}. Around {sum}. I would like to book.'},
 'es': {'h1': 'Arma tu paquete',
        'lead': 'Toca una zona de la figura: entra en el paquete y ves el importe al instante. '
                'Los paquetes ya hechos llevan el descuento incluido.',
        'women': 'Para mujeres', 'men': 'Para hombres',
        'front': 'De frente', 'back': 'De espaldas', 'face': 'Rostro', 'list': 'En lista',
        'laser': 'Láser', 'electro': 'Electrólisis',
        'yourPackage': 'Tu paquete', 'emptyHint': 'De momento vacío. Elige zonas en la figura o abre la lista.',
        'remove': 'quitar', 'perSession': 'Por sesión', 'asBundle': 'Como paquete',
        'readyMade': 'Paquetes ya hechos', 'book': 'Reservar con este paquete',
        'exactAtConsult': 'El número exacto de sesiones y el importe final se dicen en la consulta gratuita, antes de que pagues.',
        'electroByTime': 'La electrólisis se cobra por tiempo de trabajo, no por zonas:',
        'min': 'min',
        'elOnlyTag': 'solo electrólisis',
        'elOnlyNote': 'En mujeres tratamos el rostro solo con electrólisis — hemos cambiado de método.',
        'waText': '¡Hola! He armado un paquete en la web: {what}. Alrededor de {sum}. Quiero reservar.'},
}

PKG_LOC = {'ru': 'ru-RU', 'uk': 'uk-UA', 'cs': 'cs-CZ', 'en': 'en-GB', 'es': 'es-ES'}


def pkg_rows(group, lang):
    """Строки группы прайса на нужном языке; порядок у всех языков один."""
    g = prices['groups'].get(group)
    if not g:
        return []
    return (g.get(lang) if isinstance(g, dict) else g) or []


def pkg_zones(city, sex, lang):
    """Зоны одной фигуры: id, часть модели, название на языке страницы, цена."""
    out, seen = [], set()
    cfg = PKG_GROUPS.get(city)
    if not cfg:
        return out
    for group in cfg[sex]:
        ru = pkg_rows(group, 'ru')
        loc = pkg_rows(group, lang) or ru
        for i, r in enumerate(ru):
            part = PKG_PART.get(r.get('label', ''))
            price = r.get('price')
            if price is None:
                continue
            zid = '%s-%d' % (group, i)
            if zid in seen:
                continue
            seen.add(zid)
            lab = (loc[i].get('label') if i < len(loc) else None) or r.get('label', '')
            z = {'id': zid, 'title': lab, 'price': price}
            if part:
                z['part'] = part
                # лицо считаем лицевой зоной: по нему сцена решает, показывать бюст
                if part in PKG_FACE_PARTS:
                    z['area'] = 'face'
                    # правило клиники: женское лицо лазером не делаем вообще,
                    # только электроэпиляция. Строку прайса не трогаем — убираем
                    # лишь возможность выбрать её как лазерную зону.
                    if sex == 'f':
                        z['elOnly'] = 1
            out.append(z)
    return out


def pkg_bundles(city, sex, lang, zones):
    """Готовые комплексы. `was` берём из прайса, а если его нет — считаем
    по сумме зон, из которых комплекс состоит: придумывать «старую цену» нельзя."""
    cfg = PKG_GROUPS.get(city)
    if not cfg:
        return []
    by_part = {}
    for z in zones:
        by_part.setdefault(z.get('part'), z['id'])
    out = []
    for group in cfg['bundles'].get(sex, []):
        ru = pkg_rows(group, 'ru')
        loc = pkg_rows(group, lang) or ru
        for i, r in enumerate(ru):
            parts = PKG_BUNDLE.get(r.get('label', ''))
            if not parts:
                continue
            ids = [by_part.get(p) for p in parts]
            if not all(ids):
                continue
            now = r.get('now', r.get('price'))
            if now is None:
                continue
            was = r.get('was')
            if was is None:
                pz = {z['id']: z for z in zones}
                was = sum(pz[q]['price'] for q in ids)
            if was <= now:
                continue
            lab = (loc[i].get('label') if i < len(loc) else None) or r.get('label', '')
            out.append({'id': '%s-%d' % (group, i), 'title': lab,
                        'was': was, 'now': now, 'zones': ids})
    return out


def pkg_electro(city, lang):
    """Электроэпиляция считается по времени — отдаём пакеты, а не цену зоны."""
    group = 'electroPackages' if city == 'prague' else 'electroEs'
    ru, loc = pkg_rows(group, 'ru'), pkg_rows(group, lang)
    packs = []
    for i, r in enumerate(ru):
        lab = r.get('label', '')
        mins = re.search(r'(\d+)\s*(?:мин|min)', lab)
        if not mins or r.get('price') is None:
            continue
        area = 'face' if ('Лицо' in lab or 'лица' in lab) else 'body'
        packs.append({'minutes': int(mins.group(1)), 'price': r['price'], 'area': area})
    packs.sort(key=lambda p: (p['area'], p['minutes']))
    return packs


def pkg_data(lang, city):
    st = studios[city]
    ui = PKG_UI[lang]
    sets = {'laser': {}, 'electro': {}}
    bundles = []
    for sex in ('f', 'm'):
        zs = pkg_zones(city, sex, lang)
        if not zs:
            continue
        sets['laser'][sex] = zs
        bundles += pkg_bundles(city, sex, lang, zs)
        # для электро те же зоны, но без цены: платится время
        sets['electro'][sex] = [{k: v for k, v in z.items() if k != 'price'} for z in zs]
    sets['electro']['packages'] = pkg_electro(city, lang)
    if not sets['laser']:
        return None
    return {'lang': lang, 'loc': PKG_LOC[lang], 'cur': ('Kč' if city == 'prague' else '€'),
            'phone': re.sub(r'\D', '', st.get('phone', '')),
            'course': PKG_COURSE[lang], 'ui': ui, 'sets': sets, 'bundles': bundles}


PKG_COURSE = {
 'ru': 'Курс обычно 6–10 сеансов, интервал между ними растёт с 2 до 6 месяцев.',
 'uk': 'Курс зазвичай 6–10 сеансів, інтервал між ними зростає з 2 до 6 місяців.',
 'cs': 'Kúra je obvykle 6–10 sezení, interval mezi nimi se prodlužuje ze 2 na 6 měsíců.',
 'en': 'A course is usually 6–10 sessions, with the interval growing from 2 to 6 months.',
 'es': 'La pauta suele ser de 6–10 sesiones, con el intervalo creciendo de 2 a 6 meses.',
}


def build_package(lang, city):
    data = pkg_data(lang, city)
    if not data:
        return None
    ui = PKG_UI[lang]
    v = '?v=' + PKG_VER
    body = (
      '<div class="wrap">'
      '<h1>%s</h1><p class="lead">%s</p>'
      '<link rel="stylesheet" href="/assets/pkg/picker.css%s">'
      '<div id="pk" data-view="front" data-dir="laser">'
      '<div class="pk-main">'
      '<div id="pk-stage" role="img" aria-label="%s"></div>'
      '<div class="pk-bar pk-sexes">'
      '<button type="button" data-sex="f" aria-pressed="true">%s</button>'
      '<button type="button" data-sex="m" aria-pressed="false">%s</button>'
      '</div>'
      '<div class="pk-bar pk-modes">'
      '<button type="button" data-mode="front" aria-pressed="true">%s</button>'
      '<button type="button" data-mode="back" aria-pressed="false">%s</button>'
      '<button type="button" data-mode="face" aria-pressed="false">%s</button>'
      '<button type="button" data-mode="list" aria-pressed="false">%s</button>'
      '</div>'
      '<div class="pk-bar pk-dirs">'
      '<button type="button" data-dir="laser" aria-pressed="true">%s</button>'
      '<button type="button" data-dir="electro" aria-pressed="false">%s</button>'
      '</div>'
      '<p id="pk-note" class="pk-note" role="status" hidden></p>'
      '<div id="pk-list" hidden></div>'
      '</div>'
      '<aside id="pk-rail"></aside>'
      '</div></div>'
    ) % (e(ui['h1']), e(ui['lead']), v, e(ui['h1']),
         e(ui['women']), e(ui['men']),
         e(ui['front']), e(ui['back']), e(ui['face']), e(ui['list']),
         e(ui['laser']), e(ui['electro']))

    boot = ('<script>window.HS_PKG=%s;</script>'
            '<script type="importmap">{"imports":{"three":"/assets/pkg/three.module.js"}}</script>'
            '<script type="module" src="/assets/pkg/picker.js%s"></script>'
            ) % (json.dumps(data, ensure_ascii=False, separators=(',', ':')), v)

    main = '<main id="main">' + body + boot + '</main>'
    title = ui['h1']
    desc = ui['lead']
    return doc(lang, city, REL['package'], 'services', title, desc, main,
               noindex=True,
               crumb=[(nav_label('services', lang), REL['services']),
                      (ui['h1'], REL['package'])])


def build_compare_page(lang, city):
    """«Лазер или электроэпиляция» отдельной страницей.

    Это запрос, с которого начинают выбор, и именно его задают ассистентам.
    Таблица и факты — те же, что на страницах услуг."""
    if 'laser' not in services or 'electro' not in services:
        return None
    if city not in services['laser']['cities'] or city not in services['electro']['cities']:
        return None
    lpg = services['laser']['page'].get(lang)
    epg = services['electro']['page'].get(lang)
    if not lpg or not epg:
        return None
    cp = COMPARE_PAGE[lang]
    st = studios[city]
    h = HERO[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    cols = compare['cols'][lang]
    head = ''.join('<th%s>%s</th>' % (' class="cmp-k"' if i == 0 else '', e(c))
                   for i, c in enumerate(cols))
    body = ''.join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td></tr>'
                   % (e(r[lang][0]), e(r[lang][1]), e(r[lang][2])) for r in compare['rows'])
    lq = (services['laser'].get('quick') or {}).get(lang) or []
    eq = (services['electro'].get('quick') or {}).get(lang) or []
    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(cp['kicker'])} · {e(cityname)}</div>
  <h1>{e(compare['title'][lang])}</h1>
  <p class="lead">{e(compare['lead'][lang])}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
    <span class="free">{e(h['free'])}</span>
  </div>
</div></section>

<section class="dark"><div class="wrap">
  <div class="cmp-wrap"><table class="cmp"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>
</div></section>

<section class="tint"><div class="wrap arts">
  <div class="art art-img">
    <h2>{e(cp['q1'])}</h2>
    <div class="art-row"><div class="art-tx">
      <ul>{''.join('<li>%s</li>' % e(x) for x in lq)}</ul>
      <div class="more-list"><a href="/{lang}/{city}/laser/">{e(cp['more'])}</a></div>
    </div>{follicles_svg(lang, 'laser')}</div>
  </div>
  <div class="art art-img">
    <h2>{e(cp['q2'])}</h2>
    <div class="art-row"><div class="art-tx">
      <ul>{''.join('<li>%s</li>' % e(x) for x in eq)}</ul>
      <div class="more-list"><a href="/{lang}/{city}/electro/">{e(cp['more'])}</a></div>
    </div>{follicles_svg(lang, 'electro')}</div>
  </div>
</div></section>

<section><div class="wrap arts"><div class="art">
  <h2>{e(cp['q3'])}</h2><p>{e(cp['a3'])}</p>
</div></div></section>
"""
    title = '%s — %s, Hi Sisters Clinic' % (compare['title'][lang], cityname)
    desc = clip_desc(compare['lead'][lang])
    qa = [{'q': cp['q3'] + '?', 'a': cp['a3']}]
    sch = faq_schema(qa)
    return doc(lang, city, REL['compare'], 'services', title, desc, main, schema=sch,
               crumb=[(SERVICES_PAGE[lang]['h1'], REL['services']),
                      (compare['title'][lang], REL['compare'])])


def price_offers(lang, city, url):
    """Прайс в разметке: конкретные цены, а не «от».

    Ассистенты и поиск отвечают на «сколько стоит» только тогда, когда цена
    лежит в данных, а не картинкой в таблице. Берём ровно те строки, где цена —
    число: «по договорённости» и диапазоны в разметку не идут.
    """
    cur = CUR_CODE.get(city) or studios[city]['currency']
    cats = []
    for grp in pgroups(city, lang):
        g = prices['groups'].get(grp) or {}
        rows = g.get(lang) or g.get('ru') or []
        t_ = (PGROUP_TITLE.get(grp) or {}).get(lang, grp)
        if t_ == '—':
            continue
        offers = []
        for r in rows:
            if not _vis(r) or r.get('ask'):
                continue
            v = r.get('now') or r.get('price')
            if not isinstance(v, (int, float)):
                continue
            nm = (r.get('label') or '').strip()
            if not nm:
                continue
            offers.append({'@type': 'Offer', 'name': nm, 'price': str(int(v)),
                           'priceCurrency': cur, 'url': url,
                           'availability': 'https://schema.org/InStock',
                           'seller': {'@id': '%s/%s/%s/#business' % (BASE, lang, city)}})
        if offers:
            cats.append({'@type': 'OfferCatalog', 'name': t_, 'itemListElement': offers})
    if not cats:
        return ''
    return jld({'@context': 'https://schema.org', '@type': 'OfferCatalog',
                '@id': url + '#prices',
                'name': '%s — %s' % (PRICES_PAGE[lang]['h1'],
                                     studios[city]['city'].get(lang, studios[city]['city']['en'])),
                'url': url, 'inLanguage': lang,
                'provider': {'@id': '%s/%s/%s/#business' % (BASE, lang, city)},
                'itemListElement': cats})


PJUMP_LBL = {'ru': 'Разделы прайса', 'uk': 'Розділи прайсу', 'cs': 'Sekce ceníku',
             'en': 'Price list sections', 'es': 'Secciones de la tarifa'}


def build_prices_page(lang, city):
    """Весь прайс города одной страницей: «сколько стоит» — самый частый вопрос,
    и отвечать на него лучше отдельным адресом, а не куском другой страницы."""
    st = studios[city]
    pp = PRICES_PAGE[lang]
    h = HERO[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    tables = ''
    groups = 0
    jump = []
    for grp in pgroups(city, lang):
        rows = price_rows(grp, city, lang, order=False, link='page')
        if not rows:
            continue
        t_ = (PGROUP_TITLE.get(grp) or {}).get(lang, grp)
        if t_ == '—':
            continue
        groups += 1
        # якорь от ключа группы, а не от перевода: ссылка на раздел одна на всех языках
        gid = 'g-' + re.sub(r'[^a-z0-9]+', '-', grp.lower()).strip('-')
        jump.append((gid, t_))
        tables += ('<h2 class="ptab-h" id="%s">%s</h2><div class="ptable">%s</div>'
                   % (gid, e(t_), rows))
    if not groups:
        return None
    # в прайсе больше десятка разделов: без перехода по ним это длинная прокрутка
    jumpbar = ''
    if len(jump) > 3:
        jumpbar = ('\n<nav class="pjump" aria-label="%s"><div class="wrap">%s</div></nav>\n'
                   % (e(PJUMP_LBL[lang]),
                      ''.join('<a class="chip" href="#%s">%s</a>' % (gid, e(t))
                              for gid, t in jump)))
    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(pp['kicker'])} · {e(cityname)}</div>
  <h1>{e(pp['h1'])} — {e(cityname)}</h1>
  <p class="lead">{e(pp['lead'])}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
    <span class="free">{e(h['free'])}</span>
  </div>
</div></section>
{jumpbar}
<section class="tint"><div class="wrap">{tables}
  <p class="note">{e(pp['note'])}</p>
</div></section>
"""
    title = seo_title('prices', city, lang,
                      '%s %s — Hi Sisters Clinic' % (pp['h1'], IN_CITY[city][lang]))
    desc = clip_desc(pp['lead'])
    sch = (crumbs(lang, city, [(pp['h1'], REL['prices'])])
           + price_offers(lang, city, '%s/%s/%s/%s' % (BASE, lang, city, REL['prices'])))
    return doc(lang, city, REL['prices'], 'services', title, desc, main, schema=sch)


def build_faq_page(lang, city):
    """Все вопросы и ответы города на одном адресе.

    Текст тот же, что на страницах услуг: отдельная страница нужна, чтобы на неё
    можно было сослаться, и чтобы поиск и ассистенты видели блок вопросов целиком.
    """
    st = studios[city]
    fp = FAQ_PAGE[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    h = HERO[lang]
    blocks = ''
    all_qa = []
    for key, svc in services.items():
        if key == 'cosmetics' or city not in svc['cities']:
            continue
        pg = svc['page'].get(lang)
        if not pg or not pg.get('faq'):
            continue
        title = pg.get('title') or (svc['card'].get(lang) or svc['card']['ru'])['title']
        items = ''
        for f in pg['faq']:
            q, a = f.get('q'), f.get('a')
            if not q or not a:
                continue
            all_qa.append({'q': q, 'a': a})
            items += ('<details class="qa"><summary>%s</summary><p>%s</p></details>'
                      % (e(q), e(a)))
        if not items:
            continue
        blocks += ('\n<section class="alt"><div class="wrap">'
                   '<div class="sec-head"><h2>%s</h2></div>%s'
                   '<div class="more-list"><a href="/%s/%s/%s/">%s</a></div>'
                   '</div></section>' % (e(title), items, lang, city, key, e(fp['all'])))
    if not all_qa:
        return None
    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(fp['h1'])} · {e(cityname)}</div>
  <h1>{e(fp['h1'])}</h1>
  <p class="lead">{e(fp['lead'])}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
    <span class="free">{e(h['free'])}</span>
  </div>
</div></section>
{blocks}
"""
    title = seo_title('faq', city, lang,
                      '%s — %s, Hi Sisters Clinic' % (fp['h1'], cityname))
    desc = clip_desc(fp['lead'])
    sch = (faq_schema(all_qa)
           + crumbs(lang, city, [(fp['h1'], REL['faq'])]))
    return doc(lang, city, REL['faq'], 'services', title, desc, main, schema=sch)


def build_contacts(lang, city):
    """Обе студии на одной странице: адрес, часы, телефон, запись."""
    st = studios[city]
    cp = CONTACTS_PAGE[lang]
    u_ct = pick(ui['contacts'], lang)
    cityname = st['city'].get(lang, st['city']['en'])
    order = [city] + [c for c in CITIES if c != city]

    cards = ''
    for cc in order:
        s = studios[cc]
        nm = s['city'].get(lang, s['city']['en'])
        igs = ''.join('<a href="https://www.instagram.com/%s" target="_blank" rel="noopener">@%s</a> '
                      % (ig, ig) for ig in s.get('instagram', []))
        cards += f"""
      <div class="studio">
        <h2>{e(nm)}</h2>
        <dl>
          <dt>{e(u_ct.get('addressLabel','Адрес'))}</dt><dd>{e(s['address'])}</dd>
          <dt>{e(cp['hours'])}</dt><dd>{e((s.get('hours') or {}).get(lang,''))}</dd>
          <dt>{e(u_ct.get('phoneLabel','Телефон'))}</dt><dd><a href="tel:{ s['phone'].replace(' ','')}">{e(s['phone'])}</a></dd>
          <dt>{e(MAIL_LBL[lang])}</dt><dd><a href="mailto:{s.get('email','')}">{e(s.get('email',''))}</a></dd>
          <dt>Instagram</dt><dd>{igs}</dd>
        </dl>
        <div class="smap"><iframe title="{e(nm)}" loading="lazy" referrerpolicy="no-referrer-when-downgrade"
          src="https://www.google.com/maps?q={quote(s['address'])}&z=16&hl={lang}&output=embed"></iframe></div>
        <div class="studio-cta">
          <a class="btn btn-gold" href="/{lang}/{cc}/booking/" data-book="{cc}">{e(cp['book'])}</a>
          {'<a class="btn btn-ghost btn-sm" href="' + s['maps'] + '" target="_blank" rel="noopener">' + e(cp['route']) + '</a>' if s.get('maps') else ''}
        </div>
      </div>"""

    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(nav_label('contacts', lang))} · {e(cityname)}</div>
  <h1>{e(cp['h1'])}</h1>
  <p class="lead">{e(cp['lead'])}</p>
</div></section>

<section class="rose"><div class="wrap">
  <div class="studios">{cards}</div>
</div></section>
"""
    title = '%s — Hi Sisters Clinic %s' % (cp['h1'], cityname)
    # во вступлении названы оба города, поэтому у Праги и Валенсии получалось
    # одинаковое описание в поиске — дописываем адрес той студии, чья это страница
    desc = '%s %s: %s.' % (cp['lead'].rstrip(), cityname, st['address'])
    sch = jld(biz_schema(lang, city)) + crumbs(lang, city, [(cp['h1'], REL['contacts'])])
    return doc(lang, city, REL['contacts'], 'contacts', title, desc, main, schema=sch)



def build_booking(lang, city):
    """Форма записи встроена в страницу: клиент не уходит с сайта."""
    st = studios[city]
    bp = BOOKPAGE[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    igs = ig_main(city, lang)
    url = widget_url(city, lang)
    ln = BOOK_LANGNOTE.get(lang) if city == 'prague' else None
    langnote = ('<p class="note booknote booklang">%s %s</p>' % (e(ln), wa_btn(lang, city))) if ln else ''

    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(bp['h1'])} · {e(cityname)}</div>
  <h1>{e(bp['h1'])}</h1>
  <p class="lead">{e(bp['lead'])}</p>
</div></section>

<section class="tint"><div class="wrap">
  {langnote}
  <div class="bookwrap">
    <iframe id="bookframe" class="bookframe" src="{url}" title="{e(bp['frame'])}"
            allow="payment" referrerpolicy="no-referrer-when-downgrade"></iframe>
  </div>
  <script>
  /* Форма записи живёт на чужом домене, внутрь неё мы не видим. Но когда человек
     кликает в неё, окно теряет фокус, а активным элементом становится сам iframe —
     это и есть сигнал «начал заполнять». Дальше воронку видно только в CleverBox. */
  (function(){{
    var f=document.getElementById('bookframe'), sent=false;
    if(!f||typeof gtag!=='function') return;
    addEventListener('blur',function(){{
      if(sent||document.activeElement!==f) return;
      sent=true;
      gtag('event','booking_form_start',{{studio:document.body.dataset.city,
                                         lang:document.documentElement.lang}});
    }});
  }})();
  </script>
  <p class="note booknote">{e(bp['fallback'])}
    <a href="tel:{ st['phone'].replace(' ','')}">{e(st['phone'])}</a>
    {'· <a href="https://www.instagram.com/' + igs + '" target="_blank" rel="noopener">@' + e(igs) + '</a>' if igs else ''}
    · <a href="{url}" target="_blank" rel="noopener">{e(bp['newtab'])}</a>
  </p>
</div></section>
"""
    title = '%s — %s, Hi Sisters Clinic' % (bp['h1'], cityname)
    return doc(lang, city, REL['booking'], 'booking', title, bp['lead'], main,
               with_band=False, noindex=True)



def video_src(obj):
    """Видео берём из данных: либо файл в assets, либо ссылка на YouTube или Vimeo."""
    v = obj.get('video') if isinstance(obj, dict) else None
    return v if isinstance(v, str) and v else (v or {}).get('src') if isinstance(v, dict) else None


def proc_photo(it, lang):
    """Фото процедуры под шапкой. Есть не у всех — как и видео: ставим
    только там, где снимок действительно показывает эту процедуру."""
    f = it.get('photo')
    if not f:
        return ''
    alt = (it.get('photoAlt') or {}).get(lang) or it['title'][lang]
    return ('<section class="proc-pix"><div class="wrap"><figure>'
            '<img src="/assets/proc/%s" alt="%s" width="960" height="720" '
            'loading="lazy" decoding="async"></figure></div></section>'
            % (e(f), e(alt)))


def video_block(obj, lang, title=''):
    """Видео процедуры фоном блока: играет само, без звука, поверх — заголовок.

    Ролик с YouTube или Vimeo фоном не поставить, поэтому для него остаётся
    обычная врезка с рамкой.
    """
    v = obj.get('video') if isinstance(obj, dict) else None
    if not v:
        return ''
    src = v if isinstance(v, str) else v.get('src', '')
    poster = '' if isinstance(v, str) else v.get('poster', '')
    cap = '' if isinstance(v, str) else ((v.get('title') or {}).get(lang, '') if isinstance(v.get('title'), dict) else v.get('title', ''))
    note = '' if isinstance(v, str) else ((v.get('note') or {}).get(lang, '') if isinstance(v.get('note'), dict) else v.get('note', ''))
    if not src:
        return ''
    if 'youtube.com' in src or 'youtu.be' in src or 'vimeo.com' in src:
        media = ('<div class="vframe"><iframe src="%s" title="%s" loading="lazy" '
                 'allow="accelerometer; autoplay; clipboard-write; encrypted-media; picture-in-picture" '
                 'allowfullscreen></iframe></div>' % (e(src), e(cap or title)))
        head = ('<div class="sec-head"><h2>%s</h2></div>' % e(cap)) if cap else ''
        return '<section class="alt"><div class="wrap">%s%s</div></section>' % (head, media)
    por = (not isinstance(v, str)) and v.get('layout') == 'portrait'
    video = ('<video muted loop playsinline autoplay preload="none" aria-hidden="true" tabindex="-1"'
             ' data-vband="%s"%s></video>'
             % (e(src), (' poster="%s"' % e(poster)) if poster else ''))
    txt = ('<div>%s%s</div>' if por else '%s%s') % (
        ('<h2>%s</h2>' % e(cap)) if cap else '',
        ('<p>%s</p>' % e(note)) if note else '')
    inner = ('<span class="vb-bg" aria-hidden="true"></span>'
             '<div class="wrap">%s%s</div>') % (txt, video) if por else \
            '%s<div class="wrap">%s</div>' % (video, txt)
    return ('\n<section class="vband%s"%s>%s</section>'
            % (' vband-por' if por else '',
               (' style="background-image:url(%s)"' % e(poster)) if poster else '',
               inner))


def hero_video(obj):
    """Фоновое видео в шапке: без звука, с повтором, с резервным кадром."""
    v = obj.get('heroVideo') if isinstance(obj, dict) else None
    if not v:
        return ''
    src = v if isinstance(v, str) else v.get('src', '')
    poster = '' if isinstance(v, str) else v.get('poster', '')
    if not src:
        return ''
    return ('<video class="hero-v" autoplay muted loop playsinline preload="none"%s>'
            '<source src="%s" type="video/mp4"></video>'
            '<span class="hero-v-tint" aria-hidden="true"></span>'
            % ((' poster="%s"' % e(poster)) if poster else '', e(src)))


BA_UI = {'ru': ('До', 'После'), 'uk': ('До', 'Після'), 'cs': ('Před', 'Po'),
         'en': ('Before', 'After'), 'es': ('Antes', 'Después')}


def before_after(r, lang):
    """Фото до и после, если они приложены к отзыву."""
    b, a = r.get('before'), r.get('after')
    if not b or not a:
        return ''
    t1, t2 = BA_UI[lang]
    return ('<div class="ba">'
            '<figure><img src="%s" alt="%s" loading="lazy"><figcaption>%s</figcaption></figure>'
            '<figure><img src="%s" alt="%s" loading="lazy"><figcaption>%s</figcaption></figure>'
            '</div>' % (e(b), e(t1), e(t1), e(a), e(t2), e(t2)))


def review_video(r):
    """Видеоотзыв: без звука, по клику — со звуком через стандартные элементы управления."""
    v = r.get('video')
    if not v:
        return ''
    poster = (' poster="%s"' % e(r['poster'])) if r.get('poster') else ''
    return ('<video class="rev-v" controls preload="none"%s><source src="%s" type="video/mp4"></video>'
            % (poster, e(v)))


def review_card(r, lang):
    src = r.get('source', 'Google')
    return ('<figure class="rev"><div class="stars">★★★★★</div>%s%s<p>%s</p><cite>%s · %s</cite></figure>'
            % (before_after(r, lang), review_video(r),
               e(r['text'].get(lang) or r['text']['ru']), e(r['name']), e(src)))


def service_reviews(key, city, lang, proc=None):
    """Отзывы об этой услуге в этом городе; на странице процедуры — только о ней."""
    items = (svc_reviews['items'].get(key) or {}).get(city) or []
    if proc:
        items = [r for r in items if r.get('proc') == proc]
    if not items:
        return ''
    cards = ''.join(review_card(r, lang) for r in items)
    return ('<section><div class="wrap">'
            '<div class="sec-head"><h2>%s</h2></div><div class="revs">%s</div>'
            '</div></section>' % (e(svc_reviews['sectionTitle'][lang]), cards))


# ─────────────────────── отдельная страница услуги ───────────────────────
QUICK_LABEL = {'ru': 'Коротко', 'uk': 'Коротко', 'cs': 'Stručně',
               'en': 'In short', 'es': 'En resumen'}


QUICK_TRAIN = {
 'ru': ['Курсы лазерной и электроэпиляции: теория, практика на моделях, европейский диплом.',
        'Очные курсы от 1 до 5 дней в Праге и Валенсии, есть онлайн-теория с доступом на 6 месяцев.',
        'После курса остаётся поддержка: разбор сложных случаев и ответы на вопросы.'],
 'uk': ['Курси лазерної та електроепіляції: теорія, практика на моделях, європейський диплом.',
        'Очні курси від 1 до 5 днів у Празі та Валенсії, є онлайн-теорія з доступом на 6 місяців.',
        'Після курсу залишається підтримка: розбір складних випадків і відповіді на запитання.'],
 'cs': ['Kurzy laserové epilace a elektroepilace: teorie, praxe na modelech, evropský diplom.',
        'Prezenční kurzy od 1 do 5 dnů v Praze a ve Valencii, online teorie s přístupem na 6 měsíců.',
        'Po kurzu zůstává podpora: rozbor složitých případů a odpovědi na dotazy.'],
 'en': ['Courses in laser hair removal and electrolysis: theory, practice on models, a European diploma.',
        'In-person courses of 1 to 5 days in Prague and Valencia, plus online theory with 6 months of access.',
        'Support continues after the course: we go through difficult cases and answer questions.'],
 'es': ['Cursos de depilación láser y electrólisis: teoría, práctica con modelos y diploma europeo.',
        'Cursos presenciales de 1 a 5 días en Praga y Valencia, y teoría online con 6 meses de acceso.',
        'El apoyo sigue después del curso: revisamos casos difíciles y respondemos dudas.'],
}

QUICK_SHOP = {
 'ru': ['Профессиональные средства, которыми мы работаем на приёме: уход для кожи и для волос.',
        'Подбираем после консультации, а не продаём «на всякий случай».',
        'Что есть в наличии — помечено в карточке; остальное привозим под заказ.'],
 'uk': ['Професійні засоби, якими ми працюємо на прийомі: догляд для шкіри та для волосся.',
        'Добираємо після консультації, а не продаємо «про всяк випадок».',
        'Що є в наявності — позначено в картці; решту привозимо на замовлення.'],
 'cs': ['Profesionální přípravky, se kterými pracujeme při ošetření: péče o pleť i o vlasy.',
        'Vybíráme po konzultaci, neprodáváme „pro jistotu“.',
        'Co je skladem, je označené v kartě; ostatní vozíme na objednávku.'],
 'en': ['The professional products we use in treatments: skin care and hair care.',
        'We choose them after a consultation, we do not sell “just in case”.',
        'What is in stock is marked on the card; the rest we bring to order.'],
 'es': ['Los productos profesionales que usamos en los tratamientos: cuidado de la piel y del cabello.',
        'Los elegimos tras una consulta, no vendemos «por si acaso».',
        'Lo que hay en stock está marcado en la ficha; el resto lo traemos por encargo.'],
}


def quick_list(items, lang, extra_line=None):
    """Тот же блок «коротко», но из готового списка строк."""
    items = list(items or [])
    if extra_line:
        items = items + [extra_line]
    if not items:
        return ''
    return ('\n<section class="tint"><div class="wrap"><div class="quick">'
            '<h2>%s</h2><ul>%s</ul></div></div></section>'
            % (e(QUICK_LABEL[lang]), ''.join('<li>%s</li>' % e(x) for x in items)))


def quick_block(svc, lang, price):
    """Короткий ответ в начале страницы: три факта и цена.

    Это первое, что читают и человек, который торопится, и поисковый
    ассистент: такие абзацы цитируют целиком, в отличие от длинного текста.
    """
    items = list((svc.get('quick') or {}).get(lang) or [])
    if not items:
        return ''
    if price:
        items = items + ['%s. %s.' % (price[0].upper() + price[1:], HERO[lang]['free'])]
    return ('\n<section class="tint"><div class="wrap"><div class="quick">'
            '<h2>%s</h2><ul>%s</ul></div></div></section>'
            % (e(QUICK_LABEL[lang]), ''.join('<li>%s</li>' % e(x) for x in items)))


def build_service(lang, city, key):
    st = studios[city]; h = HERO[lang]; sec = SECTIONS[lang]
    svc = services[key]
    pg = svc['page'].get(lang) or svc['page'].get('ru')
    card = svc['card'].get(lang) or svc['card'].get('ru')
    cityname = st['city'].get(lang, st['city']['en'])
    other = 'valencia' if city == 'prague' else 'prague'
    price = group_from(SERVICE_GROUP.get(city, {}).get(key, ''), city, lang)
    # в другом городе этой услуги может не быть — тогда ведём на его главную
    other_rel = (key + '/') if (other in svc['cities'] and svc['page'].get(lang)) else ''

    blocks = sections_html(pg.get('sections', []), lang)

    # аппарат упоминаем в конце текста услуги; если к нему приложено видео —
    # выносим в отдельный блок, где этот ролик идёт фоном
    equip_band = ''
    for it in equip['items']:
        if it.get('service') == key and city in it['cities']:
            if it.get('video'):
                v = dict(it['video'])
                v.setdefault('title', it['title'])
                v.setdefault('note', it['desc'])
                equip_band = video_block({'video': v}, lang)
            else:
                blocks += ('<div class="art"><p class="note"><b>%s.</b> %s</p></div>'
                           % (e(it['title'][lang]), e(it['desc'][lang])))
            break

    faqs = ''.join('<details><summary>%s</summary><div class="ans">%s</div></details>'
                   % (e(f['q']), e(f['a'])) for f in pg.get('faq', []))
    faq_block = ('<section class="lilac"><div class="wrap"><div class="sec-head"><h2>%s</h2></div>'
                 '<div class="faq">%s</div></div></section>' % (e(pg.get('faqTitle', '')), faqs)) if faqs else ''

    ptab, extra = '', ''
    if proc_list(key, city, lang):
        # раздел с описанными процедурами: прайс разложен по подразделам,
        # названия ведут к описанию ниже на странице
        extra = proc_price_tables(key, city, lang)
    else:
        ptab = price_rows(SERVICE_GROUP.get(city, {}).get(key, ''), city, lang,
                          order=False, link='page')
        for xg in (SERVICE_EXTRA.get(key) or []):
            if xg in LANG_SKIP.get(lang, set()):
                continue
            xr = price_rows(xg, city, lang, order=False)
            if xr:
                extra += ('<h3 class="ptab-h">%s</h3><div class="ptable">%s</div>'
                          % (e((PGROUP_TITLE.get(xg) or {}).get(lang, xg)), xr))
    # у страницы может не быть своей группы цен — тогда показываем только дополнительные
    price_block = ('<section class="dark"><div class="wrap"><div class="sec-head"><h2>%s</h2></div>'
                   '%s%s'
                   '<div class="more-list"><a href="/%s/%s/services/#prices">%s</a></div>'
                   '</div></section>'
                   % (e(sec['prices']),
                      ('<div class="ptable">%s</div>' % ptab) if ptab else '',
                      extra, lang, city, e(sec['allPrices']))) if (ptab or extra) else ''

    methods_block = article_block('methods', lang) if key in ('laser', 'electro') else ''

    # другие услуги города — чтобы со страницы было куда идти
    # со страницы лазера ведём на зоны — это основные поисковые запросы
    zone_links = ''
    if key == 'laser':
        zone_links = ''.join('<a href="/%s/%s/laser/%s/">%s</a>'
                             % (lang, city, zk, e((zones[zk].get(lang) or zones[zk]['ru'])['title']))
                             for zk in zones if zones[zk]['rows'].get(city))

    sib = [k for k, v in services.items()
           if k != key and city in v['cities'] and v['page'].get(lang)]
    sib_links = ''.join('<a href="/%s/%s/%s/">%s</a>'
                        % (lang, city, k, e((services[k]['card'].get(lang) or {}).get('title', '')))
                        for k in sib)
    # со страницы услуги всегда есть куда идти: сравнение, прайс и вопросы
    sib_links += ('<a href="/%s/%s/%s">%s</a>' % (lang, city, REL['prices'], e(nav_label('prices', lang)))
                  + '<a href="/%s/%s/%s">%s</a>' % (lang, city, REL['faq'], e(nav_label('faq', lang))))
    if key in ('laser', 'electro'):
        sib_links = ('<a href="/%s/%s/%s">%s</a>' % (lang, city, REL['compare'],
                                                     e(compare['title'][lang])) + sib_links)

    svc_split = ''
    if key == 'cosmetology':
        svc_split = split_block('/assets/photos/exoskin.jpg', card['title'], SPLIT_COSM[lang][0],
                                SPLIT_COSM[lang][1], sec_class='tint', rev=True)

    hv = hero_video(svc)
    hi = svc.get('heroImage') or ''
    if hv:
        # под видео кладём его же первый кадр: он виден, пока видео грузится,
        # и остаётся, если браузер не играет видео (экономия трафика, «меньше движения»)
        hvp = svc.get('heroVideo')
        hi = (hvp.get('poster') or '') if isinstance(hvp, dict) else ''
    hero_style = ('' if not hi else
                  ' style="background-image:linear-gradient(176deg,rgba(16,27,82,.86) 0%,'
                  'rgba(16,27,82,.66) 42%,rgba(11,19,64,.72) 100%),url(' + e(hi) + ')"')
    # Статьи журнала по теме услуги. Без этих ссылок журнал стоит островом:
    # на каждую статью ведёт только её оглавление, и краулер добирается до них
    # в последнюю очередь. Ссылка со страницы услуги — это и подсказка клиенту,
    # и путь внутрь для поисковика.
    SVC_ARTS = {
        'laser': ['skolko-seansov-i-interval', 'gormonalnyj-rost-volos',
                  'beremennost-i-gv'],
        'electro': ['elektroepilyaciya-podrobno', 'svetlye-sedye-ryzhie-volosy',
                    'gormonalnyj-rost-volos'],
        'trichology': ['trihologiya-kogda-idti'],
        'cosmetology': ['kosmetolog-ili-vrach', 'akne-chto-rabotaet',
                        'pigmentaciya-pochemu-vozvrashchaetsya'],
    }
    want = SVC_ARTS.get(key, [])
    if want:
        by_slug = { x['slug']: x for x in jr_arts(city)}
        for sl in want:
            a_ = by_slug.get(sl)
            if a_:
                sib_links += ('<a href="/%s/%s/%s%s/">%s</a>'
                              % (lang, city, REL['journal'], sl,
                                 e(jr_text(a_, lang)['title'])))

    main = f"""
<section class="hero hero-sm{' has-v' if hv else ''}{' has-img' if hero_style else ''}"{hero_style}>{hv}<div class="wrap">
  <div class="kicker"><a href="/{lang}/{city}/services/">{e(nav_label('services', lang))}</a> · {e(cityname)}</div>
  <h1>{e((pg.get('title') or card['title']) + ' ' + IN_CITY[city][lang])}</h1>
  <p class="lead">{e(pg.get('intro') or card['desc'])}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
    {wa_btn(lang, city, pg.get('title') or card['title'])}
    {'<span class="fact"><b>' + e(price) + '</b></span>' if price else ''}
    <span class="free">{e(h['free'])}</span>
  </div>
</div></section>
{quick_block(svc, lang, price)}
{consult_block(lang, city, key) if key in ('laser', 'electro') else ''}
{blocks}
{compare_block(key, lang)}
{svc_split}
{equip_band}
{methods_block}
{video_block(svc, lang, card['title'])}
{gallery_block(svc, lang, card['title'])}
{results_block(key, lang)}
{price_block}
{faq_block}

{service_reviews(key, city, lang)}
<section><div class="wrap">
  <div class="sec-head"><h2>{e(sec['other'])}</h2></div>
  <div class="more-list">{zone_links}{sib_links}</div>
</div></section>
"""
    # заголовок для поиска можно задать отдельно: в выдаче важны слова, которые ищут
    title = (pg['seoTitle'].replace('{city}', cityname)
                              .replace('{in_city}', IN_CITY[city][lang]) if pg.get('seoTitle')
             else '%s — %s, Hi Sisters Clinic' % (pg.get('title') or card['title'], cityname))
    # intro — это ещё и видимый лид на странице, поэтому под выдачу держим
    # отдельное seoDesc: там зоны, цена и бесплатная консультация, то есть то,
    # ради чего в поиске кликают. Нет seoDesc — остаётся прежнее поведение.
    desc = (pg.get('seoDesc') or pg.get('intro') or card['desc'])[:300]
    # {in_city}/{city} в seoDesc — чтобы город стоял внутри фразы. Иначе with_city
    # допишет «Studio v Praze.» в конец и ради места срежет последнее предложение,
    # а это как раз призыв на бесплатную консультацию.
    desc = desc.replace('{in_city}', IN_CITY[city][lang]).replace('{city}', cityname)
    nm = pg.get('title') or card['title']
    sch = (service_schema(lang, city, key, price_min(SERVICE_GROUP.get(city, {}).get(key, ''), lang))
           + faq_schema(pg.get('faq', [])))
    return doc(lang, city, key + '/', 'services', title, desc, main,
               other_rel=other_rel, schema=sch, og_image=svc.get('heroImage'),
               reviewed=key in REVIEWED_SERVICES,
               crumb=[(SERVICES_PAGE[lang]['h1'], REL['services']), (nm, key + '/')],
               langs=[l for l in LANGS if svc['page'].get(l)])



# ───────── отдельная страница процедуры: /<язык>/<город>/<услуга>/<процедура>/ ─────────
def build_proc(lang, city, it):
    """Своя страница процедуры — такую ссылку можно отправить клиенту."""
    st = studios[city]; h = HERO[lang]; sec = SECTIONS[lang]; u = PROC_UI[lang]
    key = it['service']
    svc = services[key]
    card = svc['card'].get(lang) or svc['card'].get('ru')
    pg = svc['page'].get(lang) or svc['page'].get('ru')
    cityname = st['city'].get(lang, st['city']['en'])
    title_ = it['title'][lang]
    lead = (it.get('lead') or {}).get(lang, '')
    rows = ''
    g = {} if it['group'] in PRICE_HIDDEN else (prices['groups'].get(it['group']) or {})
    rr = g.get(lang) or g.get('ru') or []
    for i in it['rows']:
        if i < len(rr) and _vis(rr[i]):
            rows += ('<div class="prow"><span>%s</span><span>%s</span></div>'
                     % (e(rr[i]['label']), e(row_val(rr[i], city, lang))))
    price_block = ('<section class="tint"><div class="wrap"><div class="sec-head"><h2>%s</h2></div>'
                   '<div class="ptable">%s</div>'
                   '<div class="more-list"><a href="/%s/%s/%s/">%s</a></div>'
                   '</div></section>' % (e(sec['prices']), rows, lang, city, key,
                                         e(u['back']))) if rows else ''
    sib = [x for x in proc_list(key, city, lang) if x['slug'] != it['slug'] and x['sub'] == it['sub']]
    if not sib:
        sib = [x for x in proc_list(key, city, lang) if x['slug'] != it['slug']][:6]
    sib_links = ''.join('<a href="/%s/%s/%s">%s</a>' % (lang, city, proc_rel(x), e(x['title'][lang]))
                        for x in sib)
    # Статьи, которые ведут на эту процедуру. Раньше карточка процедуры давала
    # ссылку только на журнал целиком, и связь «текст ↔ услуга» рвалась.
    _arts = [a_ for a_ in JR_BY_REF.get('%s/%s' % (key, it['slug']), [])
             if city in (a_.get('cities') or [])][:2]
    jr_links_html = ''.join(
        '<a href="/%s/%s/%s%s/">%s</a>'
        % (lang, city, REL['journal'], a_['slug'], e(jr_text(a_, lang)['title']))
        for a_ in _arts)
    jr_block = ('<section><div class="wrap"><div class="sec-head"><h2>%s</h2></div>'
                '<div class="more-list">%s</div></div></section>'
                % (e(journal['ui'][lang]['nav']), jr_links_html)) if jr_links_html else ''
    faqs = ''.join('<details><summary>%s</summary><div class="ans">%s</div></details>'
                   % (e(f['q']), e(f['a'])) for f in (it.get('faq') or {}).get(lang, []))
    faq_block = ('<section class="lilac"><div class="wrap"><div class="sec-head"><h2>%s</h2></div>'
                 '<div class="faq">%s</div></div></section>'
                 % (e(pg.get('faqTitle', '')), faqs)) if faqs else ''
    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker"><a href="/{lang}/{city}/{key}/">{e(card['title'])}</a> · {e(cityname)}</div>
  <h1>{e(title_)}</h1>
  <p class="lead">{e(lead)}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
    {wa_btn(lang, city, title_)}
    {'<span class="fact"><b>' + e(proc_meta(it, city, lang)) + '</b></span>' if proc_meta(it, city, lang) else ''}
    <span class="free">{e(h['free'])}</span>
  </div>
</div></section>

{proc_photo(it, lang)}
<section><div class="wrap arts"><div class="art">{proc_body(it, lang, 'h2')}</div></div></section>
{video_block(it, lang, title_)}
{price_block}
{service_reviews(key, city, lang, proc=it['slug'])}
{faq_block}
<section class="alt"><div class="wrap">
  <div class="sec-head"><h2>{e(u['other'])}</h2></div>
  <div class="more-list">{sib_links}<a href="/{lang}/{city}/{key}/">{e(u['back'])}</a></div>
</div></section>
{jr_block}
"""
    desc = (lead or '')[:300]
    sch = faq_schema((it.get('faq') or {}).get(lang, []))
    return doc(lang, city, proc_rel(it), 'services',
               '%s — %s, Hi Sisters Clinic' % (title_, cityname), desc, main,
               other_rel='', schema=sch, reviewed=key in REVIEWED_SERVICES,
               crumb=[(SERVICES_PAGE[lang]['h1'], REL['services']),
                      (card['title'], key + '/'), (title_, proc_rel(it))],
               langs=[l for l in LANGS if (it.get('title') or {}).get(l)])


# ───────────── страницы под запросы по зонам: /<язык>/<город>/laser/<зона>/ ─────────────
ZONE_GROUP = {'prague': 'laserWomen', 'valencia': 'laserWomenEs'}
ZONE_UI = {
 'ru': {'other': 'Другие зоны', 'all': 'Весь прайс на лазер', 'price': 'Цены на эту зону'},
 'uk': {'other': 'Інші зони', 'all': 'Весь прайс на лазер', 'price': 'Ціни на цю зону'},
 'cs': {'other': 'Další zóny', 'all': 'Celý ceník laseru', 'price': 'Ceny za tuto zónu'},
 'en': {'other': 'Other areas', 'all': 'Full laser price list', 'price': 'Prices for this area'},
 'es': {'other': 'Otras zonas', 'all': 'Tarifa completa del láser', 'price': 'Precios de esta zona'},
}


def zone_rows(city, lang, key):
    """Строки прайса именно этой зоны: берём по номеру, порядок во всех языках один."""
    gname = zone_group(key, city)
    grp = prices['groups'].get(gname) or {}
    rows = grp.get(lang) or grp.get('ru') or []
    cur = studios[city]['currency']
    out, vals = '', []
    for i in zones[key]['rows'].get(city, []):
        if i >= len(rows):
            continue
        r = rows[i]
        v = r.get('now') or r.get('price')
        n = _num(r)
        if n:
            vals.append(n)
        out += ('<div class="prow"><span>%s</span><span>%s</span></div>'
                % (e(r['label']), e(v if isinstance(v, str) else '%s %s' % (v, cur))))
    return out, (min(vals) if vals else None)


def build_zone(lang, city, key):
    st = studios[city]; h = HERO[lang]; z = zones[key]
    t = z.get(lang) or z['ru']
    ui_z = ZONE_UI[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    title_city = '%s %s' % (t['title'], IN_CITY[city][lang])
    table, pmin = zone_rows(city, lang, key)
    price = ('%s %d %s' % (PRICE_FROM[lang], pmin, st['currency'])) if pmin else None

    arts = ''.join('<div class="art"><h2>%s</h2><p>%s</p></div>' % (e(a), e(b))
                   for a, b in t['sections'])
    faqs = ''.join('<details><summary>%s</summary><div class="ans">%s</div></details>'
                   % (e(q), e(a)) for q, a in t['faq'])
    sibs = ''.join('<a href="/%s/%s/laser/%s/">%s</a>'
                   % (lang, city, k, e((zones[k].get(lang) or zones[k]['ru'])['title']))
                   for k in zones if k != key)

    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker"><a href="/{lang}/{city}/laser/">{e(services['laser']['card'].get(lang, services['laser']['card']['ru'])['title'])}</a> · {e(cityname)}</div>
  <h1>{e(title_city)}</h1>
  <p class="lead">{e(t['intro'])}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(h['cta'])}</a>
    {'<span class="fact"><b>' + e(price) + '</b></span>' if price else ''}
    <span class="free">{e(h['free'])}</span>
  </div>
</div></section>
{quick_block(services['laser'], lang, price)}
<section><div class="wrap arts">{arts}</div></section>
{video_block(z, lang, title_city)}

{'<section class="tint"><div class="wrap"><div class="sec-head"><h2>' + e(ui_z['price']) + '</h2></div><div class="ptable">' + table + '</div><div class="more-list"><a href="/' + lang + '/' + city + '/laser/">' + e(ui_z['all']) + '</a></div></div></section>' if table else ''}

{'<section><div class="wrap"><div class="sec-head"><h2>' + e(pick(ui['faq'], lang).get('title', '')) + '</h2></div><div class="faq">' + faqs + '</div></div></section>' if faqs else ''}

<section class="alt"><div class="wrap">
  <div class="sec-head"><h2>{e(ui_z['other'])}</h2></div>
  <div class="more-list">{sibs}<a href="/{lang}/{city}/{REL['compare']}">{e(compare['title'][lang])}</a><a href="/{lang}/{city}/{REL['prices']}">{e(nav_label('prices', lang))}</a><a href="/{lang}/{city}/{REL['faq']}">{e(nav_label('faq', lang))}</a></div>
</div></section>
"""
    sch = (service_schema(lang, city, 'laser', pmin)
           + faq_schema([{'q': q, 'a': a} for q, a in t['faq']]))
    # Search Console: по запросам вроде «laserová epilace podpaží» и «laserova epilace
    # nohou» зонные страницы стоят на 1,5–1,7 и не получают ни одного клика. Заголовок
    # запрос повторяет, а в описании нет ни цены, ни бесплатной консультации — то есть
    # нет повода выбрать нас среди соседей по выдаче. Дописываем и то, и другое.
    zdesc = t['intro'].rstrip()
    # Google показывает около 160 знаков. Цена и консультация стоят в конце,
    # поэтому длинный лид режем по границе предложения — иначе в выдаче
    # обрывается ровно то, ради чего человек и кликает.
    tail_len = len(CONSULT[lang]['fly']) + len(VENUE_WORD[city][lang]) + len(IN_CITY[city][lang]) + 22
    if len(zdesc) + tail_len > 170:
        cut = zdesc[:170 - tail_len]
        end = max(cut.rfind('. '), cut.rfind('! '), cut.rfind('? '))
        zdesc = cut[:end + 1] if end > 24 else cut.rstrip() + '…'
    if pmin:
        # «od 1700 Kč» в выдаче читается хуже, чем «od 1 700 Kč»
        pf = PRICE_FROM[lang]
        zdesc += ' %s%s %s %s.' % (pf[0].upper(), pf[1:],
                                   format(pmin, ',d').replace(',', ' '), st['currency'])
    zdesc += ' %s — %s %s.' % (CONSULT[lang]['fly'], VENUE_WORD[city][lang].lower(), IN_CITY[city][lang])
    return doc(lang, city, 'laser/%s/' % key, 'services',
               '%s — Hi Sisters Clinic' % title_city, zdesc, main, schema=sch,
               crumb=[(SERVICES_PAGE[lang]['h1'], REL['services']),
                      (services['laser']['card'].get(lang, services['laser']['card']['ru'])['title'], 'laser/'),
                      (t['title'], 'laser/%s/' % key)])


# ──────────────────────────────── обучение ────────────────────────────────
COURSE_UI = {
 'ru': {'about': 'О курсе', 'prog': 'Программа курса', 'incl': 'Что входит',
        'trainer': 'Ведёт', 'format': 'Формат', 'price': 'Стоимость',
        'options': 'Варианты обучения', 'save': 'экономия', 'old': 'вместо',
        'until': 'Предложение действует до', 'back': 'Все курсы', 'other': 'Другие курсы',
        'page': 'Страница курса'},
 'uk': {'about': 'Про курс', 'prog': 'Програма курсу', 'incl': 'Що входить',
        'trainer': 'Веде', 'format': 'Формат', 'price': 'Вартість',
        'options': 'Варіанти навчання', 'save': 'економія', 'old': 'замість',
        'until': 'Пропозиція діє до', 'back': 'Усі курси', 'other': 'Інші курси',
        'page': 'Сторінка курсу'},
 'cs': {'about': 'O kurzu', 'prog': 'Program kurzu', 'incl': 'Co je v ceně',
        'trainer': 'Vede', 'format': 'Formát', 'price': 'Cena',
        'options': 'Varianty kurzu', 'save': 'úspora', 'old': 'místo',
        'until': 'Nabídka platí do', 'back': 'Všechny kurzy', 'other': 'Další kurzy',
        'page': 'Stránka kurzu'},
 'en': {'about': 'About the course', 'prog': 'Course programme', 'incl': 'What is included',
        'trainer': 'Taught by', 'format': 'Format', 'price': 'Price',
        'options': 'Training options', 'save': 'you save', 'old': 'instead of',
        'until': 'Offer valid until', 'back': 'All courses', 'other': 'Other courses',
        'page': 'Course page'},
 'es': {'about': 'Sobre el curso', 'prog': 'Programa del curso', 'incl': 'Qué incluye',
        'trainer': 'Imparte', 'format': 'Formato', 'price': 'Precio',
        'options': 'Opciones de formación', 'save': 'ahorras', 'old': 'en vez de',
        'until': 'Oferta válida hasta', 'back': 'Todos los cursos', 'other': 'Otros cursos',
        'page': 'Página del curso'},
}


def course_item(cid, lang):
    items = { i['id']: i for i in (courses['items'].get(lang) or courses['items']['ru'])}
    return items.get(cid)


def course_detail(cid, lang):
    d = courses['details'].get(cid) or {}
    return d.get(lang) or d.get('ru') or {}


def course_field(it, key, city):
    """Значение поля курса с учётом города: цена и формат у Праги и Валенсии
    различаются, поэтому рядом с `price` может лежать `priceBy: {город: ...}`."""
    by = it.get(key + 'By')
    if isinstance(by, dict) and by.get(city):
        return by[city]
    return it.get(key) or ''


def course_price(it, lang, city='prague'):
    """Цена курса: со старой ценой, экономией и сроком действия, если они заданы."""
    u = COURSE_UI[lang]
    now = it.get('now') or course_field(it, 'price', city) or ''
    was = it.get('was')
    out = '<b>%s</b>' % e(now)
    if was:
        out += ' <s>%s</s>' % e(was)
        if it.get('save'):
            out += ' <span class="c-save">%s %s</span>' % (e(u['save']), e(it['save']))
    return out


def course_packages(it, lang):
    """Тарифные пакеты курса: у каждого своя цена и состав."""
    u = COURSE_UI[lang]
    pk = it.get('packages') or []
    if not pk:
        return ''
    out = ''
    for x in pk:
        body = ''.join('<li>%s</li>' % e(y) for y in (x.get('list') or []))
        out += ('<article class="c-pack"><h4>%s</h4><div class="c-meta">%s</div>%s%s</article>'
                % (e(x.get('title', '')), course_price(x, lang, city),
                   ('<p>%s</p>' % e(x['desc'])) if x.get('desc') else '',
                   ('<ul>%s</ul>' % body) if body else ''))
    return ('<section class="tint"><div class="wrap"><div class="sec-head"><h2>%s</h2></div>'
            '<div class="c-packs">%s</div></div></section>' % (e(u['options']), out))


def course_price_num(price_str, city):
    """«25 000 Kč / 1 000 €» → (25000, 'CZK') для Праги, (1000, 'EUR') для Валенсии.
    Нужна только микроразметке. Раньше называлась course_price и перекрывала
    одноимённую функцию вывода — на странице печатался кортеж вместо цены."""
    if not price_str:
        return None
    want = 'Kč' if city == 'prague' else '€'
    for part in str(price_str).split('/'):
        if want in part:
            digits = re.sub(r'[^0-9]', '', part)
            if digits:
                return int(digits), ('CZK' if want == 'Kč' else 'EUR')
    return None


def course_workload(cid):
    """Длительность курса для поиска, в формате ISO 8601. Число дней или часов
    одно на все языки, поэтому читаем его из русского описания формата."""
    items = (courses.get('items') or {}).get('ru') or []
    src = next((x for x in items if x.get('id') == cid), None)
    f = (course_field(src or {}, 'format', 'prague') or '').lower()
    m = re.search(r'(\d+)\s*час', f)
    if m:
        return 'PT%dH' % int(m.group(1))
    m = re.search(r'(\d+)\s*(?:день|дня|дней)', f)
    if m:
        return 'P%dD' % int(m.group(1))
    return None


def course_schema(lang, city, cid, it, title_, lead):
    """Курс для поиска: кто учит, сколько стоит, очно или онлайн."""
    obj = {'@context': 'https://schema.org', '@type': 'Course',
           'name': title_, 'description': lead, 'inLanguage': lang,
           'provider': ORG_REF,
           'url': '%s/%s/%s/%s%s/' % (BASE, lang, city, REL['training'], cid)}
    inst = {'@type': 'CourseInstance',
            'courseMode': 'online' if 'online' in cid else 'onsite',
            'inLanguage': lang}
    if 'online' not in cid:
        inst['location'] = {'@id': '%s/%s/%s/#business' % (BASE, lang, city)}
    if it.get('trainer'):
        inst['instructor'] = {'@type': 'Person', 'name': it['trainer']}
    wl = course_workload(cid)
    if wl:
        inst['courseWorkload'] = wl
    obj['hasCourseInstance'] = inst
    pr = course_price_num(course_field(it, 'price', city), city)
    if pr:
        obj['offers'] = {'@type': 'Offer', 'price': str(pr[0]), 'priceCurrency': pr[1],
                         'availability': 'https://schema.org/InStock',
                         'url': obj['url']}
    return obj


def build_course(lang, city, cid):
    """Отдельная страница курса: программа, стоимость, варианты, запись."""
    st = studios[city]; tr = TRAIN[lang]; u = COURSE_UI[lang]
    it = course_item(cid, lang) or {}
    det = course_detail(cid, lang)
    cityname = st['city'].get(lang, st['city']['en'])
    title_ = it.get('title', '')
    lead = course_field(det, 'lead', city) or course_field(it, 'desc', city)
    img = (courses.get('images') or {}).get(cid)

    prog = ''
    for grp in (course_field(det, 'groups', city) or []):
        if isinstance(grp, list) and len(grp) == 2:
            prog += ('<div class="art"><h2>%s</h2><ul>%s</ul></div>'
                     % (e(grp[0]), ''.join('<li>%s</li>' % e(x) for x in grp[1])))

    facts = ''
    for k, v in (('format', course_field(it, 'format', city)), ('trainer', it.get('trainer'))):
        if v:
            facts += '<div class="prow"><span>%s</span><span>%s</span></div>' % (e(u[k]), e(v))
    facts += ('<div class="prow"><span>%s</span><span>%s</span></div>'
              % (e(u['price']), course_price(it, lang, city)))
    if it.get('until'):
        facts += ('<div class="prow"><span>%s</span><span>%s</span></div>'
                  % (e(u['until']), e(it['until'])))

    others = ''.join('<a href="/%s/%s/%s%s/">%s</a>'
                     % (lang, city, REL['training'], x, e((course_item(x, lang) or {}).get('title', '')))
                     for x in (courses.get('visible') or []) if x != cid and course_item(x, lang))

    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker"><a href="/{lang}/{city}/{REL['training']}">{e(tr['kicker'])}</a> · {e(cityname)}</div>
  <h1>{e(title_)}</h1>
  <p class="lead">{e(lead)}</p>
  <div class="cta-row">
    <a class="btn btn-gold" href="{book_href(lang, city)}" data-book>{e(tr['cta'])}</a>
    {wa_btn(lang, city, title_)}
  </div>
</div></section>

<section class="tint"><div class="wrap">
  <div class="ptable">{facts}</div>
</div></section>

{'<section><div class="wrap arts">' + prog + '</div></section>' if prog else ''}
{video_block(it, lang, title_)}
{course_packages(it, lang)}
<section class="alt"><div class="wrap">
  <div class="sec-head"><h2>{e(u['other'])}</h2></div>
  <div class="more-list">{others}<a href="/{lang}/{city}/{REL['training']}">{e(u['back'])}</a></div>
</div></section>
"""
    rel = REL['training'] + cid + '/'
    sch = jld(course_schema(lang, city, cid, it, title_, lead))
    return doc(lang, city, rel, 'training',
               '%s — %s, Hi Sisters Clinic' % (title_, cityname), (lead or '')[:300],
               main, cta=tr['cta'], schema=sch,
               crumb=[(tr['h1'], REL['training']), (title_, rel)])


def build_training(lang, city):
    st = studios[city]; tr = TRAIN[lang]
    cityname = st['city'].get(lang, st['city']['en'])
    ui_prog = (courses['ui'].get(lang) or courses['ui']['ru']).get('prog', '')

    visible = courses.get('visible') or []
    items = { i['id']: i for i in (courses['items'].get(lang) or courses['items']['ru'])}
    cards = ''
    for cid in visible:
        it = items.get(cid)
        if not it:
            continue
        det = (courses['details'].get(cid) or {}).get(lang) or (courses['details'].get(cid) or {}).get('ru') or {}
        prog = ''
        for grp in (course_field(det, 'groups', city) or []):
            if isinstance(grp, list) and len(grp) == 2:
                prog += '<h4>%s</h4><ul>%s</ul>' % (e(grp[0]), ''.join('<li>%s</li>' % e(x) for x in grp[1]))
        dlead = course_field(det, 'lead', city)
        body = (('<p class="c-lead">%s</p>' % e(dlead)) if dlead else '') + prog
        cards += f"""
      <article class="course">
        <h3><a href="/{lang}/{city}/{REL['training']}{cid}/">{e(it.get('title',''))}</a></h3>
        <div class="c-meta"><span>{e(course_field(it, 'format', city))}</span>{course_price(it, lang, city)}</div>
        {'<p class="c-desc">' + e(course_field(it, 'desc', city)) + '</p>' if course_field(it, 'desc', city) else ''}
        {'<details><summary>' + e(ui_prog) + '</summary><div class="c-prog">' + body + '</div></details>' if body else ''}
        <div class="more-list">
          <a href="{book_href(lang, city)}" data-book>{e(tr['cta'])}</a>
          <a href="/{lang}/{city}/{REL['training']}{cid}/">{e(COURSE_UI[lang]['page'])}</a>
        </div>
      </article>"""

    main = f"""
<section class="hero hero-sm"><div class="wrap">
  <div class="kicker">{e(tr['kicker'])} · {e(cityname)}</div>
  <h1>{e(tr['h1'])}</h1>
  <p class="lead">{e(tr['lead'])}</p>
</div></section>
{quick_list(QUICK_TRAIN[lang], lang)}
{split_block('/assets/photos/portrait.jpg', tr['h1'], SPLIT_TRAIN[lang][0],
             SPLIT_TRAIN[lang][1], sec_class='tint', rev=True)}
{video_block(courses, lang)}

<section class="lilac"><div class="wrap">
  <div class="courses">{cards}</div>
</div></section>
"""
    title = seo_title('training', city, lang,
                      '%s — %s, Hi Sisters Clinic' % (tr['h1'], cityname))
    return doc(lang, city, REL['training'], 'training', title, tr['lead'], main, cta=tr['cta'],
               schema=crumbs(lang, city, [(tr['kicker'], REL['training'])]))



def page_dates(pages_html):
    """Дата последнего изменения страницы: меняется только когда менялось содержимое."""
    import datetime
    f = os.path.join(C, 'page-dates.json')
    old = json.load(io.open(f, encoding='utf-8')) if os.path.isfile(f) else {}
    today = datetime.date.today().isoformat()
    out = {}
    for url, html_ in pages_html.items():
        body = re.sub(r'\?v=[0-9a-f]+', '', html_)
        h = hashlib.md5(body.encode('utf-8')).hexdigest()
        prev = old.get(url)
        out[url] = {'h': h, 'd': prev['d'] if prev and prev.get('h') == h else today}
    io.open(f, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, indent=1))
    return {u: v['d'] for u, v in out.items()}


def sitemap(pages, dates=None):
    """Карта сайта: каждая страница один раз, со ссылками на свои языки.
    Так Google понимает, что это переводы, а не копии."""
    groups = {}
    for lang, city, rel in pages:
        groups.setdefault((city, rel), []).append(lang)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for (city, rel), langs in sorted(groups.items()):
        alts = ''.join('<xhtml:link rel="alternate" hreflang="%s" href="%s/%s/%s/%s"/>'
                       % (l, BASE, l, city, rel) for l in LANGS if l in langs)
        alts += ('<xhtml:link rel="alternate" hreflang="x-default" href="%s/cs/%s/%s"/>'
                 % (BASE, city, rel)) if 'cs' in langs else ''
        prio = '1.0' if rel == '' else ('0.9' if rel in (REL['services'],) else '0.7')
        for l in LANGS:
            if l not in langs:
                continue
            loc = '%s/%s/%s/%s' % (BASE, l, city, rel)
            lm = ('<lastmod>%s</lastmod>' % dates[loc]) if dates and loc in dates else ''
            out.append('<url><loc>%s</loc>%s<priority>%s</priority>%s</url>'
                       % (loc, lm, prio, alts))
    out.append('</urlset>')
    return '\n'.join(out)



IMG_SKIP = ('/assets/clients/',)       # стоковые аватарки в плашке — не наши фотографии


def image_sitemap(seo_pages, pages_html):
    """Карта картинок: каждое фото один раз, на той странице, где оно к месту.

    Фотографии студий, работ и средств — наши, и в поиске по картинкам они
    приводят людей не хуже текста. Каждый файл указываем однажды, иначе карта
    разрастается в пять языковых копий одного и того же.
    """
    seen = set()
    rows = []
    order = [l for l in ('ru', 'cs', 'uk', 'en', 'es') if l in LANGS]
    allowed = {'%s/%s/%s/%s' % (BASE, l, c, r) for l, c, r in seo_pages}
    # страницы с малым числом фото идут первыми: так фото средства попадает
    # в карту на страницу своего бренда, а не в общий каталог из трёхсот карточек
    def n_img(t):
        u = '%s/%s/%s/%s' % (BASE, t[0], t[1], t[2])
        return len(re.findall(r'<img\b', pages_html.get(u, '')))
    pages_sorted = sorted(seo_pages, key=n_img)
    for lang in order:
        for l, city, rel in pages_sorted:
            if l != lang:
                continue
            url = '%s/%s/%s/%s' % (BASE, l, city, rel)
            html_ = pages_html.get(url)
            if not html_ or url not in allowed:
                continue
            imgs = []
            for m in re.finditer(r'<img\b[^>]*>', html_):
                tag = m.group(0)
                src = re.search(r'src="([^"]+)"', tag)
                alt = re.search(r'alt="([^"]*)"', tag)
                if not src:
                    continue
                href = src.group(1)
                if (not href.startswith('/assets/') or href in seen
                        or any(href.startswith(x) for x in IMG_SKIP) or not (alt and alt.group(1))):
                    continue
                seen.add(href)
                imgs.append('<image:image><image:loc>%s%s</image:loc>'
                            '<image:title>%s</image:title></image:image>'
                            % (BASE, href, alt.group(1)))
            if imgs:
                rows.append('<url><loc>%s</loc>%s</url>' % (url, ''.join(imgs)))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
            + '\n'.join(rows) + '\n</urlset>\n')


# ─────────────── корень сайта: мгновенный переход на язык посетителя ───────────────
ROOT_LINKS = {'ru': 'Русский', 'uk': 'Українська', 'cs': 'Čeština',
              'en': 'English', 'es': 'Español'}


GTAG = ("<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}/* Пока человек не ответил, аналитика и реклама не пишут ничего:   отказ стоит по умолчанию, а не согласие. */gtag('consent','default',{ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'denied',functionality_storage:'granted',security_storage:'granted',wait_for_update:600});try{if(localStorage.getItem('hs-cc')==='all')gtag('consent','update',{ad_storage:'granted',ad_user_data:'granted',ad_personalization:'granted',analytics_storage:'granted'});}catch(e){}</script>"
        '<script async src="https://www.googletagmanager.com/gtag/js?id=G-K921K357QH">'
        '</script><script>'
        "gtag('js',new Date());gtag('config','AW-18276095826');"
        "gtag('config','G-K921K357QH');"
        '</script>')


def page_redirect(target, title, lang='cs'):
    """Страница-перенаправление: услуга переехала, адрес остаётся живым."""
    return ('<!doctype html><html lang="%s"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s</title><meta name="robots" content="noindex,follow">'
            '<link rel="canonical" href="%s%s">'
            '<meta http-equiv="refresh" content="0;url=%s">'
            '<link rel="icon" href="/favicon.svg">'
            '</head><body><p><a href="%s">%s</a></p>'
            '<script>location.replace(%r);</script></body></html>'
            % (lang, html.escape(title), BASE, target, target, target,
               html.escape(title), target))


# старые адреса рекламы остаются живыми и уводят на новые разделы
LEGACY_MAP = {'services.html': REL['services'],
              'training.html': REL['training'],
              'contacts.html': REL['contacts'],
              'collaboration.html': REL['contacts']}


def legacy_redirect(rel):
    """Старый адрес остаётся живым, но сразу ведёт на новый раздел."""
    js = ("(function(){var m={ru:'ru',uk:'uk',cs:'cs',sk:'cs',en:'en',es:'es',be:'ru',kk:'ru'},"
          "L=navigator.languages||[navigator.language||'cs'],p='cs',i,c;"
          "for(i=0;i<L.length;i++){c=String(L[i]).slice(0,2).toLowerCase();"
          "if(m[c]){p=m[c];break;}}"
          "setTimeout(function(){location.replace('/'+p+'/prague/%s'"
          "+location.search+location.hash);},350);})();" % rel)
    tgt = '/cs/prague/' + rel
    return ('<!doctype html><html lang="cs"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Hi Sisters Clinic</title><meta name="robots" content="noindex,follow">'
            '<link rel="canonical" href="%s%s">'
            '<meta http-equiv="refresh" content="0;url=%s">'
            '<link rel="icon" href="/favicon.svg">%s'
            '<style>body{font-family:system-ui,sans-serif;background:#101B52;color:#fff;margin:0;'
            'min-height:100vh;display:flex;align-items:center;justify-content:center}'
            'a{color:#E8C6B0}</style></head><body>'
            '<p><a href="%s">Hi Sisters Clinic</a></p>'
            '<script>%s</script></body></html>'
            % (BASE, tgt, tgt, GTAG, tgt, js))


def root_redirect():
    """index.html в корне: сразу уводит на нужный язык, сохраняя utm-метки."""
    alts = ''.join('<link rel="alternate" hreflang="%s" href="%s/%s/prague/">' % (l, BASE, l)
                   for l in LANGS)
    alts += '<link rel="alternate" hreflang="x-default" href="%s/cs/prague/">' % BASE
    links = ''.join('<li><a href="/%s/prague/">%s</a></li>' % (l, html.escape(ROOT_LINKS[l]))
                    for l in LANGS)
    js = ("(function(){var m={ru:'ru',uk:'uk',cs:'cs',sk:'cs',en:'en',es:'es',be:'ru',kk:'ru'},"
          "L=navigator.languages||[navigator.language||'cs'],p='cs',i,c;"
          "for(i=0;i<L.length;i++){c=String(L[i]).slice(0,2).toLowerCase();"
          "if(m[c]){p=m[c];break;}}"
          "setTimeout(function(){location.replace('/'+p+'/prague/'"
          "+location.search+location.hash);},350);})();")
    # Счётчик ставим ДО переадресации, иначе браузер уходит со страницы раньше,
    # чем он успеет сработать, и Google Ads считает корень страницей без тега.
    # По той же причине у мета-переадресации задержка в секунду: за это время
    # отрабатывает скрипт выше, который уводит гостя на страницу его языка,
    # а мета остаётся запасным вариантом для браузеров без JavaScript.
    return ('<!doctype html><html lang="cs"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            # Заголовок и описание — те же, что у чешской главной: в поиске
            # именно корень собирает больше всего показов, и пустой сниппет
            # стоил нам почти всех кликов (1 139 показов, CTR 1,4%).
            # noindex убран: он спорил с canonical и держал корень в подвешенном
            # состоянии — Google всё равно показывал эту страницу.
            '<title>%s</title>' % HOME_SEO['prague']['cs'][0] +
            '<meta name="description" content="%s">' % HOME_SEO['prague']['cs'][1] +
            '<meta name="google-site-verification" content="w0gr_xIGKVAPVdWsNGRQxfjPjKZGN87bxB6bOTXDnwI">'
            '<link rel="canonical" href="%s/cs/prague/">%s'
            '<link rel="icon" href="/favicon.svg">%s'
            '<script>%s</script>'
            '<meta http-equiv="refresh" content="1;url=/cs/prague/">'
            '<style>body{font-family:system-ui,sans-serif;background:#101B52;color:#fff;'
            'margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;'
            'text-align:center}a{color:#EFD9B4}ul{list-style:none;padding:0;line-height:2.2}'
            '</style></head><body><div><p>Hi Sisters Clinic</p><ul>%s</ul></div>'
            '</body></html>' % (BASE, alts, GTAG, js, links))


NOT_FOUND = {
 'cs': ('Stránka nenalezena', 'Tahle adresa u nás není. Zkuste jeden z hlavních oddílů:'),
 'ru': ('Страница не найдена', 'Такого адреса у нас нет. Попробуйте один из разделов:'),
 'uk': ('Сторінку не знайдено', 'Такої адреси в нас немає. Спробуйте один із розділів:'),
 'en': ('Page not found', 'That address does not exist here. Try one of the main sections:'),
 'es': ('Página no encontrada', 'Esa dirección no existe. Prueba una de las secciones:'),
}


INDEXNOW_KEY = '66b05e7f2d6a6785cced00c2ec8ac8ea'


def llms_txt():
    """Карта клиники для языковых моделей: кто мы, где, что делаем и почём.

    Ассистенты отвечают тем, что могут процитировать. Поэтому здесь не только
    ссылки, но и сами факты — полный прайс обоих городов, длительность курса
    по зонам, состав обучения и короткие ответы на частые вопросы. Всё берётся
    из тех же данных, что и страницы, так что разойтись они не могут."""
    lang = 'en'
    pr, va = studios['prague'], studios['valencia']
    L = []
    A = L.append

    A('# Hi Sisters Clinic')
    A('')
    A('> Hair removal and skin care: a clinic in Prague (Czech Republic) and a studio in '
      'Valencia (Spain). Laser hair removal, electrolysis, cosmetology, trichology, '
      'injectables, professional cosmetics and courses for specialists. Founded in 2019 by '
      'Anna Nichyporuk, seven specialists, more than 8000 clients. The site is published in '
      'Russian, Ukrainian, Czech, English and Spanish.')
    A('')

    A('## Facts')
    A('- Prague clinic: %s. Phone %s. %s.'
      % (pr['address'], pr['phone'], (pr.get('hours') or {}).get('en', '')))
    A('- Valencia studio: %s. Phone %s. %s.'
      % (va['address'], va['phone'], (va.get('hours') or {}).get('en', '')))
    A('- Google rating: Prague %s (%s reviews), Valencia %s (%s reviews).'
      % (pr.get('rating', ''), pr.get('reviews', ''), va.get('rating', ''), va.get('reviews', '')))
    A('- Staff speak Russian, Ukrainian, Czech, English and Spanish.')
    A('- The first consultation is free; the whole price list is published on the site.')
    A('- Two methods are used side by side. Laser removes dark hair quickly; electrolysis '
      "removes light, red, grey and vellus hair, and it is the method used on a woman's face.")
    A('- A laser course is usually 6-10 sessions, with the interval growing from 2 to 6 months.')
    A('- On large or difficult areas several specialists work at once, from 4 to 10 hands, '
      'so an area that takes hours alone is finished far faster.')
    A('- Prague also does cosmetology, trichology and injectables; Valencia does hair removal, '
      'intimate peels and courses.')
    for city_ in CITIES:
        grp_ = ZONE_GROUP[city_]
        g_ = prices['groups'].get(grp_) or {}
        vals = [n for n in (_num(r) for r in (g_.get('en') or g_.get('ru') or [])) if n]
        if vals:
            A('- Laser hair removal in %s: from %d %s for a single session on one area.'
              % (studios[city_]['city_en'], min(vals), CUR_CODE[city_]))
    A('- Full price list: %s/en/prague/%s and %s/en/valencia/%s'
      % (BASE, REL['prices'], BASE, REL['prices']))
    A('')

    # ── полный прайс обоих городов ───────────────────────────────────────────
    for city_ in CITIES:
        A('## Price list, %s (%s, one session unless the line says otherwise)'
          % (studios[city_]['city_en'], CUR_CODE[city_]))
        for grp in pgroups(city_, lang):
            t_ = (PGROUP_TITLE.get(grp) or {}).get(lang, grp)
            if t_ == '—':
                continue
            g = prices['groups'].get(grp) or {}
            rows = [r for r in (g.get(lang) or g.get('ru') or []) if _vis(r)]
            if not rows:
                continue
            A('')
            A('### %s' % t_)
            for r in rows:
                A('- %s — %s' % (r['label'], row_val(r, city_, lang)))
        A('')

    # ── зоны лазера: у каждой своя страница ──────────────────────────────────
    A('## Laser areas with a page of their own')
    for city_ in CITIES:
        for zkey in zones:
            rows_i = (zones[zkey].get('rows') or {}).get(city_) or []
            if not rows_i:
                continue
            gname = zone_group(zkey, city_)
            g = prices['groups'].get(gname) or {}
            rr = g.get(lang) or g.get('ru') or []
            vals = [_num(rr[i]) for i in rows_i if i < len(rr) and _num(rr[i]) is not None]
            t_ = ((zones[zkey].get('en') or {}).get('title')
                  or (zones[zkey].get('ru') or {}).get('title') or zkey)
            price = (' — from %d %s' % (min(vals), CUR_CODE[city_])) if vals else ''
            A('- [%s, %s](%s/en/%s/laser/%s/)%s'
              % (t_, studios[city_]['city_en'], BASE, city_, zkey, price))
    A('')

    # ── процедуры с отдельными страницами ────────────────────────────────────
    for key in ('cosmetology', 'trichology', 'injections'):
        svc = services.get(key) or {}
        items = proc_list(key, 'prague', lang)
        if not items:
            continue
        name = ((svc.get('card') or {}).get(lang) or (svc.get('card') or {}).get('ru') or {}).get('title', key)
        A('## %s, Prague — procedures and prices' % name)
        for it in items:
            A('- [%s](%s/en/prague/%s/%s/) — %s'
              % ((it.get('title') or {}).get(lang), BASE, key, it['slug'],
                 proc_price(it, 'prague', lang) or ''))
        A('')

    # ── обучение ─────────────────────────────────────────────────────────────
    items = (courses.get('items') or {}).get(lang) or []
    visible = courses.get('visible') or []
    if items:
        A('## Courses for specialists')
        for it in items:
            line = '- %s' % it.get('title', '')
            if it.get('id') in visible:
                line = '- [%s](%s/en/prague/%s%s/)' % (it.get('title', ''), BASE,
                                                       REL['training'], it['id'])
            bits = [x for x in (it.get('format'), it.get('price'), it.get('trainer')) if x]
            if bits:
                line += ' — ' + '; '.join(bits)
            A(line)
        A('')

    # ── марки косметики ──────────────────────────────────────────────────────
    brands = []
    for it in shop_items:
        b = it.get('brand')
        if b and b not in brands:
            brands.append(b)
    if brands:
        A('## Professional cosmetics sold in the Prague clinic')
        for b in sorted(brands, key=lambda x: x.lower()):
            A('- [%s](%s/en/prague/%s%s/)' % (b, BASE, REL['cosmetics'], brand_slug(b)))
            for it_ in city_products('prague', b):
                A('  - [%s%s](%s/en/prague/%s)%s'
                  % (prod_full(b, prod_name(it_, 'en')),
                     (', ' + it_['volume']) if it_.get('volume') else '',
                     BASE, prod_rel(it_),
                     '' if it_.get('priceHidden')
                     else ' — %s CZK' % it_['price']))
        A('')

    # ── короткие ответы: их удобно цитировать ────────────────────────────────
    qa = []
    for key, svc in services.items():
        pg = (svc.get('page') or {}).get(lang) or {}
        topic = ((svc.get('card') or {}).get(lang)
                 or (svc.get('card') or {}).get('ru') or {}).get('title', key)
        for f in (pg.get('faq') or []):
            if f.get('q') and f.get('a'):
                qa.append((topic, f['q'], f['a']))
    if qa:
        A('## Common questions')
        # тему ставим перед вопросом: «Does it hurt?» есть и у лазера, и у электро,
        # а в вырванной цитате иначе не понять, о чём речь
        for topic, q, a in qa[:30]:
            A('- **%s — %s** %s' % (topic, q, re.sub(r'\s+', ' ', a).strip()))
        A('')

    # Статьи — то, с чем люди приходят в чат к ассистенту: «сколько сеансов»,
    # «почему волосы вернулись», «с чем к косметологу». Без этого блока журнал
    # существует только в карте сайта, а в файле для моделей его нет вообще.
    jr_all = jr_arts('prague')
    for a in jr_arts('valencia'):
        if a not in jr_all:
            jr_all.append(a)
    if jr_all:
        A('## Articles: what clients actually ask')
        A('')
        for art in jr_all:
            at = jr_text(art, 'en')
            acity = 'prague' if 'prague' in (art.get('cities') or []) else 'valencia'
            A('### %s' % at['title'])
            A('%s/en/%s/%s%s/' % (BASE, acity, REL['journal'], art['slug']))
            A(re.sub(r'\s+', ' ', at['lead']).strip())
            for f in (at.get('faq') or []):
                if f.get('q') and f.get('a'):
                    A('- **%s** %s' % (f['q'], re.sub(r'\s+', ' ', f['a']).strip()))
            A('')

    A('## Main pages (English)')
    for rel, name in [('', 'Prague — overview'), (REL['services'], 'Services and prices'),
                      ('laser/', 'Laser hair removal'), ('electro/', 'Electrolysis'),
                      ('cosmetology/', 'Cosmetology'), ('trichology/', 'Trichology'),
                      (REL['training'], 'Courses for specialists'),
                      (REL['cosmetics'], 'Professional cosmetics shop'),
                      (REL['about'], 'About the clinic and the team'),
                      (REL['contacts'], 'Contacts and opening hours'),
                      (REL['prices'], 'Full price list'),
                      (REL['faq'], 'Questions and answers'),
                      (REL['compare'], 'Laser or electrolysis: how to choose'),
                      (REL['booking'], 'Online booking'),
                      (REL['journal'], 'Articles and guides')]:
        A('- [%s](%s/en/prague/%s)' % (name, BASE, rel))
    A('')

    A('## Valencia')
    for rel, name in [('', 'Valencia — overview'), ('laser/', 'Laser hair removal'),
                      ('electro/', 'Electrolysis'), (REL['training'], 'Courses'),
                      (REL['prices'], 'Full price list'), (REL['faq'], 'Questions and answers'),
                      (REL['compare'], 'Laser or electrolysis: how to choose'),
                      (REL['about'], 'About the clinic'),
                      (REL['contacts'], 'Contacts')]:
        A('- [%s](%s/es/valencia/%s)' % (name, BASE, rel))
    A('')

    # названия разделов на пяти языках: запрос к ассистенту чаще всего приходит
    # не по-английски, и ему нужно за что зацепиться на языке вопроса
    A('## The same pages in each language')
    for l in LANGS:
        A('')
        A('### %s' % LANGFULL.get(l, l))
        for city_ in CITIES:
            for key, svc in services.items():
                if city_ not in (svc.get('cities') or []):
                    continue
                pg = (svc.get('page') or {}).get(l) or {}
                card = (svc.get('card') or {}).get(l) or {}
                name = pg.get('title') or card.get('title')
                if not name:
                    continue
                A('- [%s — %s](%s/%s/%s/%s/)'
                  % (name, studios[city_]['city'].get(l, studios[city_]['city']['en']),
                     BASE, l, city_, key))
            pp = PRICES_PAGE.get(l) or {}
            if pp.get('h1'):
                A('- [%s — %s](%s/%s/%s/%s)'
                  % (pp['h1'], studios[city_]['city'].get(l, studios[city_]['city']['en']),
                     BASE, l, city_, REL['prices']))
    A('')

    A('## Other languages')
    A('- Every page exists in five languages at /<lang>/<city>/<section>/, where <lang> is '
      'ru, uk, cs, en or es and <city> is prague or valencia — for example '
      '%s/cs/prague/laser/ or %s/es/valencia/prices/' % (BASE, BASE))
    A('- Injectable cosmetology and the cosmetics shop are Prague only; the injectables '
      'pages exist in Russian and Ukrainian.')
    A('- Full list of pages: %s/sitemap.xml' % BASE)
    A('')
    return '\n'.join(L)


def not_found_page():
    """404 для GitHub Pages: не бросаем человека, а уводим в разделы на его языке."""
    blocks = ''
    for l in LANGS:
        t, p_ = NOT_FOUND[l]
        links = ''.join('<a href="/%s/prague/%s">%s</a>'
                        % (l, REL[k] if k in REL else '', e(nav_label(k, l)))
                        for k in ('home', 'services', 'cosmetics', 'contacts'))
        blocks += ('<section lang="%s"><h2>%s</h2><p>%s</p><div class="l">%s</div></section>'
                   % (l, e(t), e(p_), links))
    return ('<!doctype html><html lang="cs"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>404 — Hi Sisters Clinic</title>'
            '<meta name="robots" content="noindex,follow">'
            '<link rel="icon" href="/favicon.svg">' + GTAG +
            '<style>body{font-family:system-ui,-apple-system,sans-serif;background:#101B52;color:#fff;'
            'margin:0;padding:40px 20px;line-height:1.6}'
            'main{max-width:680px;margin:0 auto}h1{font-size:30px;margin:0 0 6px}'
            'section{margin:26px 0;padding-top:18px;border-top:1px solid rgba(239,217,180,.25)}'
            'h2{font-size:19px;margin:0 0 4px;color:#EFD9B4}p{margin:0 0 10px;opacity:.85}'
            '.l{display:flex;flex-wrap:wrap;gap:8px}'
            'a{color:#101B52;background:#EFD9B4;text-decoration:none;padding:7px 14px;'
            'border-radius:999px;font-size:14px}a:hover{background:#fff}</style></head>'
            '<body><main><h1>Hi Sisters Clinic</h1>' + blocks + '</main>'
            '<script>(function(){var P=location.pathname;var L=[\'ru\',\'uk\',\'cs\',\'en\',\'es\'];var m=P.match(/^\\/(ru|uk|cs|en|es)(\\/|$)/);var g=(navigator.language||\'\').slice(0,2).toLowerCase();var lang=m?m[1]:(L.indexOf(g)>-1?g:\'\');var city=/\\/valencia(\\/|$)/.test(P)?\'valencia\':\'\';var ss=document.querySelectorAll(\'section[lang]\'),i,hit=0;for(i=0;i<ss.length;i++){if(ss[i].getAttribute(\'lang\')===lang)hit=1;}if(hit){for(i=0;i<ss.length;i++)ss[i].hidden=ss[i].getAttribute(\'lang\')!==lang;document.documentElement.lang=lang;}if(city){var as=document.querySelectorAll(\'a[href^="/"]\');for(i=0;i<as.length;i++)as[i].setAttribute(\'href\',as[i].getAttribute(\'href\').replace(\'/prague/\',\'/valencia/\'));}})();</script>' + '</body></html>')


# Роботов перечисляем поимённо: так видно, что ассистентам сайт открыт,
# и случайная общая блокировка их не заденет.
AI_BOTS = ['GPTBot', 'OAI-SearchBot', 'ChatGPT-User', 'ClaudeBot', 'Claude-User',
           'Claude-SearchBot', 'anthropic-ai', 'PerplexityBot', 'Perplexity-User',
           'Google-Extended', 'Applebot', 'Applebot-Extended', 'Bingbot',
           'SeznamBot', 'CCBot', 'Amazonbot', 'meta-externalagent', 'YandexBot']

ROBOTS = ("User-agent: *\nAllow: /\nDisallow: /admin/\nDisallow: /src/\nDisallow: /new/\n\n"
          + ''.join('User-agent: %s\nAllow: /\n\n' % b for b in AI_BOTS)
          + "Sitemap: %s/sitemap.xml\n" % BASE
          + "Sitemap: %s/sitemap-images.xml\n" % BASE)


# ───────────────────────────────── сборка ─────────────────────────────────
PAGE_HTML = {}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    io.open(path, 'w', encoding='utf-8').write(text)
    rel = os.path.relpath(path, OUT).replace(os.sep, '/')
    if rel.endswith('index.html'):
        PAGE_HTML[BASE + '/' + rel[:-len('index.html')]] = text


if __name__ == '__main__':
    os.makedirs(os.path.join(OUT, 'assets'), exist_ok=True)
    io.open(os.path.join(OUT, 'assets', 'app.css'), 'w', encoding='utf-8').write(css())
    # база знаний помощника: по файлу на язык и город, грузится только при открытии
    bot_dir = os.path.join(OUT, 'assets', 'bot')
    os.makedirs(bot_dir, exist_ok=True)
    for _lg in LANGS:
        for _ct in studios:
            io.open(os.path.join(bot_dir, '%s-%s.json' % (_lg, _ct)), 'w', encoding='utf-8').write(
                json.dumps(bot_data(_lg, _ct), ensure_ascii=False, separators=(',', ':')))
    # картинки живут в assets/ рядом с контентом: site/ можно пересобрать с нуля.
    # В сборке на сервере картинки уже лежат в репозитории — их не копируем.
    src = os.path.join(ROOT, 'assets')
    skip_assets = os.environ.get('HS_SKIP_ASSETS') == '1'
    for dp, _, fs in (os.walk(src) if os.path.isdir(src) and not skip_assets else []):
        rel = os.path.relpath(dp, src)
        dst = os.path.join(OUT, 'assets') if rel == '.' else os.path.join(OUT, 'assets', rel)
        os.makedirs(dst, exist_ok=True)
        for f in sorted(fs):
            if not f.startswith('.'):
                shutil.copy2(os.path.join(dp, f), os.path.join(dst, f))
    for f in ('favicon.svg', 'CNAME'):
        if os.path.isfile(os.path.join(ROOT, f)):
            shutil.copy2(os.path.join(ROOT, f), os.path.join(OUT, f))
    # панель управления: отдельная страница, в поиск не идёт
    adm = os.path.join(ROOT, 'admin', 'index.html')
    if os.path.isfile(adm):
        os.makedirs(os.path.join(OUT, 'admin'), exist_ok=True)
        shutil.copy2(adm, os.path.join(OUT, 'admin', 'index.html'))
        # понятные названия прайсов для панели
        names = {k: (v.get('ru') or k) for k, v in PGROUP_TITLE.items()}
        io.open(os.path.join(OUT, 'admin', 'groups.json'), 'w', encoding='utf-8').write(
            json.dumps(names, ensure_ascii=False, indent=1))
    pages = []
    seo_pages = []
    for lang in LANGS:
        for city in CITIES:
            d = os.path.join(OUT, lang, city)
            for rel, text in (
                ('', build_home(lang, city)),
                (REL['services'], build_services(lang, city)),
                (REL['training'], build_training(lang, city)),
                (REL['cosmetics'], build_cosmetics(lang, city)),
                (REL['about'], build_about(lang, city)),
                (REL['contacts'], build_contacts(lang, city)),
                (REL['booking'], build_booking(lang, city)),
            ):
                write(os.path.join(d, rel, 'index.html'), text)
                pages.append('/%s/%s/%s' % (lang, city, rel))
                if rel != REL['booking']:     # форму записи индексировать незачем
                    seo_pages.append((lang, city, rel))
            # Спрятана по просьбе Анны 30.12.2026: страница собирается и
            # открывается по прямому адресу, но в карту сайта не попадает
            # и закрыта от поиска. Вернуть: снять noindex и два append ниже.
            pkg_html = build_package(lang, city)
            if pkg_html:
                write(os.path.join(d, 'package', 'index.html'), pkg_html)
            cmp_html = build_compare_page(lang, city)
            if cmp_html:
                write(os.path.join(d, 'laser-or-electro', 'index.html'), cmp_html)
                pages.append('/%s/%s/%s' % (lang, city, REL['compare']))
                seo_pages.append((lang, city, REL['compare']))
            jr_html = build_journal(lang, city)
            if jr_html:
                write(os.path.join(d, 'journal', 'index.html'), jr_html)
                pages.append('/%s/%s/%s' % (lang, city, REL['journal']))
                seo_pages.append((lang, city, REL['journal']))
                for art in jr_arts(city):
                    rel = REL['journal'] + art['slug'] + '/'
                    write(os.path.join(d, 'journal', art['slug'], 'index.html'),
                          build_article(lang, city, art))
                    pages.append('/%s/%s/%s' % (lang, city, rel))
                    seo_pages.append((lang, city, rel))
            cart_html = build_cart(lang, city)
            if cart_html:
                write(os.path.join(d, 'cosmetics', 'cart', 'index.html'), cart_html)
            write(os.path.join(d, 'privacy', 'index.html'), build_privacy(lang, city))
            pages.append('/%s/%s/%s' % (lang, city, REL['privacy']))
            seo_pages.append((lang, city, REL['privacy']))
            terms_html = build_terms(lang, city)
            if terms_html:
                write(os.path.join(d, 'cosmetics', 'terms', 'index.html'), terms_html)
                pages.append('/%s/%s/%s' % (lang, city, REL['terms']))
                seo_pages.append((lang, city, REL['terms']))
            gift_html = build_gift(lang, city)
            if gift_html:
                write(os.path.join(d, 'gift', 'index.html'), gift_html)
                pages.append('/%s/%s/%s' % (lang, city, REL['gift']))
                seo_pages.append((lang, city, REL['gift']))
            prices_html = build_prices_page(lang, city)
            if prices_html:
                write(os.path.join(d, 'prices', 'index.html'), prices_html)
                pages.append('/%s/%s/%s' % (lang, city, REL['prices']))
                seo_pages.append((lang, city, REL['prices']))
            faq_html = build_faq_page(lang, city)
            if faq_html:
                write(os.path.join(d, 'faq', 'index.html'), faq_html)
                pages.append('/%s/%s/%s' % (lang, city, REL['faq']))
                seo_pages.append((lang, city, REL['faq']))
            for key, svc in services.items():
                # /cosmetics/ — отдельная страница каталога, общая услуга её не перекрывает
                if key == 'cosmetics' or city not in svc['cities'] or not svc['page'].get(lang):
                    continue
                write(os.path.join(d, key, 'index.html'), build_service(lang, city, key))
                pages.append('/%s/%s/%s/' % (lang, city, key))
                seo_pages.append((lang, city, key + '/'))
            for cid_ in (courses.get('visible') or []):
                if not course_item(cid_, lang):
                    continue
                write(os.path.join(d, REL['training'], cid_, 'index.html'),
                      build_course(lang, city, cid_))
                pages.append('/%s/%s/%s%s/' % (lang, city, REL['training'], cid_))
                seo_pages.append((lang, city, REL['training'] + cid_ + '/'))
            for it_ in PROC_ITEMS:
                k_ = it_['service']
                svc_ = services.get(k_) or {}
                if (city not in svc_.get('cities', []) or not svc_.get('page', {}).get(lang)
                        or not (it_.get('title') or {}).get(lang)
                        or it_ not in proc_list(k_, city, lang)):
                    continue
                write(os.path.join(d, k_, it_['slug'], 'index.html'), build_proc(lang, city, it_))
                pages.append('/%s/%s/%s' % (lang, city, proc_rel(it_)))
                seo_pages.append((lang, city, proc_rel(it_)))
            for b in city_brands(city):
                rel_b = REL['cosmetics'] + brand_slug(b) + '/'
                write(os.path.join(d, REL['cosmetics'], brand_slug(b), 'index.html'),
                      build_brand(lang, city, b))
                pages.append('/%s/%s/%s' % (lang, city, rel_b))
                seo_pages.append((lang, city, rel_b))
            for it_ in city_products(city):
                rel_p = prod_rel(it_)
                write(os.path.join(d, REL['cosmetics'], brand_slug(it_['brand']),
                                   PROD_SLUG[id(it_)], 'index.html'),
                      build_product(lang, city, it_))
                pages.append('/%s/%s/%s' % (lang, city, rel_p))
                seo_pages.append((lang, city, rel_p))
            for zkey in zones:
                if not zones[zkey]['rows'].get(city):
                    continue
                write(os.path.join(d, 'laser', zkey, 'index.html'), build_zone(lang, city, zkey))
                pages.append('/%s/%s/laser/%s/' % (lang, city, zkey))
                seo_pages.append((lang, city, 'laser/%s/' % zkey))

    dates = page_dates(PAGE_HTML)
    io.open(os.path.join(OUT, 'sitemap.xml'), 'w', encoding='utf-8').write(
        sitemap(seo_pages, dates))
    img_map = image_sitemap(seo_pages, PAGE_HTML)
    io.open(os.path.join(OUT, 'sitemap-images.xml'), 'w', encoding='utf-8').write(img_map)
    # метки заменяем на настоящую дату последнего изменения страницы
    import datetime as _dt
    today_iso = _dt.date.today().isoformat()
    for dp_, _, fs_ in os.walk(OUT):
        for f_ in fs_:
            if f_ != 'index.html':
                continue
            path_ = os.path.join(dp_, f_)
            txt = io.open(path_, encoding='utf-8').read()
            if UPD_MARK not in txt and UPD_ISO not in txt:
                continue
            rel_ = os.path.relpath(path_, OUT).replace(os.sep, '/')
            url_ = BASE + '/' + rel_[:-len('index.html')]
            iso = dates.get(url_, today_iso)
            lang_ = rel_.split('/')[0]
            txt = txt.replace(UPD_ISO, iso).replace(UPD_MARK, fmt_date(iso, lang_ if lang_ in LANGS else 'cs'))
            io.open(path_, 'w', encoding='utf-8').write(txt)
    # выгрузка для Google Merchant Center: чешская, по складу Праги
    if cart_on('prague'):
        _feed = shop_feed('cs', 'prague')
        write(os.path.join(OUT, 'feeds', 'google-shopping-cs.xml'), _feed)
        print('выгрузка товаров: %d позиций' % _feed.count('<item>'))
    io.open(os.path.join(OUT, 'robots.txt'), 'w', encoding='utf-8').write(ROBOTS)
    # IndexNow: ключ лежит в корне сайта, по нему Bing, Seznam и Yandex проверяют,
    # что просьбу переобойти страницы прислал владелец домена. Seznam важен для Праги,
    # Bing — потому что из его индекса берёт ответы ChatGPT.
    io.open(os.path.join(OUT, INDEXNOW_KEY + '.txt'), 'w', encoding='utf-8').write(INDEXNOW_KEY)
    io.open(os.path.join(OUT, 'llms.txt'), 'w', encoding='utf-8').write(llms_txt())
    io.open(os.path.join(OUT, '404.html'), 'w', encoding='utf-8').write(not_found_page())
    io.open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(root_redirect())
    # массажа тела больше нет: старый адрес уводит на косметологию, а не висит пустым
    for l in LANGS:
        tgt = '/%s/prague/cosmetology/' % l
        d_ = os.path.join(OUT, l, 'prague', 'massage')
        os.makedirs(d_, exist_ok=True)
        io.open(os.path.join(d_, 'index.html'), 'w', encoding='utf-8').write(
            page_redirect(tgt, 'Hi Sisters Clinic', l))
    # старые .html с рекламы и из выдачи уводим на соответствующие разделы
    for fname, rel_ in LEGACY_MAP.items():
        io.open(os.path.join(OUT, fname), 'w', encoding='utf-8').write(legacy_redirect(rel_))

    print('страниц собрано: %d' % len(pages))
    print('карта сайта: %d адресов' % seo_pages.__len__())
    print('карта картинок: %d фото на %d страницах'
          % (img_map.count('<image:loc>'), img_map.count('<url><loc>')))
    print('css: %.1f КБ' % (os.path.getsize(os.path.join(OUT, 'assets', 'app.css')) / 1024))
    sizes = [os.path.getsize(os.path.join(dp, f))
             for dp, _, fs in os.walk(OUT) for f in fs if f == 'index.html']
    print('страница: в среднем %.1f КБ, самая большая %.1f КБ'
          % (sum(sizes) / len(sizes) / 1024, max(sizes) / 1024))
