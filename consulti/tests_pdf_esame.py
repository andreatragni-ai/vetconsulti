"""TC3-03 (SPEC_teleconsulto_v3, 7/12/2026): ECG e Holter si caricano come PDF.

- ECG: un solo PDF (niente foto, niente secondo file: si sostituisce).
- Holter: il referto in PDF e il file grezzo dell'apparecchio. Dal
  12/12/2026 (Andre) obbligatorio e' il file dell'apparecchio, il PDF e'
  facoltativo; prima era il contrario.
- Il PDF deve aprirsi (pdfinfo), pesare al massimo PDF_ESAME_MAX_BYTE; se ne
  mostrano le pagine e la pagina 1 (pdftoppm). Il testo non si legge mai.

I test marcati `pdf_vero` passano da poppler: senza pdfinfo si saltano.
"""

import html
import io
import pathlib
import shutil

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from consulti.models import CategoriaAllegato
from core.tipi import TipoEsame

serve_poppler = pytest.mark.skipif(shutil.which('pdfinfo') is None or shutil.which('pdftoppm') is None,
                                   reason='serve poppler (pdfinfo, pdftoppm)')


def _t(risposta):
    if risposta.get('Content-Type', '').startswith('application/json'):
        return risposta.json().get('errore', '')
    return html.unescape(risposta.content.decode())


def _pdf(pagine=3):
    """Un PDF vero di `pagine` pagine, fatto con Pillow."""
    from PIL import Image
    fogli = [Image.new('RGB', (600, 400), (255, 230, 230)) for _ in range(pagine)]
    uscita = io.BytesIO()
    fogli[0].save(uscita, 'PDF', save_all=True, append_images=fogli[1:])
    return uscita.getvalue()


def _carica(client, richiesta, slot, nome, contenuto, mime='application/pdf', **extra):
    return client.post(reverse('consulti:carica_allegato', args=[richiesta.pk]),
                       {'slot': slot, 'file': SimpleUploadedFile(nome, contenuto, content_type=mime), **extra},
                       HTTP_ACCEPT='application/json')


@pytest.fixture
def loggato(client, mondo):
    client.force_login(mondo.richiedente.user)
    return client


@pytest.fixture
def bozza_ecg(loggato, mondo, crea_bozza):
    return crea_bozza(loggato, TipoEsame.ECG, mondo.ref, paziente={'nome': 'Bruno'})


@pytest.fixture
def bozza_holter(loggato, mondo, crea_bozza):
    from accounts.models import CompetenzaRefertatore
    CompetenzaRefertatore.objects.update_or_create(refertatore=mondo.ref, tipo_esame=TipoEsame.HOLTER,
                                                   defaults={'referente': True})
    return crea_bozza(loggato, TipoEsame.HOLTER, mondo.ref, paziente={'nome': 'Birba'})


# ── Con poppler: pagine, pagina 1, PDF rotti ─────────────────────────────────

@pytest.mark.pdf_vero
@serve_poppler
def test_il_pdf_dell_ecg_mostra_pagine_e_pagina_1(loggato, bozza_ecg):
    assert _carica(loggato, bozza_ecg, 'ecg', 'tracciato.pdf', _pdf(3)).status_code == 200
    allegato = bozza_ecg.allegati.get()
    assert allegato.categoria == CategoriaAllegato.ECG_PDF and allegato.pagine == 3 and allegato.anteprima
    pagina = _t(loggato.get(reverse('consulti:passo_carica', args=[bozza_ecg.pk])))
    assert '3 pagine' in pagina and f'src="{allegato.url_anteprima}" alt="Pagina 1 di tracciato.pdf"' in pagina


@pytest.mark.pdf_vero
@serve_poppler
def test_anche_il_referto_holter(loggato, bozza_holter):
    assert _carica(loggato, bozza_holter, 'holter_referto', 'holter.pdf', _pdf(1)).status_code == 200
    allegato = bozza_holter.allegati.get()
    assert allegato.pagine == 1 and allegato.anteprima
    assert '1 pagina ·' in _t(loggato.get(reverse('consulti:passo_carica', args=[bozza_holter.pk])))


@pytest.mark.pdf_vero
@serve_poppler
def test_un_pdf_che_non_si_apre_non_entra(loggato, bozza_ecg, bozza_holter):
    risposta = _carica(loggato, bozza_ecg, 'ecg', 'rotto.pdf', b'%PDF-1.4 non e\' un pdf')
    assert risposta.status_code == 400
    assert '«rotto.pdf» non si apre come PDF: esportalo di nuovo dall\'elettrocardiografo.' in _t(risposta)
    risposta = _carica(loggato, bozza_holter, 'holter_referto', 'rotto.pdf', b'%PDF-1.4 x')
    assert 'esportalo di nuovo dal software dell\'Holter.' in _t(risposta)
    assert not bozza_ecg.allegati.exists() and not bozza_holter.allegati.exists()


# ── Senza poppler (conftest): le regole di zona e di peso ────────────────────

def test_l_ecg_vuole_un_solo_pdf(loggato, bozza_ecg):
    risposta = _carica(loggato, bozza_ecg, 'ecg', 'foto.jpg', b'\xff\xd8\xff finta', 'image/jpeg')
    assert risposta.status_code == 400 and 'Il tracciato va caricato in PDF' in _t(risposta)
    assert _carica(loggato, bozza_ecg, 'ecg', 'a.pdf', b'%PDF-1.4 a').status_code == 200
    risposta = _carica(loggato, bozza_ecg, 'ecg', 'b.pdf', b'%PDF-1.4 b')
    assert risposta.status_code == 400 and 'usa «Sostituisci»' in _t(risposta)
    primo = bozza_ecg.allegati.get()
    assert _carica(loggato, bozza_ecg, 'ecg', 'b.pdf', b'%PDF-1.4 b', sostituisci=primo.pk).status_code == 200
    assert list(bozza_ecg.allegati.values_list('nome_originale', flat=True)) == ['b.pdf']


