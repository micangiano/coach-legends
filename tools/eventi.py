"""Eventi di Dragon Ball Legends del giorno, da dblegends.net, con premi, valore e priorità.

Uso (dalla radice della repo):
  python3 -I .claude/skills/dbl-coach/scripts/eventi.py <cartella_di_lavoro> [--data AAAA-MM-GG]

Scrive in <cartella_di_lavoro>:
  oggi.json   documento per l'app (collection "events", doc "today" e doc "<data>")
  oggi.md     lo stesso in testo, da salvare in coaching/eventi/<data>.md

Fonti: https://dblegends.net/events (elenco con date), /event/<id> (stage, stamina, premi),
/shops e /shops/<id> (cosa si compra con le medaglie dell'evento).
La squadra di Anam (per riconoscere Z Power e premi utili) è in coaching/eventi/config.json.
"""
import html, json, os, re, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../..'))
# EVENTI_CONFIG: altro config (es. squadra vuota per l'aggiornamento automatico pubblico)
CONF = json.load(open(os.environ.get('EVENTI_CONFIG') or os.path.join(ROOT, 'coaching/eventi/config.json'), encoding='utf8'))
TZ = ZoneInfo(CONF.get('fuso', 'Europe/Rome'))
ROSTER = {int(k): v for k, v in CONF['squadra'].items()}
SITE = 'https://dblegends.net'


def fetch(path):
    for a in range(4):
        r = subprocess.run(['curl', '-sSL', '--max-time', '60', SITE + path], capture_output=True)
        if r.returncode == 0 and len(r.stdout) > 3000:
            time.sleep(0.3)
            return r.stdout.decode('utf8', 'ignore')
        time.sleep(2 * (a + 1))
    raise RuntimeError('download fallito: ' + path)


def script_json(t, sid):
    m = re.search(r'<script id="%s"[^>]*>(.*?)</script>' % sid, t, re.S)
    return json.loads(m.group(1)) if m else None


def base(p):
    return p.rsplit('/', 1)[-1] if p else ''


def when(ts):
    return datetime.fromtimestamp(ts, TZ)


def fmt(ts):
    d = when(ts)
    g = ['lun', 'mar', 'mer', 'gio', 'ven', 'sab', 'dom'][d.weekday()]
    return f"{g} {d.day}/{d.month} {d:%H:%M}"


# ---------- negozi ----------
def shops_index():
    d = script_json(fetch('/shops'), 'shops')['shops']
    cur = {}  # icona -> (nome valuta, [shop ids])
    for s in d:
        for icon, name in s.get('cur', []):
            c = cur.setdefault(base(icon), [name, []])
            c[1].append(s)
    return d, cur


_shop_cache = {}


def shop_items(sid):
    if sid not in _shop_cache:
        s = script_json(fetch('/shops/' + sid), 'shops')['shop']
        items = []
        for tab in s.get('tabs', []):
            for it in tab['items']:
                link = it['it'].get('link') or ''
                m = re.search(r'/(\d+)$', link)
                items.append(dict(name=it['it']['name'], kind=it['it'].get('k') or '', num=it['num'],
                                  cost=[(c[1], c[2]) for c in it['cost']], lim=it['lim'], day=it['day'],
                                  rec=bool(it.get('rec')), cid=int(m.group(1)) if m and 'power' in link else None,
                                  zenkai='zenkai' in link))
        _shop_cache[sid] = dict(id=sid, name=s['name'], items=items, b=s.get('b'), e=s.get('e'))
    return _shop_cache[sid]


def roster_hit(it):
    if it['cid'] in ROSTER:
        return ROSTER[it['cid']]
    return None


