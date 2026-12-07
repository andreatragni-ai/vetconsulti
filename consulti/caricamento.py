"""
Il caricamento dei file nel passo «Carica gli esami» della richiesta guidata.

## Chi carica non sceglie la categoria

Il vecchio modulo chiedeva «categoria + file»: una tendina di sigle che il
collega non ha motivo di conoscere, e per l'eco nessun modo di dire a quale
proiezione corrisponde un'immagine (quindi un'eco non si poteva inviare).
Qui ogni zona di caricamento ha uno `slot` (cosa ci va: il tracciato, il
referto dell'ecografo, una proiezione del catalogo) e la categoria si
deduce da slot + tipo di file: nello slot ECG va solo un PDF (ECG_PDF; le
foto ECG_IMMAGINE dei casi vecchi restano visibili, ma dal 7/12/2026 non se
ne caricano di nuove); in una riga di proiezione un filmato e' ECO_CLIP e
un'immagine ECO_STATICA, e nasce anche la ProiezioneCaricata che la lega al
catalogo. Un file che non c'entra (un .docx come tracciato) si rifiuta con
una frase che dice cosa serve.

## Una riga = un file

Ogni zona riceve un file solo e per cambiarlo si usa «Sostituisci», anche
il tracciato ECG dal 7/12/2026 (TC3-03: tutte le pagine in un PDF), salvo
il tracciato in piu' chiesto con un'integrazione, che si aggiunge. I filmati
liberi eco (righe `libera` del catalogo) vogliono in piu' la nota «cosa
mostra / cosa chiedi», obbligatoria. Una riga di proiezione
accetta cio' che il catalogo si aspetta (`tipo_media`): filmato, immagine o
entrambi. Il DICOM non si accetta (5/12/2026, SPEC_teleconsulto_v3): si
chiede di esportare il filmato in MP4 o AVI. Le clip hanno un limite
di peso (ECO_CLIP_MAX_BYTE); la durata (3-4 secondi) la misura ffprobe
dopo il caricamento e fuori intervallo avvisa soltanto.

## Due strade, una regola

Lo stesso `allega()` serve la POST semplice (`views.carica_allegato`) e la
fine del caricamento a pezzi (`views.upload_concludi`): cambia solo da dove
arriva il file, non cosa diventa.

## Sostituire e rimuovere

«Sostituisci» carica il nuovo file e poi rimuove il vecchio, nella stessa
transazione: la riga non resta mai vuota a meta'. Rimuovere un allegato
toglie anche la sua ProiezioneCaricata. Entrambe le cose lasciano l'audit.

## La cartella intera (eco)

La zona unica in cima al passo 3 dell'eco (`SLOT_CARTELLA`) riceve tutti i
file dell'esame. La categoria viene dal tipo di file (filmato ECO_CLIP,
immagine ECO_STATICA); un PDF
entra come ALTRO e diventa il referto dell'ecografo solo quando chi carica
conferma lo smistamento. Nessuna ProiezioneCaricata: ogni file nasce «da
smistare» (eco/smistamento/tavolo.py) e lo smistamento automatico propone
dove va. Lo stesso file (stessa impronta) caricato due volte non si duplica.

## PDF di ECG e Holter

Il tracciato ECG e il referto Holter si controllano prima di scriverli
(consulti/pdf_esame.py): fino a PDF_ESAME_MAX_BYTE, un PDF che si apre; se
ne contano le pagine (`Allegato.pagine`) e la pagina 1 fa da anteprima. Il
testo del PDF non si legge mai (l'interpretazione automatica
dell'apparecchio resta li').

## Anteprime

Ogni zona accetta, insieme al file, la miniatura fatta dal browser
(`anteprima`); se manca e il file e' un'immagine la fa il server
(consulti/anteprime.py).

## Transcodifica

Una clip eco appena caricata nasce DA_CONVERTIRE e basta: la converte
`manage.py converti_clip`, che il cron lancia ogni minuto (eco/transcodifica.py:
misura, MP4 leggero, fascia alta oscurata, miniatura rifatta). Fino al 5/12/2026
girava in un thread di gunicorn: un deploy o un riavvio a meta' lasciava una
clip che nessuno avrebbe piu' convertito. Ora la coda e' lo stato
dell'allegato, e il comando che converte e' lo stesso che recupera.
"""

import hashlib
import logging
import mimetypes
import os

from django.conf import settings
from django.db import transaction

from core.tipi import TipoEsame
from .models import Allegato, CategoriaAllegato, StatoAllegato

