"""Il PDF dell'esame allegato al referto Holter (Andre, 12/12/2026).

Chi referta un Holter riapre la registrazione con il suo software e puo'
allegare al referto il PDF che ne esce: facoltativo, solo Holter, solo chi
referta. In bozza si sostituisce e si toglie; con la firma resta legato a
quella versione e non cambia piu' (per cambiarlo serve una rettifica, e
ogni versione tiene il suo). Chi ha chiesto lo apre dal referto firmato.
Fixture in conftest.py: mondo, pdf_finto."""

import os

import pytest
from django.conf import settings as impostazioni
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accounts.models import CompetenzaRefertatore
from consulti.models import Allegato, CategoriaAllegato, Paziente, Richiesta, StatoRichiesta
from core.tipi import TipoEsame
from referti.models import Referto, VersioneReferto

TESTI = {'descrizione': 'Registrazione di 24 ore.', 'conclusioni': 'Aritmia ventricolare complessa.',
         'raccomandazioni': 'Controllo a un mese.'}
PDF = b'%PDF-1.4 esame holter'
PDF_2 = b'%PDF-1.4 esame holter corretto'


def _pdf(nome='holter_24h.pdf', contenuto=PDF):
    return SimpleUploadedFile(nome, contenuto, content_type='application/pdf')


def _allega(client, caso, file_obj=None, htmx=True):
    extra = {'HTTP_HX_REQUEST': 'true'} if htmx else {}
    return client.post(reverse('referti:pdf_esame', args=[caso.pk]), {'pdf_esame': file_obj or _pdf()}, **extra)


def _salva(client, caso, **dati):
    return client.post(reverse('referti:salva_bozza', args=[caso.pk]), {**TESTI, **dati})


def _referto(caso):
    return Referto.objects.get(richiesta=caso)


def _sul_disco(nome):
    return os.path.isfile(os.path.join(impostazioni.MEDIA_ROOT, nome))


@pytest.fixture
def holter(db, mondo):
    """Un Holter PRESO IN CARICO da `ref`, con la copia di lavoro del referto."""
    CompetenzaRefertatore.objects.create(refertatore=mondo.ref, tipo_esame=TipoEsame.HOLTER, referente=True)
    caso = Richiesta.objects.create(tipo_esame=TipoEsame.HOLTER, richiedente=mondo.richiedente,
                                    clinica=mondo.clinica, refertatore=mondo.ref, quesito='Sincopi?')
    Paziente.objects.create(richiesta=caso, nome='Birba')
    Allegato.da_upload(caso, SimpleUploadedFile('birba.hlt', b'HOLTER'), CategoriaAllegato.HOLTER_FILE,
                       mondo.richiedente.user)
    caso.invia(mondo.richiedente.user)
    caso.prendi_in_carico(mondo.ref, mondo.ref.user)
    Referto.objects.create(richiesta=caso)
    return caso


@pytest.fixture
def ref_loggato(client, mondo):
    client.force_login(mondo.ref.user)
    return client


def test_il_riquadro_c_e_per_l_holter_e_non_per_l_ecg(ref_loggato, holter, caso_in_carico):
    pagina = ref_loggato.get(reverse('referti:refertazione', args=[holter.pk])).content.decode()
    assert 'PDF dell\'esame · facoltativo' in pagina and 'Un solo PDF, fino a 20 MB' in pagina
    ecg = ref_loggato.get(reverse('referti:refertazione', args=[caso_in_carico.pk])).content.decode()
    assert 'id="pdf-esame"' not in ecg and 'id="pdf-esame"' in pagina
    # E la rotta non accetta un ECG.
    assert _allega(ref_loggato, caso_in_carico).status_code == 404


def test_allegare_non_firma_e_il_pdf_si_riapre(ref_loggato, holter, settings):
    settings.DEBUG = True
    risposta = _allega(ref_loggato, holter)
    assert risposta.status_code == 200
    riquadro = risposta.content.decode()
    assert 'holter_24h.pdf' in riquadro and 'Sostituisci' in riquadro and 'Rimuovi' in riquadro
    referto = _referto(holter)
    assert referto.pdf_esame and referto.pdf_esame_nome == 'holter_24h.pdf' and not referto.firmato
    holter.refresh_from_db()
    assert holter.stato == StatoRichiesta.PRESA_IN_CARICO and not VersioneReferto.objects.exists()
    aperto = ref_loggato.get(reverse('referti:pdf_esame', args=[holter.pk]))
    assert aperto.status_code == 200 and b''.join(aperto.streaming_content) == PDF


