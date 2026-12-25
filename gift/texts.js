/* Тексты и настройки попапа. Суммы, адреса и отправка — в SET, слова — в TEXTS.
   Условия согласованы устно, окончательные формулировки присылает клиника. */
const SET = {
  sum:500, friendSum:500, refSum:500,   // refSum — той, кто привела подругу: один раз на человека, на счёт
         // ей и подруге; с включённым переключателем на карточке их сумма, 1000
  endpoint:'',                   // пусто — показ: ничего не отправляется, коды — образцы. На сайте: адрес, который принимает POST {phone:"+420…", friend:true|false, lang} и отвечает {"code":"…","friend":"…"}; friend — только если просили
  wa:'420702192946',          // рабочий WhatsApp клиники: пока не вписан endpoint,
                             // кнопка открывает чат с готовым сообщением
  site:'https://hi-sisters.clinic',   // consent можно писать с <a href="…" target="_blank">
};
const TEXTS = {
  en:{
    h:'A holiday gift', lead:'Spin the Christmas ball. The gift is for your <b>first visit</b> to our clinic.', btn:'Spin the Christmas ball', hint:'or pull the ball sideways',
   card:['Your holiday gift', 'for your visit'], cardTwo:['For you and a friend', '{sum} each'], wish:['Happy holidays', 'from Hi Sisters'],
    phone:'Your phone number', gift:'A gift for a friend too', send:'Get my code', sending:'One moment…', err:'Please check the number. If it is not Czech, add the country code, for example +44.', fail:'That did not work. Please try again.',
    terms:'For new clients only: laser hair removal, electrolysis, cosmetology or trichology. Prague clinic only.',
    termsTwo:'You: for a first visit or a new area. Your friend: for a first visit. Prague clinic only.',
    refForm:'Bring a friend and we credit you another <b>{ref}</b>.',
    waCode:'The code is tied to your number {phone}.', refHead:['Bring a friend','another {ref} for you'],
    refTerms:'Your friend comes for the first time and gives us your code. Credited after her visit, once per person. At the Prague clinic only.',
    waLead:'We opened WhatsApp and wrote the message for you. Send it and we will reply with your code to {phone}.', waBtn:'Open WhatsApp', waHow:['Send us the message we prepared on WhatsApp so the code is registered to you.','Tell us the code when you book and we take {sum} off the price.','Forward the code to a friend. If she comes with it, we credit you another {ref}, once.'], waMsg:'Hello! I would like the holiday gift of {sum} for a first visit. My code: {code}. My number: {phone}', waMsgTwo:'Hello! I would like the holiday gift of {sum}, and a gift for a friend too. My number: {phone}', waConsent:'Pressing the button opens WhatsApp with a ready message. The number is not stored anywhere on this site.',
    consent:'By pressing the button you agree to receive the code at this number.',
    label:['Sample code', 'Your code'], copy:'Copy', copied:'Copied', sent:['This is a demo, nothing was sent. On the live site the code goes to {phone}.', 'We have sent the code to {phone}.'], sentTwo:['This is a demo, nothing was sent. On the live site both codes go to {phone}.', 'We have sent both codes to {phone}.'], other:'Change number',
    how:['Choose a treatment and book a visit.', 'Tell us the code when you book.', 'We take {sum} off the price.'],
    howTwo:'Tell us your code when you book, and we take {sum} off the price.', friend:['Send your friend {sum}', 'for a first visit'], friendLabel:'Code for a friend', message:'I have a gift for you: {sum} for your first visit to Hi Sisters clinic in Prague. Give them my code when you book: {code}',
    book:'Book a visit', name:'Holiday gift from Hi Sisters' },
  cs:{
    h:'Sváteční dárek', lead:'Roztočte vánoční kouli. Dárek platí na <b>první návštěvu</b> v naší klinice.', btn:'Roztočit vánoční kouli', hint:'nebo kouli potáhněte do strany',
   card:['Váš sváteční dárek', 'na návštěvu'], cardTwo:['Pro vás a kamarádku', 'každé {sum}'], wish:['Krásné svátky', 'přeje Hi Sisters'],
    phone:'Vaše telefonní číslo', gift:'Darovat i kamarádce', send:'Získat kód', sending:'Okamžik…', err:'Zkontrolujte prosím číslo. Pokud není české, přidejte předvolbu země, například +421.', fail:'Nepovedlo se to. Zkuste to prosím znovu.',
    terms:'Jen pro nové klientky: laserová epilace, elektroepilace, kosmetologie nebo trichologie. Platí jen v klinice v Praze.',
    termsTwo:'Vám na první návštěvu nebo nové ošetření, kamarádce na první návštěvu. Platí jen v klinice v Praze.',
    refForm:'Přiveďte kamarádku — dalších <b>{ref}</b> vám na účet.',
    waCode:'Kód je vázaný na vaše číslo {phone}.', refHead:['Přiveďte kamarádku','dalších {ref} vám na účet'],
    refTerms:'Kamarádka přichází poprvé a řekne váš kód. Připisujeme po její návštěvě, jednou na osobu. Pouze na klinice v Praze.',
    waLead:'Otevřeli jsme WhatsApp a zprávu jsme za vás napsali. Odešlete ji a kód vám pošleme na {phone}.', waBtn:'Otevřít WhatsApp', waHow:['Odešlete nám připravenou zprávu na WhatsAppu — kód se tím připíše k vám.','Kód nám řekněte při objednání — z ceny odečteme {sum}.','Přepošlete kód kamarádce. Přijde s ním — připíšeme vám dalších {ref}, jednou.'], waMsg:'Dobrý den! Chtěla bych sváteční dárek {sum} na první návštěvu. Můj kód: {code}. Moje číslo: {phone}', waMsgTwo:'Dobrý den! Chtěla bych sváteční dárek {sum} a dárek i pro kamarádku. Moje číslo: {phone}', waConsent:'Stisknutím tlačítka otevřete WhatsApp s připravenou zprávou. Na webu se číslo nikam neukládá.',
    consent:'Stisknutím tlačítka souhlasíte, že vám na toto číslo pošleme kód.',
    label:['Ukázkový kód', 'Váš kód'], copy:'Kopírovat', copied:'Zkopírováno', sent:['Toto je ukázka, nic jsme neodeslali. Na webu přijde kód na číslo {phone}.', 'Kód jsme poslali na číslo {phone}.'], sentTwo:['Toto je ukázka, nic jsme neodeslali. Na webu přijdou oba kódy na číslo {phone}.', 'Oba kódy jsme poslali na číslo {phone}.'], other:'Změnit číslo',
    how:['Vyberte si ošetření a objednejte se.', 'Při objednání nám řekněte kód.', 'Z ceny odečteme {sum}.'],
    howTwo:'Při objednání nám řekněte svůj kód a z ceny odečteme {sum}.', friend:['Pošlete kamarádce {sum}', 'na první návštěvu'], friendLabel:'Kód pro kamarádku', message:'Mám pro tebe dárek: {sum} na první návštěvu kliniky Hi Sisters v Praze. Při objednání řekni můj kód: {code}',
    book:'Objednat se', name:'Sváteční dárek od Hi Sisters' },
  ru:{
    h:'Праздничный подарок', lead:'Покрутите ёлочный шар. Подарок действует на <b>первый визит</b> в нашу клинику.', btn:'Покрутить ёлочный шар', hint:'или потяните шар в сторону',
   card:['Ваш подарок', 'на визит'], cardTwo:['Вам и подруге', 'по {sum}'], wish:['С праздниками', 'от Hi Sisters'],
    phone:'Ваш номер телефона', gift:'Подарить и подруге', send:'Получить код', sending:'Минутку…', err:'Проверьте, пожалуйста, номер. Если он не чешский, начните с + и кода страны.', fail:'Не получилось. Попробуйте, пожалуйста, ещё раз.',
    terms:'Только для новых клиенток: лазерная эпиляция, электроэпиляция, косметология или трихология. Только в клинике в Праге.',
    termsTwo:'Вам — на первый визит или новую процедуру, подруге — на первый визит. Только в клинике в Праге.',
    refForm:'Приведёте подругу — ещё <b>{ref}</b> вам на счёт.',
    waCode:'Код привязан к вашему номеру {phone}.', refHead:['Приведите подругу','ещё {ref} вам на счёт'],
    refTerms:'Подруга приходит впервые и называет ваш код. Начисляем после её визита, один раз на человека. Только в клинике в Праге.',
    waLead:'Мы открыли WhatsApp и написали сообщение за вас. Отправьте его — и мы пришлём код на {phone}.', waBtn:'Открыть WhatsApp', waHow:['Отправьте нам готовое сообщение в WhatsApp — так код закрепится за вами.','Назовите код при записи — мы вычтем {sum} из цены.','Перешлите код подруге. Придёт с ним — начислим вам ещё {ref}, один раз.'], waMsg:'Здравствуйте! Хочу праздничный подарок {sum} на первый визит. Мой код: {code}. Мой номер: {phone}', waMsgTwo:'Здравствуйте! Хочу праздничный подарок {sum} и подарок для подруги. Мой номер: {phone}', waConsent:'Нажимая кнопку, вы откроете WhatsApp с готовым сообщением. На сайте номер нигде не сохраняется.',
    consent:'Нажимая кнопку, вы соглашаетесь получить код на этот номер.',
    label:['Пример кода', 'Ваш код'], copy:'Скопировать', copied:'Скопировано', sent:['Это демо, ничего не отправлено. На сайте код придёт на номер {phone}.', 'Мы отправили код на номер {phone}.'], sentTwo:['Это демо, ничего не отправлено. На сайте оба кода придут на номер {phone}.', 'Мы отправили оба кода на номер {phone}.'], other:'Изменить',
    how:['Выберите процедуру и запишитесь.', 'Назовите код при записи.', 'Мы вычтем {sum} из цены.'],
    howTwo:'Назовите свой код при записи, и мы вычтем {sum} из цены.', friend:['Отправьте подруге {sum}', 'на первый визит'], friendLabel:'Код для подруги', message:'У меня для тебя подарок: {sum} на первый визит в клинику Hi Sisters в Праге. Назови при записи мой код: {code}',
    book:'Записаться', name:'Праздничный подарок от Hi Sisters' },
  uk:{
    h:'Святковий подарунок', lead:'Покрутіть ялинкову кулю. Подарунок діє на <b>перший візит</b> до нашої клініки.', btn:'Покрутити ялинкову кулю', hint:'або потягніть кулю вбік',
   card:['Ваш подарунок', 'на візит'], cardTwo:['Вам і подрузі', 'по {sum}'], wish:['Зі святами', 'від Hi Sisters'],
    phone:'Ваш номер телефону', gift:'Подарувати й подрузі', send:'Отримати код', sending:'Хвилинку…', err:'Перевірте, будь ласка, номер. Якщо він не чеський, почніть із + та коду країни.', fail:'Не вийшло. Спробуйте, будь ласка, ще раз.',
    terms:'Лише для нових клієнток: лазерна епіляція, електроепіляція, косметологія або трихологія. Лише в клініці в Празі.',
    termsTwo:'Вам — на перший візит або новий напрям, подрузі — на перший візит. Лише в клініці в Празі.',
    refForm:'Приведете подругу — ще <b>{ref}</b> вам на рахунок.',
    waCode:'Код прив’язаний до вашого номера {phone}.', refHead:['Приведіть подругу','ще {ref} вам на рахунок'],
    refTerms:'Подруга приходить уперше й називає ваш код. Нараховуємо після її візиту, один раз на людину. Тільки в клініці в Празі.',
    waLead:'Ми відкрили WhatsApp і написали повідомлення за вас. Надішліть його — і ми надішлемо код на {phone}.', waBtn:'Відкрити WhatsApp', waHow:['Надішліть нам готове повідомлення у WhatsApp — так код закріпиться за вами.','Назвіть код під час запису — ми віднімемо {sum} від ціни.','Перешліть код подрузі. Прийде з ним — нарахуємо вам ще {ref}, один раз.'], waMsg:'Доброго дня! Хочу святковий подарунок {sum} на перший візит. Мій код: {code}. Мій номер: {phone}', waMsgTwo:'Доброго дня! Хочу святковий подарунок {sum} і подарунок для подруги. Мій номер: {phone}', waConsent:'Натискаючи кнопку, ви відкриєте WhatsApp з готовим повідомленням. На сайті номер ніде не зберігається.',
    consent:'Натискаючи кнопку, ви погоджуєтеся отримати код на цей номер.',
    label:['Приклад коду', 'Ваш код'], copy:'Скопіювати', copied:'Скопійовано', sent:['Це демо, нічого не надіслано. На сайті код прийде на номер {phone}.', 'Ми надіслали код на номер {phone}.'], sentTwo:['Це демо, нічого не надіслано. На сайті обидва коди прийдуть на номер {phone}.', 'Ми надіслали обидва коди на номер {phone}.'], other:'Змінити',
    how:['Оберіть процедуру та запишіться.', 'Назвіть код під час запису.', 'Ми віднімемо {sum} від ціни.'],
    howTwo:'Назвіть свій код під час запису, і ми віднімемо {sum} від ціни.', friend:['Надішліть подрузі {sum}', 'на перший візит'], friendLabel:'Код для подруги', message:'У мене для тебе подарунок: {sum} на перший візит до клініки Hi Sisters у Празі. Назви під час запису мій код: {code}',
    book:'Записатися', name:'Святковий подарунок від Hi Sisters' },
  es:{ // на странице Праги испанский текст обращается на «ты», поэтому и здесь так
    h:'Tu regalo de Navidad', lead:'Gira la bola de Navidad. El regalo vale para tu <b>primera visita</b> a nuestra clínica.', btn:'Girar la bola de Navidad', hint:'o arrastra la bola hacia un lado',
   card:['Tu regalo', 'para tu visita'], cardTwo:['Para ti y tu amiga', '{sum} cada una'], wish:['Felices fiestas', 'de parte de Hi Sisters'],
    phone:'Tu número de teléfono', gift:'Regalar también a una amiga', send:'Recibir el código', sending:'Un momento…', err:'Revisa el número, por favor. Si no es checo, añade el prefijo del país, por ejemplo +34.', fail:'No ha funcionado. Inténtalo otra vez, por favor.',
    terms:'Solo para clientas nuevas: depilación láser, electrólisis, cosmetología o tricología. Solo en la clínica de Praga.',
    termsTwo:'Para ti: primera visita o tratamiento nuevo. Para tu amiga: primera visita. Solo en la clínica de Praga.',
    refForm:'Trae a una amiga y te abonamos otros <b>{ref}</b>.',
    waCode:'El código está vinculado a tu número {phone}.', refHead:['Trae a una amiga','otros {ref} para ti'],
    refTerms:'Tu amiga viene por primera vez y nos dice tu código. Lo abonamos tras su visita, una vez por persona. Solo en la clínica de Praga.',
    waLead:'Hemos abierto WhatsApp y hemos escrito el mensaje por ti. Envíalo y te mandaremos el código al {phone}.', waBtn:'Abrir WhatsApp', waHow:['Envíanos el mensaje preparado por WhatsApp para que el código quede a tu nombre.','Dinos el código al reservar y te descontamos {sum}.','Reenvía el código a una amiga. Si viene con él, te abonamos otros {ref}, una vez.'], waMsg:'¡Hola! Quiero el regalo de Navidad de {sum} para la primera visita. Mi código: {code}. Mi número: {phone}', waMsgTwo:'¡Hola! Quiero el regalo de Navidad de {sum} y un regalo para una amiga. Mi número: {phone}', waConsent:'Al pulsar el botón se abre WhatsApp con un mensaje listo. El número no se guarda en esta web.',
    consent:'Al pulsar el botón aceptas recibir el código en este número.',
    label:['Código de muestra', 'Tu código'], copy:'Copiar', copied:'Copiado', sent:['Es una demo, no se ha enviado nada. En la web el código llegará al {phone}.', 'Hemos enviado el código al {phone}.'], sentTwo:['Es una demo, no se ha enviado nada. En la web los dos códigos llegarán al {phone}.', 'Hemos enviado los dos códigos al {phone}.'], other:'Cambiar el número',
    how:['Elige un tratamiento y reserva tu visita.', 'Dinos el código al reservar.', 'Descontamos {sum} del precio.'],
    howTwo:'Dinos tu código al reservar y descontamos {sum}.', friend:['Envía a tu amiga {sum}', 'para su primera visita'], friendLabel:'Código para tu amiga', message:'Tengo un regalo para ti: {sum} para tu primera visita a la clínica Hi Sisters de Praga. Di mi código al reservar: {code}',
    book:'Reservar', name:'Regalo de Navidad de Hi Sisters' },
};
const money = n => n + '\u00a0Kč';
if (typeof module === 'object') module.exports = { SET, TEXTS, money };
