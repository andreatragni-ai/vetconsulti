"""
Il PDF di un ECG o di un Holter (SPEC_teleconsulto_v3, TC3-03, 7/12/2026).

Quando arriva il tracciato ECG o il referto del software Holter, qui si
controlla che sia un PDF che si apre (`pdfinfo`), se ne contano le pagine e
si fa la miniatura della pagina 1 (`pdftoppm`), che diventa l'anteprima
dell'allegato. Un PDF che non si apre non entra: il messaggio dice di
riesportarlo dall'apparecchio. Il limite di peso e' PDF_ESAME_MAX_BYTE
(20 MB), controllato in consulti/caricamento.py prima di scrivere.

## Il testo del PDF non si legge mai

L'apparecchio stampa spesso la sua interpretazione automatica («ritmo
sinusale», «QT lungo»...). Il portale NON estrae il testo dei PDF e non lo
copia da nessuna parte: si guarda solo quante pagine ha e com'e' la prima.
`consulti/tests_pdf_esame.py` controlla che nel codice non compaiano
strumenti di estrazione del testo.

## Senza poppler

Sul server `pdfinfo` e `pdftoppm` ci sono (pacchetto poppler-utils), sul Mac
di sviluppo con Homebrew. Se mancano il PDF si accetta com'e', senza pagine
ne' miniatura: un controllo che non si puo' fare non ferma il collega.
"""

import logging
import os
import re
import shutil
import subprocess
import tempfile

from django.conf import settings

logger = logging.getLogger('consulti')

TIMEOUT_S = 30


class PdfNonLeggibile(Exception):
    pass


def _binario(nome):
    return shutil.which(getattr(settings, f'{nome.upper()}_BIN', nome))


def _copia_in_locale(file_obj, cartella):
    """Il PDF su disco, perche' poppler legge un percorso."""
    percorso = getattr(file_obj, 'temporary_file_path', None)
    if callable(percorso):
        return percorso()
    destinazione = os.path.join(cartella, 'esame.pdf')
    if hasattr(file_obj, 'seek'):
        file_obj.seek(0)
    with open(destinazione, 'wb') as uscita:
        if hasattr(file_obj, 'chunks'):
            for blocco in file_obj.chunks():
                uscita.write(blocco)
        else:
            shutil.copyfileobj(file_obj, uscita)
    if hasattr(file_obj, 'seek'):
        file_obj.seek(0)
    return destinazione


def _pagine(percorso):
    pdfinfo = _binario('pdfinfo')
    if pdfinfo is None:
        return None
    try:
        esito = subprocess.run([pdfinfo, percorso], capture_output=True, timeout=TIMEOUT_S)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise PdfNonLeggibile(str(e)) from e
    trovato = re.search(rb'^Pages:\s+(\d+)', esito.stdout or b'', re.M)
    if esito.returncode != 0 or not trovato or int(trovato.group(1)) < 1:
        raise PdfNonLeggibile((esito.stderr or b'').decode(errors='replace')[:200])
    return int(trovato.group(1))


def _pagina_1(percorso, cartella):
    """I byte JPEG della pagina 1 ridotta, o None."""
    from .anteprime import AnteprimaNonValida, jpeg_ridotto
    pdftoppm = _binario('pdftoppm')
    if pdftoppm is None:
        return None
    radice = os.path.join(cartella, 'pagina')
    try:
        subprocess.run([pdftoppm, '-f', '1', '-l', '1', '-r', '60', '-jpeg', '-singlefile', percorso, radice],
                       check=True, capture_output=True, timeout=TIMEOUT_S)
        return jpeg_ridotto(radice + '.jpg')
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError, AnteprimaNonValida) as e:
        logger.warning('Pagina 1 del PDF non disegnata: %s', e)
        return None


def esamina(file_obj):
    """(pagine, jpeg della pagina 1) di un PDF caricato; (None, None) se
    poppler non c'e'. Solleva PdfNonLeggibile se il PDF non si apre."""
    with tempfile.TemporaryDirectory() as cartella:
        percorso = _copia_in_locale(file_obj, cartella)
        pagine = _pagine(percorso)
        if pagine is None:
            return None, None
        return pagine, _pagina_1(percorso, cartella)
