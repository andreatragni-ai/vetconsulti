"""
Riaprire un caso firmato (Andre, 12/12/2026): la firma chiude tutto, ma chi
ha firmato puo' riaprire (firmato per sbaglio, materiale arrivato dopo). Non
e' uno stato: il caso resta REFERTATA, la firma successiva e' la versione
n+1 e la prestazione resta una.
"""
import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from consulti.models import StatoRichiesta, TransizioneNonValida
from referti.models import Referto, VersioneReferto
from registro.models import Prestazione


@pytest.fixture
def firmato(caso_in_carico, mondo, pdf_finto):
    referto, _ = Referto.objects.get_or_create(richiesta=caso_in_carico)
    referto.descrizione, referto.conclusioni = 'Ritmo sinusale.', 'Nei limiti.'
    referto.save()
    referto.firma(mondo.ref.user)
    caso_in_carico.refresh_from_db()
    return caso_in_carico


def _riapri(client, caso, **dati):
    return client.post(reverse('referti:riapri', args=[caso.pk]), dati, follow=True)


def test_riaprire_vuole_il_motivo_e_un_caso_firmato(firmato, mondo, caso_inviato):
    with pytest.raises(TransizioneNonValida):
        firmato.riapri('  ', mondo.ref.user)
    firmato.riapri('Firmato per sbaglio.', mondo.ref.user)
    with pytest.raises(TransizioneNonValida):
        firmato.riapri('Di nuovo.', mondo.ref.user)          # gia' riaperto


def test_un_caso_non_firmato_non_si_riapre(caso_in_carico, mondo):
    with pytest.raises(TransizioneNonValida):
        caso_in_carico.riapri('Prova.', mondo.ref.user)


def test_solo_chi_ha_firmato_riapre(client, firmato, mondo):
    for utente in (mondo.richiedente.user, mondo.ref2.user, mondo.staff):
        client.force_login(utente)
        assert client.post(reverse('referti:riapri', args=[firmato.pk]), {'motivo': 'x'}).status_code == 404
    firmato.refresh_from_db()
    assert not firmato.riaperta


def test_giro_completo_riapri_carica_firma_la_versione_2(client, firmato, mondo):
    client.force_login(mondo.ref.user)
    mail.outbox = []
    pagina = _riapri(client, firmato, motivo='E\' arrivato il tracciato lungo.', con_file='1').content.decode()
    firmato.refresh_from_db()
    assert firmato.riaperta and firmato.stato == StatoRichiesta.REFERTATA and firmato.stato_leggibile == 'Riaperto'
    assert 'Hai riaperto il caso' in pagina and 'Riapri il caso' not in pagina
    assert [m.to for m in mail.outbox] == [[mondo.richiedente.user.email]]
    assert 'tracciato lungo' not in mail.outbox[0].body       # l'email nomina solo il codice
    # Torna fra i casi da lavorare dell'esperto e fra quelli in attesa di chi ha chiesto.
    assert firmato in [r['richiesta'] for r in client.get(reverse('consulti:casi_ricevuti')).context['aperti']]
    client.force_login(mondo.richiedente.user)
    assert firmato in client.get(reverse('consulti:mie_richieste')).context['in_attesa']
    caso = client.get(reverse('consulti:dettaglio', args=[firmato.pk])).content.decode()
    assert "Il caso e' stato riaperto" in caso and 'In revisione' in caso and 'Ho caricato le integrazioni' in caso
    assert 'Nei limiti.' in caso                                # il referto di prima resta leggibile
    r = client.post(reverse('consulti:carica_allegato', args=[firmato.pk]),
                    {'slot': 'ecg', 'sostituisci': firmato.allegati.first().pk,
                     'file': SimpleUploadedFile('lungo.pdf', b'%PDF-1.4 lungo', 'application/pdf')},
                    HTTP_ACCEPT='application/json')
    assert r.status_code == 200, r.content
    client.post(reverse('consulti:integrazioni_fatte', args=[firmato.pk]))
    # L'esperto corregge e firma: versione 2, una sola prestazione, riapertura chiusa.
    client.force_login(mondo.ref.user)
    referto = firmato.referto
    referto.refresh_from_db()
    assert referto.motivo_rettifica.startswith('Caso riaperto:')
    client.post(reverse('referti:salva_bozza', args=[firmato.pk]),
                {'descrizione': 'Ritmo sinusale.', 'conclusioni': 'BAV di primo grado.', 'raccomandazioni': '',
                 'motivo_rettifica': referto.motivo_rettifica})
    client.post(reverse('referti:rettifica', args=[firmato.pk]))
    firmato.refresh_from_db()
    assert not firmato.riaperta and firmato.stato_leggibile != 'Riaperto'
    assert VersioneReferto.objects.filter(referto__richiesta=firmato).count() == 2
    assert Prestazione.objects.filter(richiesta=firmato).count() == 1
    assert not firmato.apre_al_caricamento


def test_riaperto_senza_file_il_caricamento_resta_chiuso(client, firmato, mondo):
    client.force_login(mondo.ref.user)
    _riapri(client, firmato, motivo='Firmato per sbaglio.')
    firmato.refresh_from_db()
    assert firmato.riaperta and not firmato.apre_al_caricamento
    client.force_login(mondo.richiedente.user)
    caso = client.get(reverse('consulti:dettaglio', args=[firmato.pk])).content.decode()
    assert "Il caso e' stato riaperto" in caso and 'Ho caricato le integrazioni' not in caso


def test_riaperto_si_richiude_anche_confermando_il_testo(client, firmato, mondo):
    """Senza riapertura una rettifica identica e' rifiutata; dopo aver
    riguardato il materiale l'esperto puo' confermare quello che aveva scritto."""
    client.force_login(mondo.ref.user)
    _riapri(client, firmato, motivo='Riguardo il tracciato.', con_file='1')
    client.post(reverse('referti:rettifica', args=[firmato.pk]))
    firmato.refresh_from_db()
    assert not firmato.riaperta
    assert VersioneReferto.objects.filter(referto__richiesta=firmato).count() == 2
    assert not firmato.integrazioni.filter(evasa_il__isnull=True).exists()   # chiusa con la firma
