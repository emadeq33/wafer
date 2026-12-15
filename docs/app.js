'use strict';
// وفر: the city is picked once and kept in this browser; only that city's file is loaded,
// so stores without a branch there never show up.
const $ = id => document.getElementById(id);
// A saved basket line (from this device or the cloud record) must have the shape the page draws: text ids, a name, a count 1 or more.
const goodItem = b => !!b && Array.isArray(b.ids) && b.ids.length > 0 && b.ids.every(x => typeof x === 'string') && typeof b.n === 'string' && +b.q >= 1;
// localStorage can throw (private mode, full) or hold a broken value: neither may stop the page from loading.
const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } };
const put = (k, v) => { try { localStorage.setItem(k, typeof v === 'string' ? v : JSON.stringify(v)); } catch (e) { /* keep working without saving */ } };
// Links come from scraped data: only http(s) may be opened.
const safeUrl = u => /^https?:\/\//i.test(u) ? u : '#';
const esc = s => String(s).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
// Keywords are in the folded form the job writes to "key" (ة→ه, ى→ي, أ→ا).
const CATS = [
  ['all', 'الكل', ''],
  ['produce', 'خضار وفواكه', 'طماطم|خيار|بطاطس|بصل|موز|تفاح|برتقال|ليمون|خس|جزر|عنب|فراوله|مانجو|خضار|خضروات|فواكه'],
  ['dairy', 'ألبان', 'حليب|لبن|زبادي|جبن|قشطه|زبده|روب|لبنه'],
  ['meat', 'لحوم ودواجن', 'دجاج|لحم|غنم|بقر|سمك|روبيان|نقانق|برجر|مفروم|صدور'],
  ['pantry', 'مواد غذائية', 'ارز|سكر|زيت|طحين|مكرونه|معكرونه|شاي|قهوه|عدس|فول|تونه|معلبات'],
  ['drinks', 'مشروبات', 'ماء|مياه|عصير|مشروب|بيبسي|كولا|شراب'],
  ['care', 'عناية شخصية', 'شامبو|صابون|معجون|فرشاه|مزيل|كريم|حفاضات|مناديل|بلسم'],
  ['clean', 'منظفات', 'منظف|كلور|مسحوق|غسيل|معطر|جلي']
];
const SECTORS = [['all', 'كل القطاعات'], ['supermarket', 'سوبرماركت'], ['pharmacy', 'صيدليات'], ['electronics', 'إلكترونيات']];
let sector = 'all';
let cities = [], stores = {}, offers = [], cat = 'all', city = '', shelf = null, shelfLoading = null;
// Favourite products: "o:<key>" for an offer, "<store>:<page>" for each chain page of a shelf product
// (a product keeps its pages when tomorrow's run joins it with another chain).
let mine = new Set(load('wafer-mine', [])), mineOnly = false;
const shelfIds = it => Object.entries(it.u).map(([s, u]) => s + ':' + u);
const heart = (ids, on) => '<button type="button" class="heart" data-ids="' + esc(ids.join('|')) + '" aria-pressed="' + on + '" aria-label="' + (on ? 'إزالة من منتجاتي المفضلة' : 'إضافة إلى منتجاتي المفضلة') + '">' + (on ? '♥' : '♡') + '</button>';

const catOf = o => o.cat || (CATS.find(c => c[2] && new RegExp(c[2]).test(o.key)) || ['other'])[0];
// Same folding the job uses for "key": hamzas, ta marbuta, alef maqsura, diacritics, Arabic digits.
const fold = s => String(s).toLowerCase().replace(/[٠-٩]/g, d => d.charCodeAt(0) - 1632).replace(/[ً-ْـ]/g, '').replace(/[أإآ]/g, 'ا').replace(/ى/g, 'ي').replace(/ة/g, 'ه')
  // Common spelling slips: hamza seats, ظ/ض, ذ/ز, ث/س, doubled letters.
  .replace(/ئ/g, 'ي').replace(/ؤ/g, 'و').replace(/ء/g, '').replace(/ظ/g, 'ض').replace(/ذ/g, 'ز').replace(/ث/g, 'س').replace(/(.)\1+/g, '$1');
// Words people type for the same thing; stores spell names differently (ماء/مياه/مياة) and some list English only.
const SYN = [['ماء', 'مياه', 'مويه', 'water'], ['رز', 'ارز', 'rice'], ['دجاج', 'فراخ', 'chicken'], ['شاي', 'tea'], ['قهوه', 'coffee'],
  ['زيت', 'oil'], ['سكر', 'sugar'], ['عصير', 'juice'], ['بيض', 'egg'], ['خبز', 'bread'], ['صابون', 'soap'], ['مناديل', 'محارم', 'tissue'],
  ['حفاض', 'حفايض', 'حفائض', 'diaper'], ['شامبو', 'shampoo'], ['معجون', 'toothpaste'], ['تونه', 'تونا', 'tuna'], ['مكرونه', 'معكرونه', 'باستا', 'pasta']].map(g => g.map(fold));
