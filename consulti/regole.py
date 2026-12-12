"""
Regole su cosa serve perche' una richiesta parta, e sui tempi promessi.

`perche_non_puoi_inviare` risponde «perche' non posso inviare?» con una
frase per l'utente, oppure None. La usa `Richiesta.invia()` come guardia e
la usa la pagina della richiesta per mostrare cosa manca PRIMA che l'utente
prema il bottone. `perche_non_puoi_riassegnare` fa lo stesso per un caso
declinato che il richiedente gira a un altro esperto.

`ore_risposta` e' il tempo entro cui il caso aspetta risposta: 48 ore per
tutti dal 7/12/2026 (TC3-09). `scadenza` ne
ricava l'ora. Li usano la pagina di refertazione, l'elenco dei casi
ricevuti, l'email «caso arrivato» e `sorveglia_consulti` per il sollecito a
meta' tempo.

## L'urgenza e' solo un segnale

Dal 7/12/2026 (SPEC_teleconsulto_v3, TC3-02) «Urgente» mette il caso in
cima alla lista del consulente e basta: niente supplemento, niente 4 ore,
nessun consulente escluso. Sono spariti `rifiuta_urgenza` e
ORE_RISPOSTA_URGENZA; CompetenzaRefertatore.accetta_urgenze resta nel DB ma
non conta piu'.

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
Bloccano il tracciato ECG in PDF e il **file dell'apparecchio Holter**: senza
quelli non c'e' niente da leggere. Per l'Holter, dal 12/12/2026 (Andre),
obbligatoria e' la registrazione originale, in qualsiasi formato; il
referto in PDF del software e' facoltativo e non entra in questo elenco
(prima era il contrario). I casi Holter inviati prima con il solo PDF
restano come sono: la regola si guarda solo all'invio.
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
            'ecg', 'Tracciato ECG (PDF)', 'il tracciato ECG in PDF',
            bool(categorie & {CategoriaAllegato.ECG_PDF, CategoriaAllegato.ECG_IMMAGINE})))
    elif richiesta.tipo_esame == TipoEsame.HOLTER:
        # La registrazione originale, non il PDF del software (Andre, 12/12/2026).
        elementi.append(Elemento(
            'holter_file', 'File dell\'apparecchio Holter', 'il file dell\'apparecchio Holter',
            CategoriaAllegato.HOLTER_FILE in categorie))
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
        if richiesta.senza_preferenza:          # lo affida la Gestione (TC3-10)
            return frase_mancanti(allegati_mancanti(richiesta))
        return 'Scegli il refertatore a cui mandare il caso.'
    if not richiesta.refertatore.referta(richiesta.tipo_esame):
        return (f'{richiesta.refertatore} non e\' referente per '
                f'{richiesta.get_tipo_esame_display()}: scegli un altro collega.')
    return frase_mancanti(allegati_mancanti(richiesta))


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
    return None


# Il tempo di risposta atteso, uguale per tutti (TC3-09, Andre 7/12/2026:
# le ore dichiarate dai consulenti non contano piu'; sulla scheda c'e' il
# tempo calcolato, consulti/tempi.py). Sollecito a meta': 24 ore.
ORE_RISPOSTA_PREDEFINITE = 48


def ore_risposta(richiesta):
    """Entro quante ore dall'invio si aspetta la risposta: 48 per tutti.
    L'urgenza non le cambia (TC3-02)."""
    return ORE_RISPOSTA_PREDEFINITE


def scadenza(richiesta):
    """L'ora entro cui rispondere (None finche' il caso non e' inviato)."""
    if not richiesta.inviata_il:
        return None
    return richiesta.inviata_il + timedelta(hours=ore_risposta(richiesta))
