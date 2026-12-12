// Shows WattIf's saved results (made by `uv run wattif-site`). It never works out a forecast.
const $ = q => document.querySelector(q), all = q => [...document.querySelectorAll(q)];
const mix = (a, b, k) => 'rgb(' + a.map((x, i) => Math.round(x + (b[i] - x) * Math.max(0, Math.min(1, k)))) + ')';
const nice = d => new Date(d + 'T12:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

// Thousands of metres on the British National Grid: x, y, size, then where the label goes.
const TOWNS = { london: ['London', 530, 180, 95, 34, -30], birmingham: ['Birmingham', 407, 287, 62, 22, -16], manchester: ['Manchester', 384, 398, 60, -166, 4], leeds: ['Leeds', 430, 434, 52, 22, -10], glasgow: ['Glasgow', 259, 665, 46, 22, -12], cardiff: ['Cardiff', 318, 176, 36, -112, 8] };
// Where power arrives or leaves: name, landing point, far end (drawn short), label place, and the cables that count.
const LINKS = [['Norway', 431, 581, 690, 735, 560, 790, ['INTNSL']], ['Denmark', 540, 338, 730, 420, 635, 480, ['INTVKL']], ['Netherlands', 588, 176, 745, 260, 618, 318, ['INTNED']], ['Belgium', 633, 161, 745, 145, 655, 108, ['INTNEM']], ['France', 560, 110, 560, 15, 575, 22, ['INTFR', 'INTIFA2', 'INTELEC']], ['Ireland', 210, 300, 40, 320, 5, 372, ['INTEW', 'INTGRNL']], ['N. Ireland', 210, 580, 80, 560, 5, 520, ['INTIRL']]];
const WEATHER = { real: 'As forecast', cold: '5° colder', warm: '5° warmer', sunny: 'Sunnier', grey: 'Cloudier', windy: 'Windier' };
const RARE = [0, 22.7]; // day averages beyond the coldest and hottest 1% since 2016: WattIf has hardly seen any
const CHANGED = { cold: 'If it turned 5° colder', warm: 'If it turned 5° warmer', sunny: 'If it were sunnier', grey: 'If it were cloudier', windy: 'If it were windier' };

let days, D, n, t = 0, play = !still, tab = 'plan', sky = 'real', shown, from, to, tween = 1, drawn = -1, asked, lo, hi;

function buildMap(regions) {
  $('#map').setAttribute('viewBox', '-10 -10 800 1090');
  $('#map').innerHTML = '<defs><radialGradient id="g"><stop offset="0" stop-color="#fff3c4" stop-opacity=".95"/><stop offset=".25" stop-color="#ffdf8a" stop-opacity=".5"/><stop offset="1" stop-color="#ffdf8a" stop-opacity="0"/></radialGradient></defs>' +
    regions.map(r => `<path class="land" data-id="${r.id}" d="${r.d}"/>`).join('') +
    '<rect x="505" y="5" width="120" height="132" fill="none" stroke="#fff4" stroke-dasharray="4 5"/><g id="towns">' +
    Object.entries(TOWNS).map(([k, [name, x, y, r, dx, dy]]) => `<circle class="glow" cx="${x}" cy="${1070 - y}" r="${r}" fill="url(#g)"/><circle cx="${x}" cy="${1070 - y}" r="5" fill="#fff"/><text class="lab" data-c="${k}" x="${x + dx}" y="${1070 - y + dy}">${name} <tspan class="deg"></tspan></text>`).join('') + '</g><g id="links">' +
    LINKS.map(([name, x, y, u, v, a, b], i) => `<g data-l="${i}"><path class="cable" d="M${u} ${1070 - v}L${x} ${1070 - y}"/><text class="lab" x="${a}" y="${1070 - b}"><tspan>${name}</tspan><tspan class="mw" x="${a}" dy="24"></tspan></text></g>`).join('') + '</g>';
}

async function openDay(date) {
  asked = date;
  const r = await fetch(`data/${date}.json`);
  if (!r.ok) throw new Error(`No file for ${date}`);
  const next = await r.json();
  if (asked !== date) return; // a later click won
  D = next; n = D.times.length; sky = 'real'; shown = D.what.real; tween = 1; t = still ? n / 2 : 0;
  const every = [...Object.values(D.what).flatMap(w => [...w.low, ...w.high]), ...D.used.filter(v => v !== null)];
  lo = Math.min(...every); hi = Math.max(...every);
  $('#date').value = date; $('#slide').max = n - 1;
  words();
}

function setSky(k) { if (k === sky) return; from = shown; to = D.what[k]; sky = k; tween = still ? 1 : 0; if (still) shown = to; words(); }

function words() {
  $('#key').textContent = tab === 'real' ? 'White is what Britain used. Orange is what WattIf planned.' : sky === 'real' ? 'Orange is WattIf\'s plan. The shaded area is where the day is most likely to land.' : 'Orange is the new plan. The dotted line is the plan before the weather changed.';
  drawn = -1;
  const real = tab === 'real', base = D.what.real, w = D.what[sky], plan = base.total;
  all('#tabs button').forEach(b => b.setAttribute('aria-pressed', b.dataset.tab === tab));
  all('#buttons button').forEach(b => b.setAttribute('aria-pressed', b.dataset.sky === sky));
  $('#weather').hidden = real; $('#links').style.display = real ? '' : 'none'; $('#towns').style.display = real ? 'none' : '';
  if (real) {
    const missing = D.used.filter(v => v === null).length, used = D.used.reduce((a, v, i) => a + (v ?? base.plan[i]), 0) / 2, off = plan - used;
    $('#lead').textContent = nice(D.date); $('#big').textContent = `${Math.round(used)} GWh used`;
    $('#why').textContent = Math.abs(off) < .5 ? `WattIf planned ${plan} GWh, almost exactly right over the day.` : `WattIf planned ${plan} GWh. Over the whole day that was ${Math.max(1, Math.round(Math.abs(off)))} GWh too ${off > 0 ? 'much' : 'little'}.`;
    if (missing) $('#why').textContent += ` ${missing} half-hours have no record, so the plan fills them in.`;
  } else {
    const k = (w.total - plan) / plan * 100;
    $('#lead').textContent = sky === 'real' ? `For ${nice(D.date)}, WattIf would buy` : `${CHANGED[sky]}, WattIf would buy`;
    $('#big').textContent = `${w.total} GWh`;
    $('#why').textContent = sky === 'real' ? 'That is about what all of Britain should need for the day.' : Math.abs(k) < .5 ? 'That is almost the same as before.' : `That is ${Math.abs(k).toFixed(0)}% ${k > 0 ? 'more' : 'less'} than with the real forecast.`;
    const then = days.find(d => d.date === D.date).temp + ({ cold: -5, warm: 5 }[sky] ?? 0);
    if (sky === 'cold' && then < RARE[0] || sky === 'warm' && then > RARE[1]) $('#why').textContent += ` Days this ${sky === 'cold' ? 'cold' : 'hot'} are very rare, so the real change could be bigger.`;
  }
}

// One plain sentence for the moment, worked out from the day's own shape.
function moment(i) {
  const a = tab === 'real' ? D.used.map((v, k) => v ?? D.what.real.plan[k]) : D.what[sky].plan, top = a.indexOf(Math.max(...a)), low = a.indexOf(Math.min(...a)), h = +D.times[i].slice(0, 2);
  const slope = a[Math.min(n - 1, i + 1)] - a[Math.max(0, i - 1)];
  if (Math.abs(i - top) <= 1) return 'The busiest time of the day';
  if (Math.abs(i - low) <= 1) return 'The quietest time of the day';
  if (h < 6 && i < top) return 'Most of Britain is asleep';
  if (h < 10 && slope > .5) return 'Britain is waking up';
  if (h >= 10 && h < 16 && D.sun[i] > 250) return 'Solar panels are covering some of the need';
  if (i < top) return h < 15 ? 'The day is in full swing' : 'Building up to the evening';
  return h >= 20 ? 'Britain is winding down' : 'The day is in full swing';
}

function draw() {
  const i = Math.min(n - 1, Math.floor(t)), real = tab === 'real', light = Math.sqrt(Math.min(1, (D.sun[i] ?? 0) / 600)), need = real ? D.used[i] ?? D.what.real.plan[i] : D.what[sky].plan[i];
  $('#sea').style.background = mix([13, 41, 58], [58, 138, 158], light);
  const shift = { cold: -5, warm: 5 }[sky] ?? 0, land = mix([46, 78, 88], [196, 204, 168], light);
  all('.land').forEach(p => { const w = D.wind[p.dataset.id]?.[i]; p.style.fill = !real ? land : w == null ? '#6d7f85' : mix([196, 208, 200], [14, 92, 150], w / 100); });
  all('.glow').forEach(c => c.style.opacity = (.25 + .75 * (need - lo) / (hi - lo)) * (1 - .55 * light));
  for (const c in TOWNS) { const v = D.temp[c][i]; $(`[data-c=${c}] .deg`).textContent = v == null ? '' : `${v + (real ? 0 : shift)}°`.replace('-', '−'); }
  if (real) LINKS.forEach(([, , , , , , , codes], k) => {
    const mw = codes.reduce((a, c) => a + (D.cables[c]?.[i] ?? 0), 0), g = $(`[data-l="${k}"]`), idle = Math.abs(mw) < .05;
    g.style.display = idle ? 'none' : ''; g.querySelector('.cable').classList.toggle('out', mw < 0);
    g.querySelector('.mw').textContent = `${mw > 0 ? 'sending' : 'receiving'} ${Math.abs(mw).toFixed(1)} GW`;
  });
  $('#clock').textContent = D.times[i]; $('#what').textContent = real && Object.values(D.wind).some(w => w[i] != null) ? 'Bluer areas are getting more of their electricity from wind' : moment(i);
  $('#slide').value = i; $('#slide').setAttribute('aria-valuetext', `${D.times[i]}, ${need} GW`);
  chart(i, need);
}

function chart(i, need) {
  const W = $('#chart').clientWidth, H = 170, x = k => 4 + k / (n - 1) * (W - 8), y = v => 34 + (hi - v) / (hi - lo) * (H - 62), real = tab === 'real';
  const pts = a => a.map((v, k) => v == null ? null : `${x(k).toFixed(1)} ${y(v).toFixed(1)}`).filter(Boolean), w = shown;
  let s = `<path d="M${pts(w.high).join('L')}L${pts(w.low).reverse().join('L')}Z" fill="#7fd0d6" opacity="${real ? .14 : .28}"/>`;
  if (sky !== 'real') s += `<path d="M${pts(D.what.real.plan).join('L')}" fill="none" stroke="#a9c3c9" stroke-width="2" stroke-dasharray="3 6"/>`;
  s += `<path d="M${pts(w.plan).join('L')}" fill="none" stroke="#ff7a59" stroke-width="3.5" stroke-linejoin="round"/>`;
  if (real) s += `<path d="M${pts(D.used.slice(0, Math.max(2, i + 1))).join('L')}" fill="none" stroke="#fff" stroke-width="3.5" stroke-linejoin="round"/>`;
  for (const [h, name] of [['00:00', 'Midnight'], ['06:00', '6am'], ['12:00', 'Noon'], ['18:00', '6pm']]) s += `<text x="${x(D.times.indexOf(h))}" y="${H - 4}" font-size="14" fill="#a9c3c9">${name}</text>`;
  const at = real ? need : w.plan[i], right = i > n * .7;
  s += `<line x1="${x(i)}" x2="${x(i)}" y1="26" y2="${H - 22}" stroke="#fff" stroke-opacity=".35"/><circle cx="${x(i)}" cy="${y(at)}" r="7" fill="${real ? '#fff' : '#ff7a59'}" stroke="#081b24" stroke-width="3"/><text x="${x(i) + (right ? -8 : 8)}" y="18" text-anchor="${right ? 'end' : 'start'}" font-size="17" font-weight="800" fill="#f4f1e6">${at.toFixed(0)} GW ${real ? 'used' : 'needed'}</text>`;
  $('#chart').innerHTML = s;
  $('#chart').setAttribute('aria-label', `Electricity through the day. Orange is WattIf's plan, the shaded area is the likely range${real ? ', white is what was used' : ''}.`);
}

// Weather over the map: an illustration of the chosen change, driven by the forecast wind and sunshine.
const bits = Array.from({ length: 130 }, () => [Math.random(), Math.random(), .5 + Math.random()]);
function weather(now) {
  const c = $('#sky'), W = c.clientWidth, H = c.clientHeight, g = c.getContext('2d');
  if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
  g.clearRect(0, 0, W, H);
  if (tab === 'real' || still) return;
  const s = now / 1000, i = Math.min(n - 1, Math.floor(t)), breeze = (D.breeze[i] ?? 10) * (sky === 'windy' ? 1.5 : 1);
  if (sky === 'cold') { g.fillStyle = '#ffffffcc'; for (const [a, b, z] of bits) { g.beginPath(); g.arc(((a + Math.sin(s * z + b * 9) * .015) % 1) * W, ((b + s * .05 * z) % 1) * H, 1.6 * z, 0, 7); g.fill(); } return; }
  if (sky === 'sunny' || sky === 'warm') { const r = g.createRadialGradient(W * .9, 0, 0, W * .9, 0, W * .95); r.addColorStop(0, sky === 'sunny' ? '#ffe9a088' : '#ff9a5c77'); r.addColorStop(1, '#ffe9a000'); g.fillStyle = r; g.fillRect(0, 0, W, H); if (sky === 'warm') return; }
  if (sky === 'grey') { g.fillStyle = '#b9c4c82b'; for (const [a, b, z] of bits.slice(0, 16)) { g.beginPath(); g.ellipse(((a + s * .008 * z) % 1.3 - .15) * W, b * H, 120 * z, 44 * z, 0, 0, 7); g.fill(); } return; }
  const strong = sky === 'windy'; g.strokeStyle = strong ? '#ffffffaa' : '#ffffff33'; g.lineWidth = strong ? 2 : 1.2;
  for (const [a, b, z] of bits.slice(0, strong ? 110 : 45)) { const x = ((a + s * breeze * .006 * z) % 1.2 - .1) * W, y = b * H, l = breeze * z * 1.6; g.beginPath(); g.moveTo(x, y); g.lineTo(x + l, y - l * .12); g.stroke(); }
}

let last = 0;
function tick(now) {
  const dt = Math.min(100, now - last); last = now; requestAnimationFrame(tick);
  if (tween < 1) { tween = Math.min(1, tween + dt / 600); const e = 1 - (1 - tween) ** 3, m = k => from[k].map((v, j) => v + (to[k][j] - v) * e); shown = tween === 1 ? to : { plan: m('plan'), low: m('low'), high: m('high') }; drawn = -1; }
  if (play) { t += dt / 330; if (t >= n) t = 0; weather(now); } else if (drawn < 0) weather(now);
  if (Math.floor(t) !== drawn) { draw(); drawn = Math.floor(t); }
}
function setPlay(on) { play = on; $('#play').textContent = on ? '❚❚' : '▶'; $('#play').setAttribute('aria-label', on ? 'Pause' : 'Play'); $('#sea').classList.toggle('still', !on); }

const failed = e => { console.error(e); $('#lead').textContent = 'This day didn\'t load.'; $('#big').textContent = ''; $('#why').textContent = 'Try another day, or reload the page.'; };
const visit = date => { history.replaceState(null, '', `#${date}`); return openDay(date).catch(failed); };

async function start() {
  const [a, b] = await Promise.all(['data/days.json', 'map.json'].map(f => fetch(f).then(r => { if (!r.ok) throw new Error(f); return r.json(); })));
  days = a; buildMap(b);
  const has = d => days.some(x => x.date === d), first = location.hash.slice(1), best = f => days.reduce((x, y) => f(y) > f(x) ? y : x).date;
  $('#buttons').innerHTML = Object.entries(WEATHER).map(([k, v]) => `<button data-sky="${k}">${v}</button>`).join('');
  $('#buttons').onclick = e => e.target.dataset.sky && setSky(e.target.dataset.sky);
  $('#tabs').onclick = e => { if (!e.target.dataset.tab) return; tab = e.target.dataset.tab; sky = 'real'; shown = D.what.real; tween = 1; if (!still) t = 0; words(); };
  $('#date').min = days[0].date; $('#date').max = days.at(-1).date;
  $('#date').onchange = e => { if (has(e.target.value)) visit(e.target.value); else e.target.value = D.date; };
  $('#cold').onclick = () => visit(best(d => -d.temp)); $('#hot').onclick = () => visit(best(d => d.temp)); $('#any').onclick = () => visit(days[Math.floor(Math.random() * days.length)].date);
  $('#play').onclick = () => setPlay(!play); $('#slide').oninput = e => { t = +e.target.value; setPlay(false); };
  addEventListener('resize', () => { drawn = -1; });
  setPlay(play);
  await openDay(has(first) ? first : days.at(-2).date);
  requestAnimationFrame(tick);
}
start().catch(failed);