def summarize_shop(sid, now, eid=None):
    s = shop_items(sid)
    cc, cc_cost, best, team = 0, {}, [], []
    for it in s['items']:
        lim = it['lim'] or 0
        cost = it['cost'][0] if it['cost'] else ('?', 0)
        if it['name'].startswith('Chrono Crystal') and lim:
            cc += it['num'] * lim
            cc_cost[cost[0]] = cc_cost.get(cost[0], 0) + cost[1] * lim
        r = roster_hit(it)
        label = f"{it['name']} ×{it['num']:,}".replace(',', '.') + f" ({cost[1]:,} {cost[0]}".replace(',', '.') + (f", max {lim})" if lim else ")")
        if r:
            team.append(f"{label} → {r}" + (' (Zenkai)' if it['zenkai'] else ''))
        elif it['rec'] and not it['name'].startswith('Chrono Crystal') and it['cid'] is None:
            best.append(label)
    return dict(id=sid, nome=s['name'], proprio=str(eid) == str(sid), cc=cc, cc_costo={k: v for k, v in cc_cost.items()},
                consigliati=list(dict.fromkeys(best))[:8], squadra=list(dict.fromkeys(team)))


# ---------- evento ----------
SEC = {'Drops': 'drop', 'First-Clear Rewards': 'prima', 'Challenges': 'sfide', 'Point Rewards': 'punti'}
SEC_IT = {'drop': 'drop', 'prima': 'prima vittoria', 'sfide': 'sfide', 'punti': 'premi a punti'}


def parse_event(eid, cur_index):
    t = fetch('/event/%d' % eid)
    body = t[t.find('<main'):] if '<main' in t else t
    stages = re.split(r'<details class="stg"', body)[1:]
    tot = {'prima': {}, 'sfide': {}, 'drop': {}, 'punti': {}}
    stamina = 0
    medals = set()
    team = []
    for st in stages:
        m = re.search(r'Stamina <b>([\d,]+)</b>', st)
        stamina += int(m.group(1).replace(',', '')) if m else 0
        parts = re.split(r'class="stg-h">', st)
        for p in parts[1:]:
            head = html.unescape(re.match(r'([^<]*)', p).group(1)).strip()
            sec = SEC.get(head)
            if not sec:
                continue
            for a, inner in re.findall(r'<span class="stg-it"([^>]*)>(.*?)</span>', p):
                ti = re.search(r'title="([^"]*)"', a)
                src = re.search(r'src="([^"]+)"', inner)
                q = re.search(r'&times;([\d,]+)', inner)
                name = html.unescape(ti.group(1)) if ti else '?'
                icon = base(src.group(1)) if src else ''
                if icon in cur_index:
                    name = cur_index[icon][0]
                    medals.add(icon)
                elif name == 'Exchange Medal' and icon:
                    name = 'Medaglia ' + icon.replace('Cmn_icnEMedal_', '').replace('L.webp', '')
                n = int(q.group(1).replace(',', '')) if q else 0
                if name.startswith('Chrono Crystal'):
                    name = 'Chrono Crystal'
                zp = re.match(r'(?:ZpIco|PleIco)_0*(\d+)_', icon)
                if zp and int(zp.group(1)) in ROSTER:
                    team.append(f"{name} ×{n} ({SEC_IT[sec]}) → {ROSTER[int(zp.group(1))]}")
                tot[sec][name] = tot[sec].get(name, 0) + n
    return dict(n_stage=len(stages), stamina=stamina, premi=tot, medaglie=sorted(medals), squadra=list(dict.fromkeys(team)))


TIPI = [('Raid', 'Raid'), ('Co-Op', 'Co-op'), ('PvP', 'PvP'), ('Rush', 'Rush'), ('WEEKEND', 'Weekend'),
        ('Double-Up', 'Doppio premio'), ('Login', 'Login'), ('Summon', 'Biglietti evocazione'),
        ('Z Power', 'Z Power'), ('Zenkai', 'Zenkai'), ('Zeni', 'Zeni'), ('Training', 'Allenamento'),
        ('Equipment', 'Equip'), ('Supporter', 'Supporter'), ('Arts', 'Arts')]


def tipo(name):
    for k, v in TIPI:
        if k.lower() in name.lower():
            return v
    return 'Storia/evento'


