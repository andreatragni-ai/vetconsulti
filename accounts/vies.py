"""
La partita IVA chiesta a VIES, il servizio della Commissione europea
(TC3-05, Andre 7/12/2026: «Si', attiva VIES»): scritta la partita IVA,
l'iscrizione propone ragione sociale e indirizzo che l'Agenzia delle Entrate
ha registrato, nei campi ancora vuoti.

- E' un aiuto, mai un blocco: se VIES non risponde (succede, ha finestre di
  manutenzione) o la partita IVA non e' iscritta al VIES (molti forfettari
  non lo sono), si compila a mano e basta.
- Le risposte restano in cache un giorno: la stessa partita IVA non si
  richiede due volte.
"""

import json
import logging
import re
import urllib.error
import urllib.request

from django.core.cache import cache

from .fiscale import valida_partita_iva

logger = logging.getLogger('accounts')

URL = 'https://ec.europa.eu/taxation_customs/vies/rest-api/ms/IT/vat/{}'
TIMEOUT = 5
CACHE_SECONDI = 24 * 3600

# L'ultima riga dell'indirizzo italiano in VIES: «20100 MILANO MI».
_CITTA = re.compile(r'^(\d{5})\s+(.+?)\s+([A-Z]{2})$')


def _chiedi(piva):
    """La risposta di VIES come dict; None se il servizio non risponde."""
    richiesta = urllib.request.Request(URL.format(piva), headers={'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(richiesta, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode('utf-8'))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        logger.info('VIES non risponde: %s', e.__class__.__name__)
        return None


def _pulisci(testo):
    testo = (testo or '').strip()
    return '' if testo in ('', '---') else testo


def scomponi_indirizzo(indirizzo):
    """«VIA ROMA 1\\n20100 MILANO MI» → via, cap, comune, provincia. Quel che
    non si riconosce resta vuoto: meglio un campo da scrivere che uno sbagliato."""
    righe = [r.strip() for r in _pulisci(indirizzo).splitlines() if r.strip()]
    esito = {'indirizzo_sede': '', 'cap': '', 'comune': '', 'provincia': ''}
    if not righe:
        return esito
    m = _CITTA.match(righe[-1])
    if m:
        esito.update(cap=m.group(1), comune=m.group(2).title(), provincia=m.group(3))
        righe = righe[:-1]
    esito['indirizzo_sede'] = ' '.join(righe).title()
    return esito


def cerca(piva):
    """{'trovata': bool, 'ragione_sociale', 'indirizzo_sede', 'cap', 'comune',
    'provincia'} oppure None se VIES non ha risposto. Solleva ValueError se la
    partita IVA non e' scritta bene (allora non si chiede niente a nessuno)."""
    piva = valida_partita_iva(piva)
    chiave = f'vies:{piva}'
    trovato = cache.get(chiave)
    if trovato is not None:
        return trovato
    dati = _chiedi(piva)
    if dati is None or dati.get('userError') not in (None, 'VALID', 'INVALID'):
        return None             # servizio giu' o occupato: non si mette in cache
    if not dati.get('isValid'):
        esito = {'trovata': False}
    else:
        esito = {'trovata': True, 'ragione_sociale': _pulisci(dati.get('name')).title(),
                 **scomponi_indirizzo(dati.get('address'))}
    cache.set(chiave, esito, CACHE_SECONDI)
    return esito
