"""
Regole su cosa serve perche' una richiesta parta, e sui tempi promessi.

`perche_non_puoi_inviare` risponde «perche' non posso inviare?» con una
frase per l'utente, oppure None. La usa `Richiesta.invia()` come guardia e
la usa la pagina della richiesta per mostrare cosa manca PRIMA che l'utente
prema il bottone. `perche_non_puoi_riassegnare` fa lo stesso per un caso
declinato che il richiedente gira a un altro esperto.

`ore_risposta` e' il tempo entro cui il caso aspetta risposta: per un caso
URGENTE sempre 4 ore (ORE_RISPOSTA_URGENZA, quelle del supplemento pagato),
altrimenti cio' che l'esperto ha dichiarato per quel tipo (48 se non l'ha
detto). `scadenza` ne ricava l'ora. Li usano la pagina di refertazione,
l'elenco dei casi ricevuti, l'email «caso arrivato» e `sorveglia_consulti`
per il sollecito a meta' tempo (2 ore per un urgente).

## Urgenze solo a chi le accetta

`rifiuta_urgenza` dice perche' un caso urgente non puo' andare a un
esperto che non accetta urgenze per quel tipo
(CompetenzaRefertatore.accetta_urgenze): la stessa frase ferma il form del
passo 2, l'invio (`perche_non_puoi_inviare`) e la riassegnazione di un caso
declinato (`perche_non_puoi_riassegnare`).

## Una regola sola per la frase e per la lista

`elementi_obbligatori` dice, per il tipo di esame, quali file servono e se
ci sono gia'. Da li' escono sia la frase di `perche_non_puoi_inviare` (via
`allegati_mancanti`) sia la lista con le caselle del passo «Carica gli
esami» della richiesta guidata: il template non riscrive la regola, la
legge. Aggiungere un requisito qui lo aggiunge in entrambi i posti.

## Cosa blocca e cosa avvisa (5/12/2026, SPEC_teleconsulto_v3)

Ogni elemento dice anche se `blocca` l'invio. Per l'eco **niente blocca**:
le tre proiezioni di base e il PDF delle misure dell'ecografo sono
*suggeriti*. Mancano? Il passo 3 e il riepilogo lo dicono, «Avanti» e
«Invia» restano attivi, non c'e' presa d'atto da spuntare; il caso parte
segnato `inviata_incompleta` e il consulente, se gli serve altro, accetta
**con riserva** e chiede un'integrazione (`Richiesta.chiedi_integrazione`).
Bloccano ancora il tracciato ECG e il referto del software Holter: senza
quelli non c'e' niente da leggere (TC3-03 li rivedra' come «un PDF solo»).
Bloccano sempre i motivi amministrativi (approvazione, fatturazione,
esperto da scegliere).
"""

from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings

from core.tipi import TipoEsame
from .models import CategoriaAllegato, StatoRichiesta


def frase_durata_clip():
    """«da 3 a 4 secondi»: la durata delle clip a parole, dai due numeri di
    settings, perche' non finisca riscritta a mano in cinque template che poi
    non si aggiornano insieme. La misura ffprobe dopo il caricamento; fuori
    intervallo si avvisa e basta (`Allegato.avviso_durata`, 5/12/2026)."""
    return f'da {settings.ECO_CLIP_SECONDI_MIN} a {settings.ECO_CLIP_SECONDI_MAX} secondi'


@dataclass(frozen=True)
class Elemento:
    """Un file atteso per il tipo di esame (`blocca`: se manca, non si invia;
    altrimenti e' solo suggerito). `frase` entra nel messaggio di
    `perche_non_puoi_inviare` («Manca <frase>.»), `etichetta` e' la voce
    della lista con le caselle; `proiezione_id` e' valorizzato per le
    proiezioni eco del catalogo."""

    chiave: str
    etichetta: str
    frase: str
    fatto: bool
    proiezione_id: int | None = None
    blocca: bool = True


def elementi_obbligatori(richiesta):
    """Gli elementi attesi per il tipo della richiesta, in ordine, con lo
    stato fatto/mancante e se bloccano l'invio (`blocca`). Gli allegati
    SCARTATO non contano per le categorie; per le proiezioni conta la riga
    ProiezioneCaricata."""
    categorie = set(richiesta.allegati.exclude(stato='SCARTATO').values_list('categoria', flat=True))
    elementi = []
    if richiesta.tipo_esame == TipoEsame.ECG:
        elementi.append(Elemento(
            'ecg', 'Tracciato ECG (PDF o foto)', 'il tracciato ECG (PDF o immagine)',
            bool(categorie & {CategoriaAllegato.ECG_PDF, CategoriaAllegato.ECG_IMMAGINE})))
    elif richiesta.tipo_esame == TipoEsame.HOLTER:
        elementi.append(Elemento(
            'holter_referto', 'Referto del software Holter (PDF)', 'il referto Holter dell\'apparecchio',
            CategoriaAllegato.HOLTER_REFERTO in categorie))
    elif richiesta.tipo_esame == TipoEsame.ECO:
        elementi.append(Elemento(
            'eco_referto', 'PDF misure dell\'ecografo', 'il PDF delle misure dell\'ecografo',
            CategoriaAllegato.ECO_REFERTO_PDF in categorie, blocca=False))
        from eco.models import ProiezioneCatalogo, in_ordine
        caricate = set(richiesta.proiezioni.values_list('proiezione_id', flat=True))
        # Stesso ordine delle righe del passo 3: finestra, filmati prima delle immagini, `ordine`.
        for p in in_ordine(ProiezioneCatalogo.objects.filter(obbligatoria=True, attiva=True)):
            elementi.append(Elemento(f'proiezione_{p.id}', p.nome, f'la proiezione «{p.nome}»',
                                     p.id in caricate, proiezione_id=p.id, blocca=False))
    return elementi