def test_si_allega_anche_senza_copia_di_lavoro(ref_loggato, holter):
    """Collaudo del 12/12/2026: un caso appena preso in carico, senza che la
    pagina di refertazione avesse ancora creato la copia di lavoro, rispondeva
    «il PDF dell'esame non si cambia». Ora la copia nasce qui, come in salva_bozza."""
    Referto.objects.filter(richiesta=holter).delete()
    risp = _allega(ref_loggato, holter)
    assert 'il PDF dell' not in risp.content.decode().split('data-pdf-esame-stato')[-1]
    assert _referto(holter).pdf_esame


def test_senza_htmx_si_torna_alla_pagina(ref_loggato, holter):
    risposta = _allega(ref_loggato, holter, htmx=False)
    assert risposta.status_code == 302 and risposta.url.endswith('#pdf-esame')
    assert _referto(holter).pdf_esame


def test_cio_che_non_e_un_pdf_non_entra(ref_loggato, holter, settings):
    risposta = _allega(ref_loggato, holter, SimpleUploadedFile('strisce.png', b'\x89PNG', 'image/png'))
    assert risposta.status_code == 200 and 'non e\' un PDF' in risposta.content.decode().replace('&#x27;', '\'')
    settings.PDF_ESAME_MAX_BYTE = 10
    risposta = _allega(ref_loggato, holter)
    assert 'il limite e' in risposta.content.decode().replace('&#x27;', '\'')
    assert not _referto(holter).pdf_esame


def test_sostituire_e_togliere_in_bozza_cancella_il_file_vecchio(ref_loggato, holter):
    _allega(ref_loggato, holter)
    primo = _referto(holter).pdf_esame.name
    _allega(ref_loggato, holter, _pdf('corretto.pdf', PDF_2))
    referto = Referto.objects.get(richiesta=holter)
    assert referto.pdf_esame_nome == 'corretto.pdf' and referto.pdf_esame.name != primo
    assert not _sul_disco(primo) and _sul_disco(referto.pdf_esame.name)
    secondo = referto.pdf_esame.name
    risposta = ref_loggato.post(reverse('referti:pdf_esame_togli', args=[holter.pk]), HTTP_HX_REQUEST='true')
    assert risposta.status_code == 200 and 'Trascina qui il PDF dell\'esame' in risposta.content.decode().replace('&#x27;', '\'')
    assert not Referto.objects.get(richiesta=holter).pdf_esame and not _sul_disco(secondo)


def test_solo_chi_referta_allega_toglie_e_apre_la_bozza(client, holter, mondo):
    client.force_login(mondo.ref.user)
    _allega(client, holter)
    for utente in (mondo.ref2.user, mondo.richiedente.user, mondo.staff, mondo.estraneo):
        client.force_login(utente)
        assert _allega(client, holter, _pdf('intruso.pdf')).status_code in (403, 404)
        assert client.post(reverse('referti:pdf_esame_togli', args=[holter.pk])).status_code in (403, 404)
        assert client.get(reverse('referti:pdf_esame', args=[holter.pk])).status_code in (403, 404)
    assert Referto.objects.get(richiesta=holter).pdf_esame_nome == 'holter_24h.pdf'


def test_si_firma_anche_senza_pdf(ref_loggato, holter, pdf_finto):
    _salva(ref_loggato, holter)
    ref_loggato.post(reverse('referti:firma', args=[holter.pk]))
    versione = VersioneReferto.objects.get()
    assert not versione.pdf_esame
    pagina = ref_loggato.get(reverse('referti:refertazione', args=[holter.pk])).content.decode()
    assert 'Allegato al referto' not in pagina and 'Scarica il PDF' in pagina