def test_oltre_20_mb_non_entra(loggato, bozza_ecg, settings):
    settings.PDF_ESAME_MAX_BYTE = 10
    risposta = _carica(loggato, bozza_ecg, 'ecg', 'grande.pdf', b'%PDF-1.4 ' + b'x' * 20)
    assert risposta.status_code == 400 and 'il limite e\' 0 MB' in _t(risposta)
    assert not bozza_ecg.allegati.exists()


def test_la_pagina_dice_un_solo_pdf_fino_a_20_mb(loggato, bozza_ecg, bozza_holter):
    ecg = _t(loggato.get(reverse('consulti:passo_carica', args=[bozza_ecg.pk])))
    assert 'Un solo PDF, fino a 20 MB' in ecg and 'accept=".pdf,application/pdf"' in ecg
    assert 'foto' not in ecg.split('id="ecg"')[1].split('</div></div>')[0]
    assert 'il portale non la legge' in ecg
    holter = _t(loggato.get(reverse('consulti:passo_carica', args=[bozza_holter.pk])))
    # Dal 12/12/2026 obbligatorio e' il file dell'apparecchio, che sta sopra; il PDF e' in piu'.
    assert 'Un solo PDF, fino a 20 MB' in holter
    assert 'File dell\'apparecchio · obbligatorio' in holter
    assert 'Referto del software Holter (PDF) · facoltativo' in holter
    assert holter.index('id="holter_file"') < holter.index('id="holter_referto"')


def test_il_file_grezzo_holter_si_carica_ancora(loggato, bozza_holter):
    assert _carica(loggato, bozza_holter, 'holter_file', 'reg.dat', b'grezzo', '').status_code == 200
    assert bozza_holter.allegati.get().categoria == CategoriaAllegato.HOLTER_FILE


def test_il_passo_1_chiede_il_pdf(loggato):
    pagina = _t(loggato.get(reverse('consulti:nuova')))
    assert 'Servira\': il tracciato in PDF.' in pagina and 'foto nitida' not in pagina
    # Holter (12/12/2026): serve il file dell'apparecchio, il PDF e' in piu'.
    assert ('Servira\': il file dell\'apparecchio (la registrazione originale), in qualsiasi formato; '
            'il referto del software in PDF, se vuoi.') in pagina


def test_un_holter_gia_inviato_con_il_solo_pdf_si_apre_ancora(client, mondo):
    """La regola nuova (12/12/2026) vale all'invio: i casi Holter partiti
    prima, con il solo referto PDF, si aprono come sempre da chi ha chiesto
    e da chi referta, e si prendono in carico."""
    from django.utils import timezone

    from accounts.models import CompetenzaRefertatore
    from consulti.models import Allegato, Paziente, Richiesta, StatoRichiesta
    CompetenzaRefertatore.objects.update_or_create(refertatore=mondo.ref, tipo_esame=TipoEsame.HOLTER,
                                                   defaults={'referente': True})
    r = Richiesta.objects.create(tipo_esame=TipoEsame.HOLTER, richiedente=mondo.richiedente, clinica=mondo.clinica,
                                 refertatore=mondo.ref, quesito='Sincopi?')
    Paziente.objects.create(richiesta=r, nome='Birba')
    Allegato.da_upload(r, SimpleUploadedFile('holter.pdf', _pdf(1), 'application/pdf'),
                       CategoriaAllegato.HOLTER_REFERTO, mondo.richiedente.user)
    # Com'era partito allora: inviato senza il file dell'apparecchio.
    Richiesta.objects.filter(pk=r.pk).update(stato=StatoRichiesta.INVIATA, inviata_il=timezone.now())
    r.refresh_from_db()
    client.force_login(mondo.richiedente.user)
    assert client.get(reverse('consulti:dettaglio', args=[r.pk])).status_code == 200
    client.force_login(mondo.ref.user)
    pagina = client.get(reverse('referti:refertazione', args=[r.pk]))
    assert pagina.status_code == 200 and 'holter.pdf' in _t(pagina)
    r.prendi_in_carico(mondo.ref, mondo.ref.user)
    assert client.get(reverse('referti:refertazione', args=[r.pk])).status_code == 200


# ── Il testo dei PDF non si legge mai ────────────────────────────────────────

def test_nel_codice_non_si_estrae_il_testo_dei_pdf():
    """L'interpretazione automatica dell'apparecchio non deve finire nel
    portale: nessuno strumento di estrazione del testo nel codice."""
    radice = pathlib.Path(__file__).resolve().parent.parent
    vietati = ('pdftotext', 'extract_text', 'PdfReader', 'pdfplumber', 'pdfminer', 'get_text(')
    trovati = []
    for f in radice.rglob('*.py'):
        parti = f.relative_to(radice).parts
        if parti[0] in ('venv', '.venv', 'node_modules', '.claude') or f.name.startswith('tests'):
            continue
        testo = f.read_text(errors='ignore')
        trovati += [f'{f.relative_to(radice)}: {v}' for v in vietati if v in testo]
    assert not trovati, trovati
