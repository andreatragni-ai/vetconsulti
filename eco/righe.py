"""
Quali righe del catalogo si vedono al passo 3 di una richiesta eco.

Dal 5/12/2026 (SPEC_teleconsulto_v3, TC3-01) il passo 3 non elenca piu'
tutto il catalogo: mostra le proiezioni di base (`obbligatoria=True`, che
vuol dire «suggerita») e quelle che il collega aggiunge con «+ Aggiungi
un'altra proiezione» (eco.models.RigaAggiunta). Una riga che ha gia' un file
(proposta del tavolo o ProiezioneCaricata, anche da una versione vecchia del
portale) si vede comunque: un file non resta mai in una riga nascosta.

«Altro» non e' una voce del catalogo a se': prende il primo filmato libero
(`libera=True`) non ancora usato nella richiesta e ne tiene il testo («cosa
mostra»). Quanti «Altro» si possono aggiungere lo decide il catalogo
(LIBERO_1...LIBERO_6).

Le stesse righe le chiede anche il consulente, con un'integrazione
(`chiedi`): il collega le ritrova nel passo 3, il consulente ritrova i file
al loro posto. Il consulente non carica mai file sul caso di un altro.
"""

from django.db import IntegrityError, transaction

from .models import (ORDINE_FINESTRE, Finestra, ProiezioneCaricata, ProiezioneCatalogo, PropostaSmistamento,
                     RigaAggiunta, in_ordine)


class RigaNonValida(Exception):
    """Il messaggio e' per chi carica."""


def _con_file(richiesta):
    """Le proiezioni che hanno gia' un file in questa richiesta."""
    return (set(PropostaSmistamento.objects.filter(richiesta=richiesta, proiezione__isnull=False)
                .values_list('proiezione_id', flat=True))
            | set(ProiezioneCaricata.objects.filter(richiesta=richiesta).values_list('proiezione_id', flat=True)))


def visibili(richiesta):
    """(base, aggiunte): `base` le ProiezioneCatalogo di base in ordine;
    `aggiunte` [(proiezione, RigaAggiunta o None)], prima quelle aggiunte dal
    collega (nell'ordine in cui le ha aggiunte), poi quelle che si vedono solo
    perche' hanno un file."""
    base = in_ordine(ProiezioneCatalogo.objects.filter(attiva=True, obbligatoria=True, libera=False)
                     .prefetch_related('immagini'))
    id_base = {p.pk for p in base}
    aggiunte = [(r.proiezione, r) for r in
                richiesta.righe_aggiunte.select_related('proiezione').prefetch_related('proiezione__immagini')
                if r.proiezione_id not in id_base]
    gia = id_base | {p.pk for p, _r in aggiunte}
    implicite = [p for p in ProiezioneCatalogo.objects.filter(pk__in=_con_file(richiesta) - gia)
                 .prefetch_related('immagini')]
    aggiunte += [(p, None) for p in in_ordine(implicite)]
    return base, aggiunte


def proiezioni_visibili(richiesta):
    """Le ProiezioneCatalogo visibili, nell'ordine delle righe del passo 3."""
    base, aggiunte = visibili(richiesta)
    return base + [p for p, _r in aggiunte]


def da_aggiungere(richiesta):
    """Le voci del catalogo che si possono ancora aggiungere, per finestra
    acustica: [{finestra, etichetta, voci}]. I filmati liberi non ci sono:
    si aggiungono con «Altro»."""
    visibili_ora = {p.pk for p in proiezioni_visibili(richiesta)}
    voci = in_ordine(ProiezioneCatalogo.objects.filter(attiva=True, libera=False)
                     .exclude(pk__in=visibili_ora).prefetch_related('immagini'))
    return _per_finestra(voci)


def _libera_successiva(richiesta, gia_prese=()):
    usate = {p.pk for p in proiezioni_visibili(richiesta)} | set(gia_prese)
    return (ProiezioneCatalogo.objects.filter(attiva=True, libera=True)
            .exclude(pk__in=usate).order_by('ordine', 'codice').first())


def _per_finestra(voci):
    gruppi = []
    for finestra in ORDINE_FINESTRE:
        della = [p for p in voci if p.finestra == finestra]
        if della:
            etichetta = 'Altre proiezioni' if finestra == Finestra.ALTRO else Finestra(finestra).label
            gruppi.append({'finestra': finestra, 'etichetta': etichetta, 'voci': della})
    return gruppi