logger = logging.getLogger('consulti')

SLOT_ECG = 'ecg'
SLOT_HOLTER_REFERTO = 'holter_referto'
SLOT_HOLTER_FILE = 'holter_file'
SLOT_ECO_REFERTO = 'eco_referto'
SLOT_PROIEZIONE = 'proiezione'
SLOT_CARTELLA = 'cartella'

SLOT_PER_TIPO = {
    TipoEsame.ECG: (SLOT_ECG,),
    TipoEsame.HOLTER: (SLOT_HOLTER_REFERTO, SLOT_HOLTER_FILE),
    TipoEsame.ECO: (SLOT_ECO_REFERTO, SLOT_PROIEZIONE, SLOT_CARTELLA),
}

# Categorie che ogni slot mostra: servono al passo 3 per sapere quali file
# stanno in quale zona (e quali restano "altri file").
CATEGORIE_PER_SLOT = {
    SLOT_ECG: (CategoriaAllegato.ECG_PDF, CategoriaAllegato.ECG_IMMAGINE),
    SLOT_HOLTER_REFERTO: (CategoriaAllegato.HOLTER_REFERTO,),
    SLOT_HOLTER_FILE: (CategoriaAllegato.HOLTER_FILE,),
    SLOT_ECO_REFERTO: (CategoriaAllegato.ECO_REFERTO_PDF,),
}

# Zone con un file solo (per cambiarlo si sostituisce).
SLOT_UNICI = (SLOT_ECG, SLOT_HOLTER_REFERTO, SLOT_HOLTER_FILE, SLOT_ECO_REFERTO)
# I PDF che si controllano (pagine, pagina 1, peso): consulti/pdf_esame.py.
CATEGORIE_PDF_ESAME = (CategoriaAllegato.ECG_PDF, CategoriaAllegato.HOLTER_REFERTO)

ESTENSIONI_IMMAGINE = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tif', '.tiff', '.heic', '.heif'}
ESTENSIONI_VIDEO = {'.mp4', '.m4v', '.mov', '.avi', '.webm', '.mkv', '.wmv', '.mpg', '.mpeg', '.ogv'}
# Il DICOM non si accetta (5/12/2026): nessun pydicom sul server, e i browser
# non lo aprono. Si riconosce solo per dire a chi carica cosa fare invece.
ESTENSIONI_DICOM = {'.dcm', '.dicom'}
FRASE_DICOM = ('I file DICOM non si caricano: esporta dall\'ecografo il filmato in MP4 o AVI, '
               'oppure l\'immagine in JPG o PNG.')

# Cosa accetta il selettore file di ogni zona (attributo accept): e' solo un
# aiuto, la regola vera e' categoria_per().
ACCETTA = {
    SLOT_ECG: '.pdf,application/pdf',
    SLOT_HOLTER_REFERTO: '.pdf,application/pdf',
    SLOT_HOLTER_FILE: '',
    SLOT_ECO_REFERTO: '.pdf,application/pdf',
    SLOT_PROIEZIONE: 'video/*,image/*,.avi,.mov,.mkv,.wmv',
    SLOT_CARTELLA: '.pdf,application/pdf,video/*,image/*,.avi,.mov,.mkv,.wmv',
}
ACCETTA_CLIP = 'video/*,.mp4,.mov,.avi,.mkv,.wmv'
ACCETTA_STATICA = 'image/*'


def accetta_per(proiezione):
    """L'attributo accept del selettore file di una riga di proiezione."""
    from eco.models import TipoMedia
    if proiezione.tipo_media == TipoMedia.CLIP:
        return ACCETTA_CLIP
    if proiezione.tipo_media == TipoMedia.STATICA:
        return ACCETTA_STATICA
    return ACCETTA[SLOT_PROIEZIONE]


class CaricamentoNonValido(Exception):
    """Il messaggio e' pensato per l'utente."""


class GiaCaricato(CaricamentoNonValido):
    """Lo stesso file (stessa impronta) e' gia' nella richiesta: dalla
    cartella non si duplica. Non e' un errore per chi carica."""


def genere_file(nome, mime=''):
    """'pdf', 'immagine', 'video', 'dicom' o 'altro'. Prima l'estensione
    ('dicom' serve solo a rifiutarlo con la frase giusta: FRASE_DICOM)
    (i browser dichiarano MIME diversi per lo stesso file), poi il MIME."""
    ext = os.path.splitext(nome or '')[1].lower()
    mime = (mime or mimetypes.guess_type(nome or '')[0] or '').lower()
    if ext == '.pdf' or mime == 'application/pdf':
        return 'pdf'
    if ext in ESTENSIONI_DICOM or mime == 'application/dicom':
        return 'dicom'
    if ext in ESTENSIONI_VIDEO or mime.startswith('video/'):
        return 'video'
    if ext in ESTENSIONI_IMMAGINE or mime.startswith('image/'):
        return 'immagine'
    return 'altro'


