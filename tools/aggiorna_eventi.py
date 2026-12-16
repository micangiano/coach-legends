#!/usr/bin/env python3
"""Aggiornamento automatico degli eventi della PWA "Coach Legends" (senza AI).

Gira ogni mattina su GitHub Actions nella repo pubblica micangiano/coach-legends
(.github/workflows/eventi.yml). Passi, tutti deterministici:
  1. eventi.py scarica da dblegends.net eventi attivi, in arrivo, premi e negozi
     (con squadra vuota: nella PWA pubblica niente nomi di personaggi; niente novità DB);
  2. scrive la nota del giorno con regole fisse (nessun testo libero);
  3. sostituisce solo la parte "events" di data.json (profilo e partite restano come sono);
  4. aggiorna la versione della cache in sw.js, così il telefono scarica i dati nuovi.

Uso (dalla radice del sito):
  python3 tools/aggiorna_eventi.py --site . [--work /tmp/eventi]

Sorgente: repo coach-DBL, coaching/pwa/auto/ (copiata in tools/ della repo coach-legends
insieme a eventi.py; tenere allineate le due copie).
"""
import argparse, json, os, pathlib, re, subprocess, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent
GG = ['lun', 'mar', 'mer', 'gio', 'ven', 'sab', 'dom']


def cc(n):
    return f'{n:,}'.replace(',', '.')


def elenco(nomi, max_n=4):
    nomi = list(nomi)
    if len(nomi) > max_n:
        nomi = nomi[:max_n] + [f'altri {len(nomi) - max_n}']
    return nomi[0] if len(nomi) == 1 else ', '.join(nomi[:-1]) + ' e ' + nomi[-1]


def un_giorno(x):
    """True se l'evento dura 24 ore (inizio e fine nello stesso orario, giorni consecutivi)."""
    try:
        a, b = x['inizio'].split(), x['fine'].split()
        return a[2] == b[2] and (GG.index(b[0]) - GG.index(a[0])) % 7 == 1
    except Exception:
        return False


def nota(doc):
    """Nota del giorno (3-5 righe) costruita solo dai campi di oggi.json."""
    tempo = [x for x in doc['eventi'] if not x['lungo']]
    righe = []
    oggi = [x for x in tempo if x['ore_rimaste'] <= 24]
    if oggi:
        top = sorted(oggi, key=lambda x: -(x['cc_diretti'] + x['cc_negozio']))
        righe.append('Scadono entro 24 ore (fino a ' + top[0]['fine'] + '): ' + elenco(x['nome'] for x in top) + '.')
    else:
        righe.append('Oggi non scade nessun evento a tempo.')
    presto = [x for x in tempo if 24 < x['ore_rimaste'] <= 72 and x['priorita'] <= 2]
    if presto:
        righe.append('Entro 3 giorni: ' + elenco(f"{x['nome']} (fino a {x['fine']})" for x in presto) + '.')
    ricchi = sorted((x for x in tempo if x['ore_rimaste'] > 72 and x['cc_diretti'] + x['cc_negozio'] >= 300),
                    key=lambda x: -(x['cc_diretti'] + x['cc_negozio']))
    if ricchi:
        righe.append('Più Chrono Crystal: ' + elenco((f"{x['nome']} ({cc(x['cc_diretti'] + x['cc_negozio'])} CC, fino a {x['fine']})" for x in ricchi), 2) + '.')
    righe.append(f"Chrono Crystal in palio negli eventi a tempo: {cc(doc['totale_cc'])}.")
    if doc['prossimi']:
        righe.append('In arrivo: ' + elenco((f"{x['inizio']} {x['nome']}" + (' (un giorno solo)' if un_giorno(x) else '') for x in doc['prossimi']), 3) + '.')
    else:
        righe.append('Nessun evento in arrivo nei prossimi 3 giorni.')
    return '\n'.join(f'{i}) {r}' for i, r in enumerate(righe[:5], 1))


def generic_events(e):
    """Come generic_events di coaching/pwa/build.py: niente premi per la squadra, nota pubblica."""
    e = dict(e)
    e.pop('squadra', None)
    e.pop('novita_db', None)
    e['nota_coach'] = e.pop('nota_pwa', '') or ''
    evs = []
    for x in e.get('eventi', []):
        x = dict(x)
        x.pop('squadra', None)
        x['negozi'] = [{k: v for k, v in n.items() if k != 'squadra'} | {'consigliati': [c for c in n.get('consigliati', []) if 'tua squadra' not in c]}
                       for n in x.get('negozi', [])]
        if 'tua squadra' in str(x.get('motivo', '')):
            x['motivo'] = 'premi Z Power / Zenkai per alcuni personaggi'
        evs.append(x)
    e['eventi'] = evs
    return e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--site', type=pathlib.Path, required=True, help='cartella del sito (data.json, sw.js)')
    ap.add_argument('--work', type=pathlib.Path)
    ap.add_argument('--eventi', type=pathlib.Path, default=HERE / 'eventi.py')
    ap.add_argument('--config', type=pathlib.Path, default=HERE / 'config.json')
    a = ap.parse_args()
    work = a.work or pathlib.Path(tempfile.mkdtemp(prefix='eventi-'))
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, EVENTI_CONFIG=str(a.config), EVENTI_NO_NOVITA='1')
    subprocess.run([sys.executable, '-I', str(a.eventi), str(work)], env=env, check=True)
    doc = json.loads((work / 'oggi.json').read_text(encoding='utf-8'))
    if not doc.get('eventi'):
        raise SystemExit('nessun evento letto: data.json non toccato')
    doc['nota_pwa'] = nota(doc)
    site = a.site
    data = json.loads((site / 'data.json').read_text(encoding='utf-8'))
    data['events'] = generic_events(doc)
    data['updated'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    (site / 'data.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    sw = site / 'sw.js'
    if sw.exists():
        t = sw.read_text(encoding='utf-8')
        sw.write_text(re.sub(r'coach-legends-\d+', 'coach-legends-' + time.strftime('%Y%m%d%H%M%S'), t, count=1), encoding='utf-8')
    print(doc['data'], '-', doc['nota_pwa'].replace('\n', ' | '))


if __name__ == '__main__':
    main()