def da_chiedere(richiesta):
    """Le voci che il consulente puo' chiedere, per finestra: quelle senza un
    file confermato (anche una di base rimasta vuota) e non gia' chieste con
    un'integrazione aperta. Niente filmati liberi: per quelli c'e' «Altro»."""
    con_file = set(ProiezioneCaricata.objects.filter(richiesta=richiesta).values_list('proiezione_id', flat=True))
    chieste = set(richiesta.righe_aggiunte.filter(integrazione__isnull=False, integrazione__evasa_il__isnull=True)
                  .values_list('proiezione_id', flat=True))
    voci = in_ordine(ProiezioneCatalogo.objects.filter(attiva=True, libera=False)
                     .exclude(pk__in=con_file | chieste).prefetch_related('immagini'))
    return _per_finestra(voci)


def chiedi(richiesta, integrazione, utente, proiezione_ids=(), testi_altro=()):
    """Le righe chieste dal consulente con un'integrazione: voci del catalogo
    (`proiezione_ids`, anche una di base rimasta vuota) e «Altro»
    (`testi_altro`). Ogni riga diventa una RigaAggiunta legata
    all'integrazione (se il collega l'aveva gia' aggiunta, passa
    all'integrazione); una voce che ha gia' un file si salta. Ritorna i nomi
    delle righe, per il testo dell'integrazione."""
    nomi = []
    voci = {p.pk: p for p in ProiezioneCatalogo.objects.filter(pk__in=list(proiezione_ids), attiva=True,
                                                                libera=False)}
    if len(voci) != len(set(proiezione_ids)):
        raise RigaNonValida('Una delle proiezioni non c\'e\' piu\' nel catalogo: ricarica la pagina.')
    con_file = set(ProiezioneCaricata.objects.filter(richiesta=richiesta).values_list('proiezione_id', flat=True))
    for p in in_ordine(voci.values()):
        if p.pk in con_file:
            continue
        RigaAggiunta.objects.update_or_create(richiesta=richiesta, proiezione=p,
                                              defaults={'integrazione': integrazione},
                                              create_defaults={'integrazione': integrazione, 'aggiunta_da': utente})
        nomi.append(p.nome)
    prese = []
    for testo in testi_altro:
        testo = (testo or '').strip()[:200]
        if not testo:
            continue
        libera = _libera_successiva(richiesta, prese)
        if libera is None:
            raise RigaNonValida('Troppe righe «Altro» per questo caso: scrivi le altre richieste nelle note.')
        prese.append(libera.pk)
        RigaAggiunta.objects.create(richiesta=richiesta, proiezione=libera, testo=testo,
                                    integrazione=integrazione, aggiunta_da=utente)
        nomi.append(f'Altro: {testo}')
    return nomi


def aggiungi(richiesta, utente, proiezione_id=None, testo=''):
    """Aggiunge una riga: una voce del catalogo (`proiezione_id`) oppure
    «Altro» (`testo`, cosa mostra). Rende la RigaAggiunta."""
    testo = (testo or '').strip()[:200]
    if proiezione_id is None:
        if not testo:
            raise RigaNonValida('Scrivi in breve cosa mostra il filmato.')
        proiezione = _libera_successiva(richiesta)
        if proiezione is None:
            raise RigaNonValida('Hai gia\' usato tutte le righe «Altro»: metti i filmati in piu\' fra gli extra, '
                                'il consulente li vede comunque.')
    else:
        proiezione = ProiezioneCatalogo.objects.filter(pk=proiezione_id, attiva=True, libera=False).first()
        if proiezione is None:
            raise RigaNonValida('Proiezione non trovata nel catalogo: ricarica la pagina.')
        testo = ''
        if proiezione.obbligatoria:
            raise RigaNonValida(f'«{proiezione.nome}» c\'e\' gia\' fra le proiezioni.')
    try:
        with transaction.atomic():
            return RigaAggiunta.objects.create(richiesta=richiesta, proiezione=proiezione, testo=testo,
                                               aggiunta_da=utente)
    except IntegrityError:
        raise RigaNonValida(f'«{proiezione.nome}» c\'e\' gia\' fra le proiezioni.')


def togli(richiesta, proiezione_id):
    """Toglie una riga aggiunta, solo se e' vuota."""
    riga = richiesta.righe_aggiunte.filter(proiezione_id=proiezione_id).first()
    if riga is None:
        raise RigaNonValida('Questa riga non si puo\' togliere.')
    if riga.integrazione_id:
        raise RigaNonValida('Questa riga l\'ha chiesta il consulente: non si toglie.')
    if proiezione_id in _con_file(richiesta):
        raise RigaNonValida('La riga ha un file: spostalo o eliminalo, poi togli la riga.')
    riga.delete()
