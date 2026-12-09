#!/bin/bash
# Rimette il portale LOCALE nello stato di partenza del video per Paolo
# (docs/demo_video/SCALETTA.md). Si rilancia prima di ogni ripresa.
#
# - il database locale va da parte in ~/progetti/vetconsulti-db-demo (non si cancella);
# - migrate + seed_demo: account dimostrativi e i due casi gia' inviati;
# - un consulto eco gia' firmato (recita_consulto), cosi' «Prestazioni» ha una riga;
# - un ECG inviato da Marco Rossi con «Nessuna preferenza», per il riquadro
#   «Da assegnare» della Gestione;
# - Chiara Neri, libera professionista in attesa, per «Iscrizioni».
#
# Solo in locale: rifiuta di partire se DJANGO_SETTINGS_MODULE punta a prod.
set -euo pipefail
cd "$(dirname "$0")/../.."
case "${DJANGO_SETTINGS_MODULE:-}" in *prod*) echo "Solo in locale."; exit 1;; esac
export PYTHONPATH=. DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib
PY=venv/bin/python

# Il vecchio database va FUORI dal progetto: dentro, deploy.sh lo copierebbe
# sul server (successo il 9/12/2026).
ARCHIVIO="$HOME/progetti/vetconsulti-db-demo"
mkdir -p "$ARCHIVIO"
if [ -f db_dev.sqlite3 ]; then
  mv db_dev.sqlite3 "$ARCHIVIO/db_dev.$(date +%Y%m%d-%H%M%S).sqlite3"
fi
$PY manage.py migrate -v0
$PY manage.py seed_demo | grep -v -i password
$PY manage.py recita_consulto --richiedente gbianchi --refertatore lmonti > /dev/null 2>&1 \
  && echo "Consulto eco gia' firmato: TC-2026-0003."
$PY manage.py shell -c "
from accounts.models import Richiedente
from consulti.models import Allegato, CategoriaAllegato, Paziente, Richiesta, Sesso, Specie
from core import demo
from core.tipi import TipoEsame
from django.core.files.uploadedfile import SimpleUploadedFile
rossi = Richiedente.objects.get(user__username='mrossi')
r = Richiesta.objects.create(tipo_esame=TipoEsame.ECG, richiedente=rossi, senza_preferenza=True, urgenza=True,
    quesito='Tachiaritmia all\'auscultazione in pre-anestesia: e\' idoneo all\'anestesia?')
Paziente.objects.create(richiesta=r, nome='Rocky', specie=Specie.CANE, sesso=Sesso.M, razza='Boxer')
Allegato.da_upload(r, SimpleUploadedFile('ecg_rocky.pdf', demo.pdf_ecg_dimostrativo('ECG DIMOSTRATIVO - Rocky'), 'application/pdf'),
                   CategoriaAllegato.ECG_PDF, rossi.user)
r.invia(rossi.user)
print('ECG da assegnare: ' + r.codice + ' (Rocky, Marco Rossi, nessuna preferenza).')
from django.contrib.auth.models import User
from accounts.models import TipoRichiedente
u, _ = User.objects.get_or_create(username='cneri', defaults={'first_name': 'Chiara', 'last_name': 'Neri',
                                  'email': 'cneri@esempio.it'})
Richiedente.objects.get_or_create(user=u, defaults={'tipo': TipoRichiedente.LIBERO_PROFESSIONISTA, 'approvato': False,
                                  'numero_iscrizione': '1234', 'ordine_provinciale': 'Bergamo'})
print('Iscrizione da approvare: Chiara Neri, libera professionista.')
"
echo
echo "Pronto. Il caso che crei nel video sara' TC-2026-0005."
echo "Avvia: $PY manage.py runserver 127.0.0.1:8770"
echo "e, in un'altra finestra, la conversione delle clip (docs/demo_video/SCALETTA.md, passo 0)."