// Each typed word becomes its alternatives: synonyms, and the word without "ال".
const alts = w => [...new Set([w, ...(w.length > 3 && w.startsWith('ال') ? [w.slice(2)] : []), ...(SYN.find(g => g.includes(w.replace(/^ال/, ''))) || [])])];
const terms = q => fold(q).split(/\s+/).filter(Boolean).map(alts);
// One letter added, dropped or changed (words of 4+ letters), for the fuzzy pass only.
const near = (a, b) => {
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0, j = 0, d = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { i++; j++; continue; }
    if (++d > 1) return false;
    if (a.length > b.length) i++; else if (b.length > a.length) j++; else { i++; j++; }
  }
  return d + (a.length - i) + (b.length - j) <= 1;
};
const hitsIn = (k, ts, fz) => ts.filter(a => a.some(w => k.includes(w) || (fz && w.length > 3 && k.split(' ').some(x => near(x, w))))).length;
const money = n => n.toFixed(2).replace(/\.00$/, '') + ' ر.س';
const storeName = o => stores[o.store] ? stores[o.store].ar : (o.sn || o.store);

// The three cheapest stores for one product, cheapest first: [[store-ish, price, url]] already sorted.
// One row per store (its cheapest), since a chain can list the same item in two flyers.
const top3 = list => '<ol class="top3">' + list.filter((r, i) => list.findIndex(x => storeName(x[0]) === storeName(r[0])) === i).slice(0, 3).map(([o, p, url]) =>
  '<li><a href="' + esc(safeUrl(url)) + '" target="_blank" rel="noopener">' + esc(storeName(o)) + '</a><span>' + money(p) + '</span></li>').join('') + '</ol>';

// "باقي ٥ أيام" instead of the end date (Arabic number agreement: يوم، يومان، أيام، يومًا).
const left = until => {
  const n = Math.round((new Date(until + 'T00:00') - new Date(new Date().toDateString())) / 864e5);
  return n <= 0 ? 'ينتهي اليوم' : n === 1 ? 'باقي يوم' : n === 2 ? 'باقي يومان' : 'باقي ' + n + (n <= 10 ? ' أيام' : ' يومًا');
};

function render() {
  const q = $('q').value.trim().toLowerCase(), ts = terms(q);
  const groups = new Map();
  for (const o of offers) {
    if (sector !== 'all' && (o.sector || 'supermarket') !== sector) continue;
    if (cat !== 'all' && catOf(o) !== cat) continue;
    if (mineOnly && !mine.has('o:' + o.key)) continue;
    if (q && hitsIn(fold(o.name + ' ' + o.key), ts) < ts.length) continue;
    if (!groups.has(o.key)) groups.set(o.key, []);
    groups.get(o.key).push(o);
  }
  $('list').innerHTML = [...groups.values()].map(g => {
    g.sort((a, b) => a.price - b.price);
    const best = g[0];
    return '<article class="card">' + '<h3>' + heart(['o:' + best.key], mine.has('o:' + best.key)) + esc(best.name) + '</h3>' +
      '<div class="best"><b>' + money(best.price) + '</b>' + (best.was ? '<span class="was">' + money(best.was) + '</span>' : '') +
      '<span class="tag">الأرخص: ' + esc(storeName(best)) + '</span></div>' +
      '<div class="muted">' + (best.promo ? esc(best.promo) + ' · ' : '') + (best.until ? left(best.until) + ' · ' : '') + '<a href="' + esc(safeUrl(best.url)) + '" target="_blank" rel="noopener">' + (best.ai ? 'النشرة' : 'صفحة العرض') + '</a>' + (best.ai ? ' · <span class="src">سعر مقروء آليًا من النشرة، تحقق منه</span>' : '') + '</div>' +
      top3(g.map(o => [o, o.price, o.url])) + addBtn(['o:' + best.key], best.name) +
      '</article>';
  }).join('');
  let extra = { total: 0, html: '' };
  // A search, or a category button: both also list the everyday shelf prices.
  // Shelf prices are groceries: they belong to the supermarket sector only.
  const browse = (q.length >= 2 || cat !== 'all' || mineOnly) && (sector === 'all' || sector === 'supermarket');
  if (browse) { if (shelf) extra = shelfHtml(q); else if (!shelfFailed) loadShelf(); }
  $('list').innerHTML += extra.html;
  // Stores whose prices cannot be read here: one tap to the same search there, so the person can still compare.
  const enc = encodeURIComponent(q);
  $('more').innerHTML = q.length >= 2 ? 'أمازون لا يسمح بقراءة أسعاره: <a href="https://www.amazon.sa/s?k=' + enc + '" target="_blank" rel="noopener">ابحث فيه</a>' : '';
  const wait = browse && shelfLeft > 0 && shelf ? ' · جارٍ تحميل بقية الأسعار…' : browse && !shelf ? (shelfFailed ? ' · تعذّر تحميل الأسعار، اضغط لإعادة المحاولة' : ' · جارٍ تحميل أسعار الرف…') : '';
  $('info').textContent = groups.size + extra.total ? 'العروض: ' + groups.size + (browse ? ' · أسعار الرف: ' + extra.total : '') + wait : (browse && !shelf ? 'جارٍ تحميل أسعار الرف…' : offers.length || q ? 'لا نتائج.' : 'لا توجد عروض لمدينتك اليوم بعد.');
}