def _mb(byte):
    return f'{byte / (1024 * 1024):.0f}'


def categoria_per(slot, nome, mime='', proiezione=None):
    """La categoria dell'allegato per un file caricato in quello slot, o
    CaricamentoNonValido con la frase che dice cosa serve. Per le proiezioni
    conta anche cosa si aspetta la riga (`tipo_media`): un filmato in una
    riga «immagine» si rifiuta. Un DICOM si rifiuta ovunque."""
    genere = genere_file(nome, mime)
    nome_breve = os.path.basename(nome or '') or 'il file'
    if genere == 'dicom':
        raise CaricamentoNonValido(FRASE_DICOM)
    if slot == SLOT_ECG:
        if genere == 'pdf':
            return CategoriaAllegato.ECG_PDF
        raise CaricamentoNonValido(
            f'Il tracciato va caricato in PDF, esportato dall\'elettrocardiografo: «{nome_breve}» non lo e\'.')
    if slot == SLOT_HOLTER_REFERTO:
        if genere == 'pdf':
            return CategoriaAllegato.HOLTER_REFERTO
        raise CaricamentoNonValido(
            f'Il referto del software Holter va caricato in PDF: «{nome_breve}» non lo e\'. '
            f'Il file dell\'apparecchio va nella zona qui sotto.')
    if slot == SLOT_HOLTER_FILE:
        return CategoriaAllegato.HOLTER_FILE
    if slot == SLOT_ECO_REFERTO:
        if genere == 'pdf':
            return CategoriaAllegato.ECO_REFERTO_PDF
        raise CaricamentoNonValido(
            f'Il referto dell\'ecografo va caricato in PDF: «{nome_breve}» non lo e\'. '
            f'Filmati e immagini vanno nelle righe delle proiezioni.')
    if slot == SLOT_CARTELLA:
        if genere == 'pdf':
            return CategoriaAllegato.ALTRO
        if genere == 'video':
            return CategoriaAllegato.ECO_CLIP
        if genere == 'immagine':
            return CategoriaAllegato.ECO_STATICA
        raise CaricamentoNonValido(
            f'«{nome_breve}» non e\' un file dell\'esame: servono il PDF delle misure, i filmati e le immagini.')
    if slot == SLOT_PROIEZIONE:
        from eco.models import TipoMedia
        media = proiezione.tipo_media if proiezione is not None else TipoMedia.ENTRAMBI
        vuole_clip = media in (TipoMedia.CLIP, TipoMedia.ENTRAMBI)
        vuole_statica = media in (TipoMedia.STATICA, TipoMedia.ENTRAMBI)
        if genere == 'video' and vuole_clip:
            return CategoriaAllegato.ECO_CLIP
        if genere == 'immagine' and vuole_statica:
            return CategoriaAllegato.ECO_STATICA
        if genere == 'immagine':
            raise CaricamentoNonValido(
                f'In questa riga va un filmato (MP4, AVI o MOV): «{nome_breve}» e\' un\'immagine.')
        if genere == 'video':
            raise CaricamentoNonValido(
                f'In questa riga va un\'immagine (JPG o PNG): «{nome_breve}» e\' un filmato.')
        raise CaricamentoNonValido(
            f'Per una proiezione carica un filmato (MP4, AVI, MOV) o un\'immagine (JPG, PNG): '
            f'«{nome_breve}» non e\' ne\' l\'uno ne\' l\'altro.')
    raise CaricamentoNonValido('Zona di caricamento sconosciuta: ricarica la pagina e riprova.')


def _testo_altro(richiesta, proiezione_id):
    """Il testo di una riga «Altro» (eco.models.RigaAggiunta): vale gia' come
    nota «cosa mostra» del filmato libero, il collega non lo riscrive."""
    return richiesta.righe_aggiunte.filter(proiezione_id=proiezione_id).values_list('testo', flat=True).first() or ''


def _ecg_per_integrazione(richiesta, slot):
    """Con un'integrazione aperta il collega aggiunge il tracciato che il
    consulente ha chiesto, accanto al primo: sostituirlo toglierebbe quello
    gia' letto. In bozza invece il tracciato e' un PDF solo."""
    from .models import StatoRichiesta
    return slot == SLOT_ECG and richiesta.stato != StatoRichiesta.BOZZA