def main():
    work = sys.argv[1]
    os.makedirs(work, exist_ok=True)
    now_dt = datetime.now(TZ)
    if '--data' in sys.argv:
        now_dt = datetime.fromisoformat(sys.argv[sys.argv.index('--data') + 1]).replace(hour=12, tzinfo=TZ)
    now = now_dt.timestamp()
    day = now_dt.strftime('%Y-%m-%d')

    evs = script_json(fetch('/events'), 'events')
    shops, cur_index = shops_index()
    active_shops = {s['id']: s for s in shops if (s.get('b') or 0) <= now <= (s.get('e') or 9e12)}

    attivi = [e for e in evs if not e['perm'] and e['begin'] <= now <= e['end']]
    prossimi = [e for e in evs if not e['perm'] and now < e['begin'] <= now + 3 * 86400]
    lunghi_limite = now + CONF.get('giorni_lungo', 45) * 86400

    out = []
    for e in sorted(attivi, key=lambda e: e['end']):
        d = parse_event(e['id'], cur_index)
        cc = sum(v for sec in ('prima', 'sfide', 'punti') for k, v in d['premi'][sec].items() if k == 'Chrono Crystal')
        negozi = []
        for icon in d['medaglie']:
            for s in cur_index[icon][1]:
                if s['id'] in active_shops and s.get('k') in ('event', 'coins') and s['id'] not in [n['id'] for n in negozi]:
                    negozi.append(summarize_shop(s['id'], now, e['id']))
        ore = (e['end'] - now) / 3600
        lungo = e['end'] > lunghi_limite
        # CC del negozio: solo se il negozio è dell'evento (medaglie solo da qui);
        # i negozi condivisi (es. medaglie del Festival) si contano una volta nel totale
        cc_neg = sum(n['cc'] for n in negozi if n['proprio'])
        squadra = d['squadra'] + [x for n in negozi for x in n['squadra']]
        altro = {k: v for sec in ('prima', 'sfide', 'punti') for k, v in d['premi'][sec].items()
                 if k not in ('Chrono Crystal', 'Zeni') and v}
        drop = [k for k in d['premi']['drop'] if k not in ('Zeni',)]
        # priorità
        if lungo:
            pr, why = 3, 'evento lungo o permanente: quando hai stamina libera'
        elif ore <= 24 and (cc or cc_neg or squadra):
            pr, why = 1, f'scade tra {int(ore)} ore'
        elif cc + cc_neg >= CONF.get('soglia_cc', 300) or squadra:
            pr, why = 1 if ore <= 72 else 2, ('premi per la tua squadra' if squadra else f'{cc + cc_neg:,} Chrono Crystal in palio'.replace(',', '.'))
        elif any(not n['proprio'] and n['cc'] >= CONF.get('soglia_cc', 300) for n in negozi):
            big = max((n for n in negozi if not n['proprio']), key=lambda n: n['cc'])
            pr, why = (1 if ore <= 72 else 2), f"medaglie per il negozio {big['nome']} (fino a {big['cc']:,} CC in tutto)".replace(',', '.')
        elif cc or cc_neg:
            pr, why = 2, f'{cc + cc_neg} Chrono Crystal in palio'
        else:
            pr, why = 3, 'premi minori (materiali, Zeni, medaglie generiche)'
        out.append(dict(id=e['id'], nome=e['name'], tipo=tipo(e['name']), inizio=fmt(e['begin']), fine=fmt(e['end']),
                        ore_rimaste=round(ore), lungo=lungo, stage=d['n_stage'], stamina=d['stamina'],
                        cc_diretti=cc, cc_negozio=cc_neg, altri_premi=altro, drop=drop[:6], negozi=negozi,
                        squadra=squadra, priorita=pr, motivo=why,
                        link=f'{SITE}/event/{e["id"]}'))
    out.sort(key=lambda x: (x['priorita'], x['ore_rimaste'] if not x['lungo'] else 1e9, -(x['cc_diretti'] + x['cc_negozio'])))

    nuovi = [dict(id=e['id'], nome=e['name'], tipo=tipo(e['name']), inizio=fmt(e['begin']), fine=fmt(e['end']),
                  link=f'{SITE}/event/{e["id"]}') for e in sorted(prossimi, key=lambda e: e['begin'])]
    scadenza = [x for x in out if not x['lungo'] and x['ore_rimaste'] <= 48]
    doc = dict(data=day, aggiornato=now_dt.strftime('%Y-%m-%dT%H:%M:%S%z'), fonte=SITE + '/events',
               squadra=list(dict.fromkeys(ROSTER.values())),
               totale_cc=sum(x['cc_diretti'] + x['cc_negozio'] for x in out if not x['lungo'])
               + sum({n['id']: n['cc'] for x in out for n in x['negozi'] if not n['proprio']}.values()),
               in_scadenza=[x['nome'] for x in scadenza], eventi=out, prossimi=nuovi, nota_coach='')
    try:  # novità del database (personaggi ed equip nuovi, salvati anche nel DB locale)
        if os.environ.get('EVENTI_NO_NOVITA'):
            raise RuntimeError('disattivate (EVENTI_NO_NOVITA)')
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import novita_db
        doc['novita_db'] = novita_db.aggiorna(work, day, CONF['squadra'])
    except Exception as ex:
        doc['novita_db'] = dict(personaggi=[], equip=[], errore=str(ex))
        print('novità DB non controllate:', ex)
    json.dump(doc, open(os.path.join(work, 'oggi.json'), 'w'), ensure_ascii=False, indent=1)
    open(os.path.join(work, 'oggi.md'), 'w').write(markdown(doc))
    print(f"{day}: {len(out)} eventi attivi, {len(nuovi)} in arrivo, {doc['totale_cc']} CC in palio (escl. eventi lunghi)")