// The chain's own category when it has one; produce only from its fruit-and-vegetables aisle ("رقائق البطاطس" is chips).
const shelfCat = it => {
  if (!it.c) return catOf({ key: it.k });
  const c = fold(it.c);
  if (/فواكه|خضروات|خضار/.test(c)) return 'produce';
  const x = catOf({ key: c });
  return x === 'produce' ? 'other' : x;
};
// Everyday shelf prices of the whole catalogue (shelf.json), loaded the first time someone searches.
let retried = false, shelfStamp = '', shelfFailed = false, shelfLeft = 0, shelfAt = Date.now();
function loadShelf(fresh) {
  shelfFailed = false;
  if (!fresh && shelfLoading) return shelfLoading;
  const opt = { cache: fresh ? 'reload' : 'no-cache' }, ok = r => { if (!r.ok) throw 0; return r; };
  // The catalogue comes in small files: the first one is searchable while the rest are still downloading.
  shelfLoading = fetch('shelf-meta.json', opt).then(ok).then(r => (shelfStamp = r.headers.get('last-modified') || '', r.json())).then(meta => {
    let rows = [], got = 0;
    shelfLeft = meta.parts;
    return Promise.all(Array.from({ length: meta.parts }, (_, n) => fetch('shelf-' + n + '.json', opt).then(ok).then(r => r.json()).then(items => {
      for (const it of items) {
        for (const s in it.p) if (!Array.isArray(it.p[s])) it.p[s] = [it.p[s], 0];
        it.br = it.br || ''; it.b = ''; it.c = it.c || '';
        // The chain's own category (it.c) helps both the search and the category buttons.
        it.k = fold(it.n + ' ' + (it.e || '') + ' ' + it.br + ' ' + it.c); it.cat = shelfCat(it);
      }
      rows = rows.concat(items); shelfLeft--; got++;
      if (fresh && shelfLeft > 0) return; // refresh: keep showing the old catalogue until every part is in
      shelf = rows;
      shelfIndex = new Map(rows.flatMap(it => shelfIds(it).map(id => [id, it])));
      drawBasket(); render();
    })));
  }).then(() => { shelfAt = Date.now(); retried = false; if (basket.length) toast('تحدّثت أسعار قائمتك. ' + listNews()); }, () => { shelfLoading = null; shelfLeft = 0; if (retried) { shelfFailed = true; render(); } else { retried = true; setTimeout(() => loadShelf(fresh), 3000); } });
  return shelfLoading;
}
const LINK = { panda: 'https://panda.sa/ar/p/', tamimi: 'https://www.tamimimarkets.com/products/', ninja: 'https://ananinja.com/sa/ar/product/', hungerstation: 'https://hungerstation.com/sa-ar/hmarket/product/', noon: 'https://minutes.noon.com/saudi-ar/now-product/' };
const here = s => !stores[s] || stores[s].cities === 'all' || stores[s].cities.split(' ').includes(city);
// Shelf products with the typed words and a price in this city, each with its stores cheapest first.
// strict: no "all words but one" pass (pricing a list item must not jump to another product).
function shelfFind(ts, keep, strict) {
  const find = (need, fz) => {
    const out = [];
    for (const it of shelf) {
      if (keep && !keep(it)) continue;
      if (hitsIn(it.k, ts, fz) < need) continue;
      const rows = Object.entries(it.p).filter(([s]) => here(s)).sort((a, b) => a[1][0] - b[1][0]);
      if (rows.length) out.push({ it, rows });
    }
    return out;
  };
  // Nothing has every word: show what has all but one (a typo or an extra word should not hide the product).
  let hits = find(ts.length);
  if (!hits.length) hits = find(ts.length, true); // still nothing: allow a one-letter typo
  if (!hits.length && ts.length > 1 && !strict) hits = find(ts.length - 1);
  return hits;
}
function shelfHtml(q) {
  const hits = shelfFind(terms(q), it => (cat === 'all' || it.cat === cat) && (!mineOnly || shelfIds(it).some(x => mine.has(x))));
  // Products sold by more chains first (a real comparison), then the shorter name (closer to what was typed).
  hits.sort((a, b) => b.rows.length - a.rows.length || a.it.n.length - b.it.n.length);
  return { total: hits.length, html: hits.slice(0, 60).map(({ it, rows }) => {
    const [s0, [p0, w0]] = rows[0];
    return '<article class="card">' + '<h3>' + heart(shelfIds(it), shelfIds(it).some(x => mine.has(x))) + esc(it.n) + '</h3>' +
      '<div class="best"><b>' + money(p0) + '</b>' + (w0 ? '<span class="was">' + money(w0) + '</span>' : '') + '<span class="tag">الأرخص: ' + esc(storeName({ store: s0 })) + '</span><span class="shelf">سعر الرف</span></div>' +
      top3(rows.map(([s, [p]]) => [{ store: s }, p, LINK[s] + it.u[s]])) + addBtn(shelfIds(it), it.n) + '</article>';
  }).join('') };
}