def _verifica(richiesta, slot, proiezione_id, sostituisci_id, nota=''):
    """Controlla slot, proiezione, posto libero nella riga e allegato da
    sostituire prima di toccare lo storage. Ritorna (proiezione, vecchio)."""
    if slot not in SLOT_PER_TIPO.get(richiesta.tipo_esame, ()):
        raise CaricamentoNonValido(
            f'Questa zona non c\'entra con {richiesta.get_tipo_esame_display().lower()}: '
            f'ricarica la pagina e riprova.')
    proiezione = None
    if slot == SLOT_PROIEZIONE:
        from eco.models import ProiezioneCatalogo
        proiezione = ProiezioneCatalogo.objects.filter(pk=proiezione_id or None, attiva=True).first()
        if proiezione is None:
            raise CaricamentoNonValido('Proiezione non trovata nel catalogo: ricarica la pagina e riprova.')
    vecchio = None
    if sostituisci_id:
        vecchio = richiesta.allegati.filter(pk=sostituisci_id).first()
        if vecchio is None:
            raise CaricamentoNonValido('Il file da sostituire non c\'e\' piu\': ricarica la pagina.')
        return proiezione, vecchio
    # Una riga = un file: per cambiarlo si usa «Sostituisci».
    if proiezione is not None:
        if richiesta.proiezioni.filter(proiezione=proiezione).exists():
            raise CaricamentoNonValido(
                f'«{proiezione.nome}» ha gia\' il suo file: per cambiarlo usa «Sostituisci».')
        if proiezione.libera and not (nota or '').strip() and not _testo_altro(richiesta, proiezione.pk):
            raise CaricamentoNonValido('Scrivi in breve cosa mostra il filmato o cosa chiedi al collega.')
    elif (slot in SLOT_UNICI and not _ecg_per_integrazione(richiesta, slot)
          and richiesta.allegati.filter(categoria__in=CATEGORIE_PER_SLOT[slot]).exists()):
        raise CaricamentoNonValido('Qui c\'e\' gia\' un file: per cambiarlo usa «Sostituisci».')
    return proiezione, vecchio


def _verifica_dimensione(categoria, dimensione):
    from . import regole
    if categoria == CategoriaAllegato.ECO_CLIP and dimensione and dimensione > settings.ECO_CLIP_MAX_BYTE:
        raise CaricamentoNonValido(
            f'Il filmato pesa {_mb(dimensione)} MB: il limite per una clip e\' {_mb(settings.ECO_CLIP_MAX_BYTE)} MB. '
            f'Esporta dall\'ecografo un filmato {regole.frase_durata_clip()}, oppure in MP4.')
    if categoria in CATEGORIE_PDF_ESAME and dimensione and dimensione > settings.PDF_ESAME_MAX_BYTE:
        raise CaricamentoNonValido(
            f'Il PDF pesa {_mb(dimensione)} MB: il limite e\' {_mb(settings.PDF_ESAME_MAX_BYTE)} MB. '
            f'Esportalo di nuovo dall\'apparecchio, senza immagini ad alta risoluzione.')


def _esamina_pdf(categoria, file_obj, nome):
    """(pagine, pagina 1) del PDF di un ECG o Holter; CaricamentoNonValido se
    non si apre. (None, None) per le altre categorie."""
    if categoria not in CATEGORIE_PDF_ESAME:
        return None, None
    from . import pdf_esame
    try:
        return pdf_esame.esamina(file_obj)
    except pdf_esame.PdfNonLeggibile as e:
        logger.info('PDF non leggibile (%s): %s', nome, e)
        da_dove = ('dall\'elettrocardiografo' if categoria == CategoriaAllegato.ECG_PDF
                   else 'dal software dell\'Holter')
        raise CaricamentoNonValido(
            f'«{os.path.basename(nome or "") or "il file"}» non si apre come PDF: esportalo di nuovo {da_dove}.')


def _verifica_doppione(richiesta, slot, impronta, nome):
    if slot == SLOT_CARTELLA and impronta and richiesta.allegati.filter(sha256=impronta).exists():
        raise GiaCaricato(f'«{os.path.basename(nome or "")}» c\'e\' gia\'.')


def _impronta(file_obj):
    digest = hashlib.sha256()
    for blocco in file_obj.chunks():
        digest.update(blocco)
    file_obj.seek(0)
    return digest.hexdigest()


