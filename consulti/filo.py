"""
Il filo del caso (SPEC_teleconsulto_v3, TC3-06, mockup approvato da Andre il
7/12/2026): messaggi tra chi ha chiesto e il consulente, richieste di
integrazione e i fatti del caso (file caricati, invio, presa in carico,
firma) in un'unica colonna, nell'ordine in cui sono successi.

- Scrivono chi ha chiesto e il consulente assegnato, anche dopo la chiusura
  (una domanda sul referto firmato); non sulle bozze e sui casi annullati.
  Lo staff legge e basta.
- La richiesta di integrazione e' un messaggio speciale del consulente
  (Integrazione): resta il suo meccanismo (Richiesta.chiedi_integrazione),
  qui si mostra nel filo con «Carica i file».
- Ogni messaggio manda un'email all'altra parte (decisione di Andre del
  7/12): solo che c'e' un messaggio, col link, mai il testo (TC3-07).
- «Nuovi»: cio' che gli altri hanno scritto dopo l'ultima volta che hai
  aperto la pagina del caso (LetturaFilo).
"""

from django.utils import timezone

from .models import Commento, Integrazione, LetturaFilo, StatoRichiesta
from .permessi import e_refertatore_assegnato, e_richiedente
from .racconto import racconta

MAX_CARATTERI = 4000

# Nel filo questi fatti ci sono gia' come messaggi, o non dicono niente a chi
# legge (la conversione delle clip: se fallisce, quello si' che si dice).
EVENTI_NON_NEL_FILO = {'MESSAGGIO', 'INTEGRAZIONE_CHIESTA', 'ALLEGATO_TRANSCODIFICATO'}
STATI_SENZA_FILO = (StatoRichiesta.BOZZA, StatoRichiesta.ANNULLATA)


def puo_scrivere(utente, richiesta):
    if richiesta.stato in STATI_SENZA_FILO:
        return False
    return e_richiedente(utente, richiesta) or e_refertatore_assegnato(utente, richiesta)


def destinatario(richiesta, autore):
    """L'altra parte: il consulente se scrive chi ha chiesto, e viceversa."""
    if e_richiedente(autore, richiesta):
        return richiesta.refertatore.user if richiesta.refertatore_id else None
    return richiesta.richiedente.user


def scrivi(richiesta, autore, testo):
    messaggio = Commento.objects.create(richiesta=richiesta, autore=autore, testo=testo)
    # L'audit dice che c'e' stato un messaggio, non cosa diceva.
    richiesta.registra('MESSAGGIO', autore, messaggio=messaggio.id)
    segna_letto(richiesta, autore)
    return messaggio


def ultimo_letto(richiesta, utente):
    lettura = LetturaFilo.objects.filter(richiesta=richiesta, utente=utente).first()
    return lettura.letto_il if lettura else None


def segna_letto(richiesta, utente):
    LetturaFilo.objects.update_or_create(richiesta=richiesta, utente=utente,
                                         defaults={'letto_il': timezone.now()})


def _nome(utente):
    return utente.get_full_name() or utente.get_username() if utente else 'Il portale'


def _raggruppa_caricamenti(eventi):
    """Venticinque clip caricate di fila sono una riga sola: «ha caricato 25 file»."""
    righe = []
    for e in eventi:
        prima = righe[-1] if righe else None
        if (e['azione'] == 'ALLEGATO_CARICATO' and prima and prima['tipo'] == 'evento'
                and prima['azione'] == 'ALLEGATO_CARICATO' and prima['utente_id'] == e['utente_id']):
            prima['quanti'] += 1
            prima['testo'] = f'ha caricato {prima["quanti"]} file'
            continue
        righe.append({**e, 'quanti': 1})
    return righe


def costruisci(richiesta, utente, per_staff=False):
    """Le voci del filo, dalla piu' vecchia: dict con tipo ('evento',
    'messaggio', 'integrazione'), quando, chi, testo, mio, nuovo; la prima
    nuova ha anche primo_nuovo. Va chiamata PRIMA di segna_letto. Con per_staff ci sono
    anche i fatti che vede solo lo staff (accessi, prestazione)."""
    letto = ultimo_letto(richiesta, utente)
    voci = []
    for r in racconta(richiesta.audit.select_related('utente'), per_staff=per_staff):
        if r['azione'] in EVENTI_NON_NEL_FILO:
            continue
        mio = r['utente_id'] == utente.id
        voci.append({'tipo': 'evento', 'azione': r['azione'], 'quando': r['quando'], 'utente_id': r['utente_id'],
                     'chi': r['chi'], 'testo': r['frase'], 'mio': mio, 'nuovo': False})
    voci = _raggruppa_caricamenti(voci)
    for v in voci:
        # «Hai caricato 3 file», non «Tu ha caricato»: le frasi del racconto
        # sono in terza persona.
        if v['mio'] and v['testo'].startswith('ha '):
            v['chi'], v['testo'] = '', 'Hai ' + v['testo'][3:]
    for m in richiesta.commenti.select_related('autore'):
        mio = m.autore_id == utente.id
        voci.append({'tipo': 'messaggio', 'quando': m.quando, 'chi': 'Tu' if mio else _nome(m.autore),
                     'testo': m.testo, 'mio': mio, 'nuovo': not mio and (letto is None or m.quando > letto)})
    for i in richiesta.integrazioni.select_related('chiesta_da__user'):
        mio = bool(i.chiesta_da_id) and i.chiesta_da.user_id == utente.id
        chi = 'Tu' if mio else (_nome(i.chiesta_da.user) if i.chiesta_da_id else 'Il consulente')
        voci.append({'tipo': 'integrazione', 'quando': i.chiesta_il, 'chi': chi, 'testo': i.testo, 'mio': mio,
                     'aperta': i.evasa_il is None, 'evasa_il': i.evasa_il,
                     'nuovo': not mio and (letto is None or i.chiesta_il > letto)})
    voci.sort(key=lambda v: v['quando'])
    # Una sola riga «Nuovi», prima del primo messaggio nuovo.
    primo = next((v for v in voci if v['nuovo']), None)
    if primo is not None:
        primo['primo_nuovo'] = True
    return voci


def non_letti(richieste, utente):
    """{pk: quanti messaggi nuovi} per un elenco di casi (I miei casi, Casi
    ricevuti): messaggi e integrazioni degli altri dopo l'ultima lettura."""
    pks = [r.pk for r in richieste]
    if not pks:
        return {}
    letture = dict(LetturaFilo.objects.filter(utente=utente, richiesta_id__in=pks)
                   .values_list('richiesta_id', 'letto_il'))
    conta = {}
    righe = list(Commento.objects.filter(richiesta_id__in=pks).exclude(autore=utente)
                 .values_list('richiesta_id', 'quando'))
    righe += list(Integrazione.objects.filter(richiesta_id__in=pks).exclude(chiesta_da__user=utente)
                  .values_list('richiesta_id', 'chiesta_il'))
    for pk, quando in righe:
        letto = letture.get(pk)
        if letto is None or quando > letto:
            conta[pk] = conta.get(pk, 0) + 1
    return conta


def segna_non_letti(richieste, utente):
    """Mette `messaggi_nuovi` su ogni caso dell'elenco, per i template."""
    conta = non_letti(richieste, utente)
    for r in richieste:
        r.messaggi_nuovi = conta.get(r.pk, 0)
    return richieste