function drawSectors() {
  $('sectors').innerHTML = SECTORS.map(s => '<button type="button" data-s="' + s[0] + '" class="' + (s[0] === sector ? 'on' : '') + '" aria-pressed="' + (s[0] === sector) + '">' + s[1] + '</button>').join('');
}

function drawCats() {
  $('cats').innerHTML = CATS.map(c => '<button type="button" data-c="' + c[0] + '" class="' + (c[0] === cat ? 'on' : '') + '" aria-pressed="' + (c[0] === cat) + '">' + c[1] + '</button>').join('');
}

// The city also lives in the link (?city=madinah), so a shared link opens on the same city.
const urlCity = (() => { try { return new URLSearchParams(location.search).get('city'); } catch (e) { return null; } })();
let cityStamp = '', cloudCity = '';
async function loadCity(id) {
  const c = cities.find(x => x.id === id);
  if (!c) return $('dlg').showModal();
  const moved = id !== city;
  put('wafer-city', id);
  city = id;
  if (moved && window.cloud && cloud.user && cloudCity !== id) { cloudCity = id; cloud.save({ city: id }).catch(() => {}); }
  try { const u = new URL(location.href); u.searchParams.set('city', id); history.replaceState(null, '', u); } catch (e) { /* file:// preview */ }
  $('where').textContent = '📍 ' + c.ar;
  $('chains').textContent = 'متاجر ' + c.ar + ' هنا: ' + Object.keys(stores).filter(here).map(s => stores[s].ar).join('، ') + '.';
  let d = { offers: [] };
  try {
    const r = await fetch('offers/' + id + '.json', { cache: 'no-cache' });
    if (r.ok) d = await r.json();
  } catch (e) { /* offline: no offers */ }
  if (id !== city) return; // another city was picked while this one was loading
  offers = Array.isArray(d.offers) ? d.offers : [];
  render();
  // A new city, or new prices for this one: say how many list items have an offer now.
  if (moved || d.updated !== cityStamp) {
    if (!moved) toast('تحدّثت الأسعار. ' + listNews());
    else toast('📍 ' + c.ar + ': ' + (basket.length ? listNews() : offerCount(offers.length) + ' اليوم.'));
  }
  cityStamp = d.updated;
  drawBasket(); // after the toast above: a price that reached its target says so instead
  if (!shelf && basket.some(b => b.target)) loadShelf(); // target prices are checked against the shelf too, not only when the list is open
}
const offerCount = n => n === 0 ? 'لا عروض' : n === 1 ? 'عرض واحد' : n === 2 ? 'عرضان' : n + (n <= 10 ? ' عروض' : ' عرضًا');
// "3 من 5 أصناف في قائمتك عليها عروض".
function listNews() {
  if (!basket.length) return offerCount(offers.length) + ' في مدينتك.';
  const n = basket.filter(b => Object.values(pricesOf(b.ids)).some(x => x[2])).length;
  return n + ' من ' + basket.length + ' أصناف في قائمتك ' + (n === 1 ? 'عليه عرض.' : 'عليها عروض.');
}
let toastT;
function toast(msg) {
  const t = $('toast');
  (document.querySelector('dialog[open]') || document.body).append(t); // an open dialog sits above the page
  t.textContent = msg; t.hidden = false;
  clearTimeout(toastT); toastT = setTimeout(() => { t.hidden = true; }, 4500);
}

// Prices change every 6 hours: an open page checks every 15 minutes (and when it comes back to the front)
// and redraws with the new prices, so favourites never show yesterday's price.
async function recheck() {
  if (document.hidden || !city) return;
  loadCity(city);
  if (!shelf) return;
  try {
    const r = await fetch('shelf-meta.json', { method: 'HEAD', cache: 'no-cache' });
    if ((r.headers.get('last-modified') || '') !== shelfStamp && Date.now() - shelfAt > 36e5) loadShelf(true);
  } catch (e) { /* offline: keep what is shown */ }
}
setInterval(recheck, 15 * 60 * 1000);
document.addEventListener('visibilitychange', recheck);