def controlla(richiesta, slot, nome, mime='', *, proiezione_id=None, sostituisci_id=None, dimensione=None,
              nota='', impronta=None):
    """Tutti i controlli di `allega` senza scrivere nulla: il caricamento a
    pezzi lo chiama prima di mandare il primo byte. Ritorna la categoria."""
    proiezione, _vecchio = _verifica(richiesta, slot, proiezione_id, sostituisci_id, nota)
    categoria = categoria_per(slot, nome, mime, proiezione)
    _verifica_dimensione(categoria, dimensione)
    _verifica_doppione(richiesta, slot, impronta, nome)
    return categoria


def allega(richiesta, file_obj, nome, slot, utente, *, proiezione_id=None, sostituisci_id=None,
           mime='', impronta=None, nota='', anteprima=None, percorso='', modificato_il=None, **dettaglio_audit):
    """Crea l'allegato dello slot (e la ProiezioneCaricata, se lo slot e' una
    proiezione), sostituendo un allegato esistente se richiesto. Solleva
    CaricamentoNonValido prima di scrivere qualsiasi cosa. `nota` e' il
    «cosa mostra / cosa chiedi» del filmato libero; sostituendo senza nota
    nuova resta quella di prima. `anteprima`: la miniatura del browser
    (facoltativa). `percorso` e `modificato_il` (ms): da dove viene il file
    nella cartella caricata, per l'ordine di acquisizione dello smistamento."""
    proiezione, vecchio = _verifica(richiesta, slot, proiezione_id, sostituisci_id, nota)
    categoria = categoria_per(slot, nome, mime, proiezione)
    _verifica_dimensione(categoria, getattr(file_obj, 'size', None))
    pagine, pagina_1 = _esamina_pdf(categoria, file_obj, nome)
    if slot == SLOT_CARTELLA:
        if impronta is None:
            impronta = _impronta(file_obj)
        _verifica_doppione(richiesta, slot, impronta, nome)
    nota = (nota or '').strip()[:200]
    if not nota and proiezione is not None and proiezione.libera:
        nota = _testo_altro(richiesta, proiezione.pk)
    if not nota and vecchio is not None and proiezione is not None:
        nota = vecchio.proiezioni.filter(proiezione=proiezione).values_list('nota', flat=True).first() or ''
    with transaction.atomic():
        if proiezione is not None:
            dettaglio_audit['proiezione'] = proiezione.nome
        allegato = Allegato.da_upload(richiesta, file_obj, categoria, utente, nome=nome, mime=mime,
                                      impronta=impronta, **dettaglio_audit)
        if proiezione is not None:
            from eco.models import ProiezioneCaricata
            ProiezioneCaricata.objects.create(richiesta=richiesta, proiezione=proiezione, allegato=allegato,
                                              nota=nota)
        if vecchio is not None:
            rimuovi(vecchio, utente, sostituito_da=allegato.id)
        if slot == SLOT_CARTELLA:
            from eco.smistamento.tavolo import registra_da_cartella
            registra_da_cartella(allegato, percorso or nome, modificato_il)
        if pagine is not None:
            allegato.pagine = pagine
            allegato.save(update_fields=['pagine'])
        if pagina_1 is not None:
            from . import anteprime
            anteprime.salva(allegato, pagina_1)
        else:
            _anteprima(allegato, anteprima)
        if categoria == CategoriaAllegato.ECO_CLIP:
            allegato.stato = StatoAllegato.DA_CONVERTIRE
            allegato.save(update_fields=['stato'])
    return allegato


def _anteprima(allegato, file_anteprima):
    """La miniatura del browser se c'e' e va bene; per un'immagine, se no,
    quella fatta qui. Un'anteprima che non riesce non ferma il caricamento."""
    from . import anteprime
    if anteprime.da_upload(allegato, file_anteprima):
        return
    if genere_file(allegato.nome_originale, allegato.mime) == 'immagine':
        anteprime.assicura(allegato)


def rimuovi(allegato, utente, **dettaglio_audit):
    """Toglie l'allegato, la sua ProiezioneCaricata e il file; lascia l'audit."""
    richiesta = allegato.richiesta
    nome, pk = allegato.nome_originale, allegato.pk
    allegato.proiezioni.all().delete()
    if allegato.anteprima:
        allegato.anteprima.delete(save=False)
    if allegato.file:
        allegato.file.delete(save=False)
    allegato.delete()
    richiesta.registra('ALLEGATO_ELIMINATO', utente, allegato=pk, nome=nome, **dettaglio_audit)
    return nome

