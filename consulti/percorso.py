"""
La richiesta di consulto guidata: quattro passi visibili.

    1 Esame e paziente  ->  2 Motivo e consulente  ->  3 Carica gli esami  ->  4 Invia

Dal 7/12/2026 (SPEC_teleconsulto_v3, TC3-02) l'ordine e' tipo di esame,
animale, motivo del consulto, file: il tipo sta in cima al passo 1, il
consulente in fondo al passo 2, dopo il motivo.

La Richiesta in BOZZA nasce alla fine del passo 2 (come prima): il codice
TC-AAAA-NNNN non si consuma per una bozza abbandonata al primo passo. Fino
ad allora i dati del paziente e il tipo di esame stanno in sessione
(`SESSIONE_PAZIENTE`, i valori grezzi del form, rivalidati alla creazione;
`SESSIONE_TIPO`).

Ogni passo salva, e finche' il caso e' in BOZZA si torna indietro a
correggere. Aprendo una bozza dall'elenco si riprende dal primo passo
incompleto (`passo_da_riprendere`). Cosa manca per inviare lo decide
sempre `regole.perche_non_puoi_inviare`; qui si usa la stessa regola per
dire quale passo e' completo, non se ne scrive un'altra.
"""


from django.conf import settings
from django.urls import reverse

from . import regole

SESSIONE_PAZIENTE = 'richiesta_guidata_paziente'
SESSIONE_ESAME = 'richiesta_guidata_esame'
SESSIONE_TIPO = 'richiesta_guidata_tipo'

PASSI = (
    (1, 'paziente', 'Esame e paziente'),
    (2, 'esame', 'Motivo e consulente'),
    (3, 'carica', 'Carica gli esami'),
    (4, 'riepilogo', 'Invia'),
)

NOMI_URL = {1: 'consulti:passo_paziente', 2: 'consulti:passo_esame', 3: 'consulti:passo_carica',
            4: 'consulti:passo_riepilogo'}


def _sconto(richiedente):
    return richiedente.sconto_percentuale if richiedente is not None else None


def prezzo_listino(tipo, richiedente=None):
    """Il prezzo di «Nessuna preferenza»: listino, meno lo sconto (TC3-10)."""
    from listino.prezzi import PrezzoNonDisponibile, prezzo_effettivo
    try:
        return prezzo_effettivo(tipo, sconto=_sconto(richiedente))
    except PrezzoNonDisponibile:
        return None


def prezzo_della_richiesta(richiesta):
    """Il prezzo che vede chi invia: del consulente scelto, o di listino con
    «Nessuna preferenza»; sempre meno lo sconto del richiedente."""
    from listino.prezzi import PrezzoNonDisponibile, prezzo_effettivo
    if richiesta.senza_preferenza:
        return prezzo_listino(richiesta.tipo_esame, richiesta.richiedente)
    if not richiesta.refertatore_id:
        return None
    try:
        return prezzo_effettivo(richiesta.tipo_esame, refertatore=richiesta.refertatore,
                                sconto=_sconto(richiesta.richiedente))
    except PrezzoNonDisponibile:
        return None


def esperti_con_prezzo(tipo, richiedente=None):
    """Refertatori referenti per il tipo, con prezzo, tempo di risposta e
    disponibilita' accanto. Gli assenti ci sono (con il rientro): si vedono,
    non si scelgono. L'urgenza non cambia ne' prezzo ne' tempo: e' solo un
    segnale per il consulente (TC3-02)."""
    from accounts.models import Refertatore
    from listino.prezzi import PrezzoNonDisponibile, prezzo_effettivo

    from .tempi import a_parole, tempi_tipici

    referenti = list(Refertatore.referenti_per(tipo))
    tempi = tempi_tipici(referenti)
    righe = []
    for r in referenti:
        try:
            prezzo = prezzo_effettivo(tipo, refertatore=r, sconto=_sconto(richiedente))
        except PrezzoNonDisponibile:
            prezzo = None
        tempo = tempi.get(r.pk)
        righe.append({'refertatore': r, 'prezzo': prezzo, 'disponibile': r.disponibile_oggi,
                      'rientro': r.rientro,
                      'tempo': a_parole(tempo['ore']) if tempo else None,
                      'tempo_casi': tempo['casi'] if tempo else 0,
                      'giorni_tempo': settings.CONSULTI_TEMPO_GIORNI,
                      'minimo_tempo': settings.CONSULTI_TEMPO_MINIMO_CASI,
                      'sceglibile': r.disponibile_oggi})
    return righe


def url_passo(richiesta, numero):
    return reverse(NOMI_URL[numero], args=[richiesta.pk])


def passo_1_completo(richiesta):
    return getattr(richiesta, 'paziente', None) is not None


def passo_2_completo(richiesta):
    """Consulente referente per il tipo e quesito scritto: cio' che il form
    del passo 2 pretende.
    L'assenza dell'esperto non conta qui: il riepilogo la segnala, e la
    regola di invio non la guarda."""
    ref = richiesta.refertatore
    return bool(ref is not None and ref.referta(richiesta.tipo_esame) and (richiesta.quesito or '').strip())


def passo_3_completo(richiesta):
    return not regole.allegati_mancanti(richiesta)


def passo_da_riprendere(richiesta):
    """Il primo passo incompleto di una bozza (4 se e' tutto pronto)."""
    if not passo_1_completo(richiesta):
        return 1
    if not passo_2_completo(richiesta):
        return 2
    if not passo_3_completo(richiesta):
        return 3
    return 4


def indicatore(attuale, richiesta=None, paziente_in_sessione=False):
    """Le voci dell'indicatore in cima: [{numero, etichetta, url, stato}],
    stato 'attuale' | 'fatto' | 'da-fare'. `url` e' None dove non si puo'
    andare (il passo corrente, o i passi 3-4 prima che la bozza esista)."""
    completi = {}
    if richiesta is not None:
        completi = {1: passo_1_completo(richiesta), 2: passo_2_completo(richiesta),
                    3: passo_3_completo(richiesta), 4: False}
    else:
        completi = {1: paziente_in_sessione}
    voci = []
    for numero, _nome, etichetta in PASSI:
        if richiesta is not None:
            url = url_passo(richiesta, numero)
        elif numero == 1:
            url = reverse('consulti:nuova')
        elif numero == 2 and paziente_in_sessione:
            url = reverse('consulti:nuova_esame')
        else:
            url = None
        if numero == attuale:
            stato, url = 'attuale', None
        elif completi.get(numero):
            stato = 'fatto'
        else:
            stato = 'da-fare'
        voci.append({'numero': numero, 'etichetta': etichetta, 'url': url, 'stato': stato})
    return voci