def test_la_firma_lega_il_pdf_alla_versione_e_chi_ha_chiesto_lo_apre(client, holter, mondo, pdf_finto, settings):
    settings.DEBUG = True
    client.force_login(mondo.ref.user)
    _salva(client, holter)
    _allega(client, holter)
    mail.outbox.clear()
    client.post(reverse('referti:firma', args=[holter.pk]))
    versione = VersioneReferto.objects.get()
    assert versione.pdf_esame.name == _referto(holter).pdf_esame.name and versione.pdf_esame_nome == 'holter_24h.pdf'
    # L'email resta senza allegati e senza il nome del file.
    assert mail.outbox and all(not m.attachments and 'holter_24h' not in m.body for m in mail.outbox)

    client.force_login(mondo.richiedente.user)
    pagina = client.get(reverse('consulti:dettaglio', args=[holter.pk])).content.decode().replace('&#x27;', '\'')
    url = reverse('referti:pdf_esame_versione', args=[versione.pk])
    assert 'Allegato al referto' in pagina and 'PDF dell\'esame Holter' in pagina and url in pagina
    assert 'Scarica il referto (PDF)' in pagina
    aperto = client.get(url)
    assert aperto.status_code == 200 and b''.join(aperto.streaming_content) == PDF
    assert f'{holter.codice}_v1_esame.pdf' in aperto['Content-Disposition']
    # La bozza di chi referta non e' sua, e un estraneo non apre niente.
    assert client.get(reverse('referti:pdf_esame', args=[holter.pk])).status_code in (403, 404)
    client.force_login(mondo.estraneo)
    assert client.get(url).status_code == 404
    client.force_login(mondo.staff)
    assert client.get(url).status_code == 200


def test_dopo_la_firma_il_pdf_della_versione_non_cambia_piu(client, holter, mondo, pdf_finto, settings):
    """Sostituire o togliere il PDF dopo la firma tocca solo la copia di
    lavoro: la versione 1 tiene il suo file, che resta sul disco. Con la
    rettifica la versione 2 prende quello nuovo."""
    settings.DEBUG = True
    client.force_login(mondo.ref.user)
    _salva(client, holter)
    _allega(client, holter)
    client.post(reverse('referti:firma', args=[holter.pk]))
    v1 = VersioneReferto.objects.get()
    file_v1 = v1.pdf_esame.name

    # Una versione firmata non si riscrive, nemmeno nel PDF dell'esame.
    v1.pdf_esame = 'referti/esame/altro.pdf'
    with pytest.raises(ValueError):
        v1.save()

    _allega(client, holter, _pdf('corretto.pdf', PDF_2))
    v1 = VersioneReferto.objects.get()
    assert v1.pdf_esame.name == file_v1 and _sul_disco(file_v1)
    # Chi ha chiesto vede ancora quello firmato, non la bozza della rettifica.
    client.force_login(mondo.richiedente.user)
    pagina = client.get(reverse('consulti:dettaglio', args=[holter.pk])).content.decode()
    assert 'holter_24h.pdf' in pagina and 'corretto.pdf' not in pagina

    # Solo il PDF e' cambiato: basta per una rettifica (con il motivo).
    client.force_login(mondo.ref.user)
    _salva(client, holter, motivo_rettifica='PDF dell\'esame sbagliato.')
    client.post(reverse('referti:rettifica', args=[holter.pk]))
    v1, v2 = VersioneReferto.objects.order_by('numero')
    assert v2.pdf_esame_nome == 'corretto.pdf' and v1.pdf_esame.name == file_v1
    client.force_login(mondo.richiedente.user)
    for versione, contenuto in ((v1, PDF), (v2, PDF_2)):
        aperto = client.get(reverse('referti:pdf_esame_versione', args=[versione.pk]))
        assert b''.join(aperto.streaming_content) == contenuto
    pagina = client.get(reverse('consulti:dettaglio', args=[holter.pk])).content.decode()
    assert 'corretto.pdf' in pagina and reverse('referti:pdf_esame_versione', args=[v1.pk]) in pagina


def test_a_caso_chiuso_senza_risposta_il_pdf_non_si_cambia(ref_loggato, holter, mondo):
    Richiesta.objects.filter(pk=holter.pk).update(stato=StatoRichiesta.NON_REFERTABILE)
    risposta = _allega(ref_loggato, holter)
    assert 'non si cambia' in risposta.content.decode()
    assert not Referto.objects.get(richiesta=holter).pdf_esame