async function start() {
  [cities, stores] = await Promise.all([fetch('cities.json').then(r => r.json()), fetch('stores.json').then(r => r.json())]);
  stores = Object.fromEntries(stores.map(s => [s.id, s]));
  $('cities').innerHTML = cities.map(c => '<button type="button" data-city="' + c.id + '">' + esc(c.ar) + '</button>').join('');
  drawSectors(); drawCats();
  const known = id => cities.some(c => c.id === id);
  // The link first, then this browser's choice, then the one saved in the account.
  const saved = (() => { try { return localStorage.getItem('wafer-city'); } catch (e) { return null; } })();
  loadCity([urlCity, saved, cloudCity].find(known) || null);
}

$('cities').onclick = e => { const b = e.target.closest('[data-city]'); if (b) { $('dlg').close(); loadCity(b.dataset.city); } };
$('sectors').onclick = e => { const b = e.target.closest('[data-s]'); if (b) { sector = b.dataset.s; drawSectors(); render(); } };
$('cats').onclick = e => { const b = e.target.closest('[data-c]'); if (b) { cat = b.dataset.c; drawCats(); render(); } };
$('pick').onclick = () => $('dlg').showModal();
let typing; $('info').onclick = () => { if (shelfFailed) { loadShelf(); render(); } };
$('q').oninput = () => { clearTimeout(typing); typing = setTimeout(render, 150); };
const drawMine = () => { $('mineBtn').textContent = mineOnly ? 'كل المنتجات' : '♥ منتجاتي المفضلة'; $('mineBtn').setAttribute('aria-pressed', mineOnly); };
$('mineBtn').onclick = () => { mineOnly = !mineOnly; drawMine(); render(); };
$('list').addEventListener('click', e => {
  const add = e.target.closest('.add');
  if (add) return addToBasket(add.dataset.ids.split('|'), add.dataset.n);
  const b = e.target.closest('.heart');
  if (!b) return;
  const ids = b.dataset.ids.split('|'), on = !ids.some(x => mine.has(x));
  ids.forEach(x => on ? mine.add(x) : mine.delete(x));
  saveMine();
  drawMine(); render();
  // First like without an account: offer a name and password so the list follows the person to other devices.
  if (on) askAccount();
});
// Account (cloud.js): the list is kept on this device and, when signed in, in the person's own record.
// First like or first basket item without an account: offer a name and password once, so both follow the person to any device.
function askAccount() {
  if (window.cloud && !cloud.user && !load('wafer-asked', '')) { put('wafer-asked', '1'); openAcct(); }
}
function saveMine() {
  put('wafer-mine', [...mine]);
  if (window.cloud && cloud.user) cloud.save({ mine: [...mine] }).catch(() => {});
}
window.onCloud = (name, data) => {
  $('acctBtn').textContent = name === null ? 'دخول' : '👤 ' + (name || $('uName').value.trim()) + ' · خروج'; // a new account has no name on the first call
  if (name === null) return;
  // The account's city opens on a device that has none yet; a city chosen here is saved to the account.
  if (typeof data.city === 'string') cloudCity = data.city;
  if (cities.length) {
    if (!city && cities.some(c => c.id === cloudCity)) { $('dlg').close(); loadCity(cloudCity); }
    else if (city && city !== cloudCity) { cloudCity = city; cloud.save({ city }).catch(() => {}); }
  }
  (Array.isArray(data.mine) ? data.mine : []).forEach(x => mine.add(x)); // this device's likes join the saved ones
  // Same for the basket: saved items first, then this device's items not already in it.
  const cloudBasket = (Array.isArray(data.basket) ? data.basket : []).filter(goodItem).map(b => withTarget({ ...b, q: Math.min(99, Math.floor(+b.q)) }));
  const have = new Set(cloudBasket.map(b => b.ids.join('|')));
  basket = cloudBasket.concat(basket.filter(b => !have.has(b.ids.join('|'))));
  saveMine(); saveBasket(); drawMine(); render();
  drawAcct();
  if (cloud.user && $('acct').open && !$('acctMsg').textContent) $('acct').close();
};
// Google's scripts load only when the account dialog is first opened (or the person was already signed in).
function drawAcct() {
  const u = window.cloud && cloud.user;
  $('acctOut').hidden = !!u; $('acctIn').hidden = !u;
  if (u) $('acctName').textContent = u.displayName || $('uName').value.trim();
}
async function openAcct() {
  $('acctMsg').textContent = ''; $('acctErr').textContent = '';
  try { await cloud.init(); } catch (e) { $('acctErr').textContent = 'تعذّر الاتصال، حاول مرة أخرى.'; }
  drawAcct(); $('acct').showModal();
}
$('acctBtn').onclick = openAcct;
$('acctOutBtn').onclick = () => { $('acct').close(); cloud.logout(); };
$('acctClose').onclick = () => $('acct').close();
$('acctDel').onclick = async () => {
  if (!confirm('سيُحذف حسابك وقوائمك المحفوظة نهائيًا. هل تريد المتابعة؟')) return;
  try { await cloud.remove(); $('acct').close(); }
  catch (err) { $('acctMsg').textContent = (err.code || '').includes('requires-recent-login') ? 'للأمان: اخرج ثم ادخل من جديد، ثم أعد الحذف.' : 'تعذّر الحذف، حاول مرة أخرى.'; }
};
$('acctSkip').onclick = () => $('acct').close();
$('acctForm').onsubmit = async e => {
  e.preventDefault();
  $('acctErr').textContent = '';
  const isNew = e.submitter && e.submitter.value === 'new';
  if (isNew && !$('uAge').checked) { $('acctErr').textContent = 'أكّد أن عمرك 13 سنة فأكثر لإنشاء حساب.'; return; }
  try { await cloud.init(); await cloud.login($('uName').value, $('uPass').value, isNew); }
  catch (err) {
    const c = err.code || '';
    $('acctErr').textContent = c.includes('email-already-in-use') ? 'هذا الاسم مستخدم، اختر اسمًا آخر أو ادخل به.'
      : c.includes('weak-password') ? 'كلمة المرور قصيرة: ستة أحرف على الأقل.'
      : c.includes('invalid-credential') || c.includes('wrong-password') || c.includes('user-not-found') ? 'الاسم أو كلمة المرور غير صحيحة.'
      : c.includes('too-many-requests') ? 'محاولات كثيرة، حاول بعد قليل.' : 'تعذّر الاتصال، حاول مرة أخرى.';
  }
};
drawMine();
// Basket: each item goes to the store where it is cheapest in this city; the list can be sent on WhatsApp grouped by store.
// Saved on this device: [{ids, n, q, last: {store name: price}}]; "last" keeps a price when an offer has ended.
// A target price is a positive number or absent (Firestore refuses a field set to undefined).
function withTarget(b) { const x = { ...b }; if (+x.target > 0) x.target = +x.target; else delete x.target; return x; }
let basket = load('wafer-basket', []).filter(goodItem).map(withTarget), shelfIndex = null;
const addBtn = (ids, n) => '<button type="button" class="add" data-ids="' + esc(ids.join('|')) + '" data-n="' + esc(n) + '">＋ السلة</button>';
const saveBasket = () => {
  put('wafer-basket', basket);
  if (window.cloud && cloud.user) cloud.save({ basket }).catch(() => {});
  drawBasket();
};
function addToBasket(ids, n) {
  const key = ids.join('|'), b = basket.find(x => x.ids.join('|') === key);
  if (b) b.q++; else basket.push({ ids, n, q: 1 });
  saveBasket();
  askAccount();
}
// Today's price of a basket item at each store of this city, from the offers and the shelf catalogue:
// {store name: [price, product name, true when it is an offer or a shelf discount]}.
// "q:<words>" is an item typed into the list: the cheapest product with those words.
function pricesOf(ids) {
  const out = {}, add = (s, p, n, deal) => { if (!(s in out) || p < out[s][0]) out[s] = [p, n, deal]; };
  const fromShelf = it => Object.entries(it.p).filter(([s]) => here(s)).forEach(([s, [p, w]]) => add(storeName({ store: s }), p, it.n, w > 0));
  for (const id of ids) {
    if (id.startsWith('q:')) {
      const ts = terms(id.slice(2));
      offers.filter(o => hitsIn(fold(o.name + ' ' + o.key), ts) === ts.length).forEach(o => add(storeName(o), o.price, o.name, true));
      if (shelf) shelfFind(ts, null, true).forEach(({ it }) => fromShelf(it));
    } else if (id.startsWith('o:')) offers.filter(o => 'o:' + o.key === id).forEach(o => add(storeName(o), o.price, o.name, true));
    else if (shelfIndex && shelfIndex.has(id)) fromShelf(shelfIndex.get(id));
  }
  return out;
}
// Size printed in a name, as the scraper reads it ("٢٠٠ مل" and "0.2 لتر" are the same): "0.2l", or '' when none.
const UNITS = [['كيلو', 'kg', 1], ['كجم', 'kg', 1], ['كغ', 'kg', 1], ['kg', 'kg', 1], ['جرام', 'kg', .001], ['جم', 'kg', .001], ['غ', 'kg', .001], ['g', 'kg', .001],
  ['مل', 'l', .001], ['ml', 'l', .001], ['لتر', 'l', 1], ['ل', 'l', 1], ['l', 'l', 1]];