def allegati_mancanti(richiesta):
    """Le frasi dei requisiti che mancano E bloccano l'invio."""
    return [e.frase for e in elementi_obbligatori(richiesta) if not e.fatto and e.blocca]


def consigliati_mancanti(richiesta):
    """Gli elementi che mancano ma NON bloccano: l'elenco dell'avviso nel
    riepilogo, e cio' che finisce nell'audit dell'invio incompleto."""
    return [e for e in elementi_obbligatori(richiesta) if not e.fatto and not e.blocca]


def _perche_non_puo_richiedere(richiesta):
    if not richiesta.richiedente.puo_richiedere:
        return 'Completa i dati di fatturazione della clinica prima di inviare.'
    if not richiesta.richiedente.approvazione_ok():
        if richiesta.clinica_id:
            return 'La clinica non e\' ancora stata approvata: riceverai un avviso quando lo sara\'.'
        return 'Il tuo profilo non e\' ancora stato approvato: riceverai un avviso quando lo sara\'.'
    return None


def perche_non_puoi_inviare(richiesta):
    if richiesta.stato != StatoRichiesta.BOZZA:
        return f'La richiesta e\' gia\' «{richiesta.get_stato_display()}».'
    motivo = _perche_non_puo_richiedere(richiesta)
    if motivo:
        return motivo
    if not hasattr(richiesta, 'paziente'):
        return 'Compila i dati del paziente.'
    if richiesta.refertatore is None:
        return 'Scegli il refertatore a cui mandare il caso.'
    if not richiesta.refertatore.referta(richiesta.tipo_esame):
        return (f'{richiesta.refertatore} non e\' referente per '
                f'{richiesta.get_tipo_esame_display()}: scegli un altro collega.')
    motivo = rifiuta_urgenza(richiesta.refertatore, richiesta.tipo_esame, richiesta.urgenza)
    if motivo:
        return motivo
    return frase_mancanti(allegati_mancanti(richiesta))


def rifiuta_urgenza(refertatore, tipo_esame, urgenza):
    """La frase per l'utente se il caso e' urgente e l'esperto non accetta
    urgenze per quel tipo di esame; altrimenti None."""
    if not urgenza or refertatore is None or refertatore.accetta_urgenze_per(tipo_esame):
        return None
    tipo = TipoEsame(tipo_esame).label.lower() if tipo_esame in TipoEsame.values else 'questo esame'
    return (f'{refertatore} non accetta casi urgenti per {tipo}: scegli un altro collega '
            f'oppure togli «Urgente».')


def frase_mancanti(mancanti):
    """«Manca X.» / «Mancano: X; Y.» / None. La usa anche il passo 3 per
    dire perche' «Avanti» e' spento: stessa frase del blocco all'invio."""
    if not mancanti:
        return None
    if len(mancanti) == 1:
        return f'Manca {mancanti[0]}.'
    return 'Mancano: ' + '; '.join(mancanti) + '.'


def perche_non_puoi_riassegnare(richiesta, refertatore):
    """Un caso DECLINATO si gira a un altro esperto referente per il tipo.
    Gli allegati c'erano gia' all'invio: non si ricontrollano."""
    if richiesta.stato != StatoRichiesta.DECLINATA:
        return f'Si riassegna solo un caso declinato; questo e\' «{richiesta.get_stato_display()}».'
    motivo = _perche_non_puo_richiedere(richiesta)
    if motivo:
        return motivo
    if refertatore is None:
        return 'Scegli l\'esperto a cui girare il caso.'
    if not refertatore.referta(richiesta.tipo_esame):
        return (f'{refertatore} non e\' referente per '
                f'{richiesta.get_tipo_esame_display()}: scegli un altro collega.')
    return rifiuta_urgenza(refertatore, richiesta.tipo_esame, richiesta.urgenza)


# Tempo di risposta se l'esperto non l'ha dichiarato per quel tipo. Da far
# confermare ad Andre: oggi e' la lettura letterale della voce H di F3.
ORE_RISPOSTA_PREDEFINITE = 48
# Un caso urgente aspetta risposta entro 4 ore, qualunque sia il tempo che
# l'esperto dichiara per i casi normali: e' cio' che il supplemento promette
# («Risposta entro 4 ore», collaudo dell'11/09/2026).
ORE_RISPOSTA_URGENZA = 4


def ore_risposta(richiesta):
    """Entro quante ore dall'invio si aspetta la risposta: 4 per un caso
    urgente; altrimenti le ore dichiarate dall'esperto per quel tipo di
    esame, o 48 se non le ha dichiarate."""
    if richiesta.urgenza:
        return ORE_RISPOSTA_URGENZA
    comp = richiesta.refertatore.competenza_per(richiesta.tipo_esame) if richiesta.refertatore_id else None
    if comp and comp.tempo_risposta_ore:
        return comp.tempo_risposta_ore
    return ORE_RISPOSTA_PREDEFINITE


def scadenza(richiesta):
    """L'ora entro cui rispondere (None finche' il caso non e' inviato)."""
    if not richiesta.inviata_il:
        return None
    return richiesta.inviata_il + timedelta(hours=ore_risposta(richiesta))