def markdown(doc):
    L = [f"# Eventi del {doc['data']}", '', f"Fonte: {doc['fonte']} (aggiornato {doc['aggiornato']}).",
         f"Chrono Crystal in palio negli eventi a tempo: **{doc['totale_cc']:,}**".replace(',', '.'), '']
    if doc.get('nota_coach'):
        L += ['## Consiglio del coach', '', doc['nota_coach'], '']
    names = {1: 'Priorità 1 — fai oggi', 2: 'Priorità 2 — questa settimana', 3: 'Priorità 3 — se hai tempo'}
    for p in (1, 2, 3):
        evs = [x for x in doc['eventi'] if x['priorita'] == p]
        if not evs:
            continue
        L += [f'## {names[p]}', '']
        for x in evs:
            L.append(f"### {x['nome']} ({x['tipo']})")
            L.append(f"- Fino a {x['fine']} ({x['ore_rimaste']} ore) · {x['stage']} stage · stamina {x['stamina']} · {x['motivo']}")
            if x['cc_diretti'] or x['cc_negozio']:
                L.append(f"- Chrono Crystal: {x['cc_diretti']} dai premi + {x['cc_negozio']} dal negozio dell'evento")
            for n in x['negozi']:
                if not n['proprio'] and n['cc']:
                    L.append(f"- Contribuisce al negozio condiviso {n['nome']} (fino a {n['cc']} CC in tutto)")
            if x['altri_premi']:
                L.append('- Premi: ' + ', '.join(f'{k} ×{v}' for k, v in list(x['altri_premi'].items())[:8]))
            if x['squadra']:
                L.append('- **Per la tua squadra:** ' + '; '.join(x['squadra'][:6]))
            for n in x['negozi']:
                if n['consigliati']:
                    L.append(f"- Negozio {n['nome']}: " + '; '.join(n['consigliati'][:5]))
            L.append(f"- {x['link']}")
            L.append('')
    try:
        import novita_db
        L += novita_db.markdown(doc.get('novita_db'))
    except Exception:
        pass
    if doc['prossimi']:
        L += ['## In arrivo nei prossimi 3 giorni', '']
        L += [f"- {x['inizio']} → {x['fine']}: {x['nome']} ({x['tipo']})" for x in doc['prossimi']]
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    main()
