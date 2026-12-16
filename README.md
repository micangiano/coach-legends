# Coach Legends

App (PWA) del coach di Dragon Ball Legends. Generata da `coaching/pwa/build.py`: non modificare a mano.

Apri https://micangiano.github.io/coach-legends/ in Safari → Condividi → Aggiungi alla schermata Home.

## Aggiornamento automatico degli eventi

Ogni mattina (06:07 UTC) GitHub Actions (`.github/workflows/eventi.yml`) esegue `tools/aggiorna_eventi.py`:
scarica gli eventi da dblegends.net, scrive la nota del giorno con regole fisse e aggiorna solo la parte
`events` di `data.json` (più la versione della cache in `sw.js`). Nessun modello AI coinvolto.
I file in `tools/` vengono dalla repo del coach (`coaching/pwa/auto/` ed `eventi.py`).