const SIZE = new RegExp('(\\d+(?:\\.\\d+)?)\\s*(' + UNITS.map(u => u[0]).join('|') + ')(?![\\w\\u0600-\\u06FF])', 'i');
const sizeOf = s => {
  // Digits only: fold() also merges doubled letters, which would read "200" as "20".
  const m = SIZE.exec(String(s).toLowerCase().replace(/[٠-٩]/g, d => d.charCodeAt(0) - 1632).replace(/[۰-۹]/g, d => d.charCodeAt(0) - 1776));
  if (!m) return '';
  const u = UNITS.find(x => x[0] === m[2].toLowerCase());
  return Math.round(m[1] * u[2] * 1000) / 1000 + u[1];
};
const UNIT_WORDS = new Set(UNITS.map(u => fold(u[0])));
// A quantity deal (written by the daily job as offer.deal) on the same product, cheaper per piece than one piece today.
// Same product: the first words of its name, and the same size when both names print one.
function dealFor(b, p) {
  const text = b.ids[0].startsWith('q:') ? b.ids[0].slice(2) : b.n;
  const words = fold(text).split(/\s+/).filter(w => w.length > 1 && !/\d/.test(w) && !UNIT_WORDS.has(w)).slice(0, 3).map(alts);
  if (!words.length) return null;
  const need = Math.min(words.length, 2), size = sizeOf(b.n);
  let best = null;
  for (const o of offers) {
    if (!o.deal || !(o.deal.per > 0) || !(o.deal.n > b.q)) continue;
    if (p && o.deal.per >= p - 0.005) continue;
    if (size && o.size && size !== o.size + o.unit) continue;
    if (hitsIn(fold(o.name + ' ' + o.key), words) < need) continue;
    if (!best || o.deal.per < best.deal.per) best = o;
  }
  return best;
}
function basketByStore() {
  const groups = new Map();
  basket.forEach((b, i) => {
    const now = pricesOf(b.ids), keys = Object.keys(now);
    if (keys.length) b.last = Object.fromEntries(keys.map(s => [s, now[s][0]]));
    const [s, p] = Object.entries(b.last || {}).sort((x, y) => x[1] - y[1])[0] || ['سعر غير معروف', 0];
    if (!groups.has(s)) groups.set(s, []);
    const hit = now[s] ? now[s][1] : '';
    groups.get(s).push({ b, i, p, stale: !keys.length, hit: hit && fold(hit) !== fold(b.n) ? hit : '', met: keys.length && p > 0 && b.target >= p });
  });
  return groups;
}
// Target prices that today's prices have reached: a banner on the page, and a toast the first time.
let toldMet = new Set();
function drawAlerts(groups) {
  const met = [...groups].flatMap(([s, rows]) => rows.filter(r => r.met).map(r => ({ s, r })));
  $('alerts').hidden = !met.length;
  $('alerts').textContent = met.length === 1 ? '🔔 ' + met[0].r.b.n + ': ' + money(met[0].r.p) + ' في ' + met[0].s + '، وهذا ضمن سعرك.'
    : '🔔 ' + met.length + ' أصناف في قائمتك وصلت إلى السعر الذي حددته. اضغط لعرضها.';
  const fresh = met.filter(({ s, r }) => !toldMet.has(r.b.n + '|' + s + '|' + r.p));
  if (fresh.length) toast('🔔 ' + fresh[0].r.b.n + ' صار بـ ' + money(fresh[0].r.p) + ' في ' + fresh[0].s + (fresh.length > 1 ? '، و' + (fresh.length - 1) + ' غيره' : ''));
  toldMet = new Set(met.map(({ s, r }) => r.b.n + '|' + s + '|' + r.p));
}
let shareText = '';
function drawBasket() {
  $('basketBtn').textContent = '🛒 السلة' + (basket.length ? ' (' + basket.length + ')' : '');
  if (!city) return;
  const groups = basketByStore();
  drawAlerts(groups);
  if (!$('basketDlg').open) return;
  let total = 0, text = '', priced = '';
  const html = [...groups].map(([s, rows]) => {
    const sub = rows.reduce((t, r) => t + r.p * r.b.q, 0);
    total += sub;
    // The message is only what to buy where: the store, then its items (no prices, no totals).
    text += (text ? '\n\n' : '') + s + ':\n' + rows.map(r => '- ' + r.b.n + (r.b.q > 1 ? ' ×' + r.b.q : '')).join('\n');
    // The copied list ("مشاركة القائمة") has the prices, each store's sum and the cheapest total.
    priced += '\n\n🏪 ' + s + ':\n' + rows.map(r => '- ' + r.b.n + (r.b.q > 1 ? ' ×' + r.b.q : '') + (r.p ? ': ' + money(r.p * r.b.q) : '')).join('\n') + (sub ? '\nالمجموع: ' + money(sub) : '');
    return '<section class="bstore"><h3>من ' + esc(s) + '</h3>' + rows.map(r => {
      const d = r.stale ? null : dealFor(r.b, r.p), goal = +r.b.target > 0;
      return '<div class="brow' + (r.met ? ' met' : '') + '"><span>' + esc(r.b.n) + (r.stale ? ' <small class="stale">آخر سعر معروف</small>' : '') +
        (r.hit ? '<small class="hit">' + esc(r.hit) + '</small>' : '') +
        (d ? '<small class="deal">💡 ' + esc(d.deal.t) + ' في ' + esc(storeName(d)) + ': ' + money(d.price) + '، أي ' + money(d.deal.per) + ' للحبة' +
          (r.p ? ' بدل ' + money(r.p) : '') + '. اشترِ ' + d.deal.n + ' بدل ' + r.b.q + ' لتستفيد. <span class="muted">(' + esc(d.name) + ')</span></small>' : '') +
        (goal ? '<small class="goal' + (r.met ? ' met' : '') + '">' + (r.met ? '🔔 وصل إلى سعرك: ' : '🎯 سعرك: ') + money(+r.b.target) + '</small>' : '') +
        '</span><button type="button" class="bell" data-g="' + r.i + '" aria-label="' + (goal ? 'غيّر السعر الذي يناسبك' : 'نبّهني عند سعر معيّن') + '">' + (goal ? '🔔' : '🔕') + '</button>' +
        '<span class="qty"><button type="button" data-i="' + r.i + '" data-d="-1" aria-label="أنقص">−</button>' + r.b.q +
        '<button type="button" data-i="' + r.i + '" data-d="1" aria-label="زد">+</button></span><b>' + (r.p ? money(r.p * r.b.q) : '') + '</b>' +
        '<button type="button" class="del" data-i="' + r.i + '" aria-label="احذف">✕</button></div>';
    }).join('') + '<div class="muted">المجموع من ' + esc(s) + ': ' + money(sub) + '</div></section>';
  }).join('');
  const c = cities.find(x => x.id === city);
  shareText = '🛒 قائمة المقاضي' + (c ? ' في ' + c.ar : '') + ' (أرخص متجر لكل صنف)' + priced + '\n\n💰 أرخص إجمالي تقريبي: ' + money(total) +
    '\nالأسعار من وفر: https://emadeq33.github.io/wafer/?city=' + city;
  $('basketList').innerHTML = html || '<p class="muted">السلة فارغة. اكتب صنفًا في الخانة أعلاه، أو اضغط «＋ السلة» على أي منتج.</p>';
  $('basketTotal').textContent = basket.length ? 'المجموع التقريبي: ' + money(total) : '';
  $('basketSend').hidden = $('basketShare').hidden = !basket.length;
  // Phone: wa.me goes straight into the app. Computer: wa.me shows a "Share on WhatsApp" page, so open the installed app directly.
  const phone = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
  $('basketSend').href = (phone ? 'https://wa.me/?text=' : 'whatsapp://send?text=') + encodeURIComponent(text);
  $('basketSend').target = phone ? '_blank' : '_self';
}
$('basketBtn').onclick = () => { if (!shelf) loadShelf(); $('basketDlg').showModal(); drawBasket(); };
$('addForm').onsubmit = e => {
  e.preventDefault();
  const n = $('addQ').value.trim().replace(/\s+/g, ' ');
  if (!terms(n).length) return;
  addToBasket(['q:' + n], n);
  $('addQ').value = '';
  const p = Object.values(pricesOf(['q:' + n])).sort((x, y) => x[0] - y[0])[0];
  toast(p ? 'أرخص سعر لـ«' + n + '»: ' + money(p[0]) : (shelf ? 'لم نجد «' + n + '» في أسعار مدينتك اليوم.' : 'جارٍ تحميل الأسعار…'));
};
$('basketShare').onclick = async () => {
  try { await navigator.clipboard.writeText(shareText); }
  catch (e) { // older browsers: copy through a hidden text box
    const t = document.createElement('textarea');
    t.value = shareText; $('basketDlg').append(t); t.select();
    const ok = document.execCommand('copy'); t.remove();
    if (!ok) return toast('تعذّر النسخ. استخدم زر واتساب.');
  }
  toast('نُسخت القائمة بالأسعار. الصقها في واتساب.');
};
$('alerts').onclick = () => $('basketBtn').click();
$('basketList').onclick = e => {
  const g = e.target.closest('button[data-g]');
  if (g) {
    const b = basket[+g.dataset.g];
    const v = prompt('اكتب السعر الذي يناسبك لـ«' + b.n + '» بالريال، ونخبرك عندما يصل إليه. اتركه فارغًا لإلغاء التنبيه.', b.target || '');
    if (v === null) return;
    const n = parseFloat(v.replace(/[٠-٩]/g, d => d.charCodeAt(0) - 1632).replace('٫', '.'));
    if (n > 0 && n < 100000) b.target = Math.round(n * 100) / 100; else delete b.target;
    return saveBasket();
  }
  const t = e.target.closest('button[data-i]');
  if (!t) return;
  const i = +t.dataset.i;
  if (t.classList.contains('del') || basket[i].q + +t.dataset.d < 1) basket.splice(i, 1); else basket[i].q += +t.dataset.d;
  saveBasket();
};
$('basketClear').onclick = () => { basket = []; saveBasket(); };
drawBasket();
// Signed in before this file loaded: apply it now that the favourites and the basket exist.
if (window.cloud && cloud.last) onCloud(...cloud.last);
start();
