'use strict';
// وفر: the city is picked once and kept in this browser; only that city's file is loaded,
// so stores without a branch there never show up.
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
// Keywords are in the folded form the job writes to "key" (ة→ه, ى→ي, أ→ا).
const CATS = [
  ['all', 'الكل', ''],
  ['produce', 'خضار وفواكه', 'طماطم|خيار|بطاطس|بصل|موز|تفاح|برتقال|ليمون|خس|جزر|عنب|فراوله|مانجو|خضار|فواكه'],
  ['dairy', 'ألبان', 'حليب|لبن|زبادي|جبن|قشطه|زبده|روب|لبنه'],
  ['meat', 'لحوم ودواجن', 'دجاج|لحم|غنم|بقر|سمك|روبيان|نقانق|برجر|مفروم|صدور'],
  ['pantry', 'مواد غذائية', 'ارز|سكر|زيت|طحين|مكرونه|معكرونه|شاي|قهوه|عدس|فول|تونه|معلبات'],
  ['drinks', 'مشروبات', 'ماء|مياه|عصير|مشروب|بيبسي|كولا|شراب'],
  ['care', 'عناية شخصية', 'شامبو|صابون|معجون|فرشاه|مزيل|كريم|حفاضات|مناديل|بلسم'],
  ['clean', 'منظفات', 'منظف|كلور|مسحوق|غسيل|معطر|جلي']
];
let cities = [], stores = {}, offers = [], cat = 'all';

const catOf = o => o.cat || (CATS.find(c => c[2] && new RegExp(c[2]).test(o.key)) || ['other'])[0];
const money = n => n.toFixed(2).replace(/\.00$/, '') + ' ر.س';
const storeName = o => stores[o.store] ? stores[o.store].ar : (o.sn || o.store);

function render() {
  const q = $('q').value.trim().toLowerCase();
  const groups = new Map();
  for (const o of offers) {
    if (cat !== 'all' && catOf(o) !== cat) continue;
    if (q && !o.name.toLowerCase().includes(q) && !o.key.includes(q)) continue;
    if (!groups.has(o.key)) groups.set(o.key, []);
    groups.get(o.key).push(o);
  }
  $('list').innerHTML = [...groups.values()].map(g => {
    g.sort((a, b) => a.price - b.price);
    const best = g[0];
    return '<article class="card">' + (best.img ? '<img class="pic" src="' + esc(best.img) + '" alt="" loading="lazy">' : '') + '<h3>' + esc(best.name) + '</h3>' +
      '<div class="best"><b>' + money(best.price) + '</b>' + (best.was ? '<span class="was">' + money(best.was) + '</span>' : '') +
      '<span class="tag">الأرخص: ' + esc(storeName(best)) + '</span></div>' +
      '<div class="muted">' + (best.until ? 'حتى ' + esc(best.until) + ' · ' : '') + '<a href="' + esc(best.url) + '" target="_blank" rel="noopener">النشرة</a></div>' +
      (g.length > 1 ? '<ul>' + g.map(o => '<li><a href="' + esc(o.url) + '" target="_blank" rel="noopener">' + esc(storeName(o)) + '</a><span>' + money(o.price) + '</span></li>').join('') + '</ul>' : '') +
      '</article>';
  }).join('');
  $('info').textContent = groups.size ? 'عدد الأصناف: ' + groups.size : (offers.length ? 'لا نتائج.' : 'لا توجد عروض لمدينتك اليوم بعد.');
}

function drawCats() {
  $('cats').innerHTML = CATS.map(c => '<button type="button" data-c="' + c[0] + '" class="' + (c[0] === cat ? 'on' : '') + '" aria-pressed="' + (c[0] === cat) + '">' + c[1] + '</button>').join('');
}

async function loadCity(id) {
  const c = cities.find(x => x.id === id);
  if (!c) return $('dlg').showModal();
  localStorage.setItem('wafer-city', id);
  $('where').textContent = '📍 ' + c.ar;
  try {
    const r = await fetch('offers/' + id + '.json', { cache: 'no-cache' });
    const d = r.ok ? await r.json() : { offers: [] };
    offers = d.offers;
  } catch (e) { offers = []; }
  render();
}

async function start() {
  [cities, stores] = await Promise.all([fetch('cities.json').then(r => r.json()), fetch('stores.json').then(r => r.json())]);
  stores = Object.fromEntries(stores.map(s => [s.id, s]));
  $('cities').innerHTML = cities.map(c => '<button type="button" data-city="' + c.id + '">' + esc(c.ar) + '</button>').join('');
  drawCats();
  loadCity(localStorage.getItem('wafer-city'));
}

$('cities').onclick = e => { const b = e.target.closest('[data-city]'); if (b) { $('dlg').close(); loadCity(b.dataset.city); } };
$('cats').onclick = e => { const b = e.target.closest('[data-c]'); if (b) { cat = b.dataset.c; drawCats(); render(); } };
$('pick').onclick = () => $('dlg').showModal();
$('q').oninput = render;
start();
