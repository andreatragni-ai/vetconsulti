"""
Converte le clip eco in coda (stato DA_CONVERTIRE): misura, MP4 leggero con
la fascia alta oscurata, miniatura rifatta. eco/transcodifica.py:elabora.

Lo lancia il cron ogni minuto, dentro `flock -n` perche' due giri non si
sovrappongano (deploy/INSTALLAZIONE.md, sezione Cron). E' anche il recupero:
una clip rimasta a meta' (processo ucciso, riavvio) e' ancora DA_CONVERTIRE e
il giro dopo la riprende, perche' lo stato cambia solo a lavoro finito.

Senza ffmpeg non fa nulla e lo dice: le clip restano in coda.

    manage.py converti_clip              # tutta la coda
    manage.py converti_clip --massimo 5  # al piu' cinque clip in questo giro
"""

import logging

from django.core.management.base import BaseCommand

from consulti.models import Allegato, StatoAllegato
from eco import transcodifica

logger = logging.getLogger('eco')


class Command(BaseCommand):
    help = 'Converte le clip eco in coda (DA_CONVERTIRE): MP4 leggero, fascia oscurata, miniatura.'

    def add_arguments(self, parser):
        parser.add_argument('--massimo', type=int, default=0,
                            help='Quante clip al piu\' in questo giro (0 = tutte).')

    def handle(self, *args, massimo=0, **opzioni):
        coda = list(transcodifica.da_convertire().values_list('pk', flat=True))
        if not coda:
            return
        if not transcodifica.ffmpeg_disponibile():
            self.stdout.write(f'ffmpeg non trovato: {len(coda)} clip restano in coda.')
            return
        if massimo:
            coda = coda[:massimo]
        esiti = {}
        for pk in coda:
            # Riletta una per una: nel frattempo il collega puo' averla tolta
            # o sostituita, e un altro giro puo' averla gia' fatta.
            allegato = (Allegato.objects.select_related('richiesta')
                        .filter(pk=pk, stato=StatoAllegato.DA_CONVERTIRE).first())
            if allegato is None:
                continue
            try:
                stato = transcodifica.elabora(allegato)
            except Exception as e:
                # Un errore che si ripeterebbe a ogni giro (file sparito dal
                # disco, contenuto illeggibile) non resta in coda per sempre:
                # la clip torna CARICATO con l'evento, come quando ffmpeg
                # rifiuta il formato. Un processo ucciso invece non passa di
                # qui, e la clip resta DA_CONVERTIRE per il giro dopo.
                logger.exception('Conversione della clip %s non riuscita.', pk)
                if Allegato.objects.filter(pk=pk).update(stato=StatoAllegato.CARICATO):
                    allegato.richiesta.registra('ALLEGATO_NON_CONVERTITO', None, allegato=pk,
                                                nome=allegato.nome_originale, errore=str(e)[:200])
                stato = 'ERRORE'
            esiti[stato] = esiti.get(stato, 0) + 1
        if esiti:
            riepilogo = ', '.join(f'{n} {s}' for s, n in sorted(esiti.items()))
            self.stdout.write(f'converti_clip: {riepilogo}')
