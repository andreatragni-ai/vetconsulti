"""
I casi condivisi nella clinica (Andre, 12/12/2026): un collega della stessa
clinica sta «dalla parte di chi chiede» su ogni caso gia' partito. Le bozze
restano di chi le scrive, le email vanno a chi ha aperto il caso, il libero
professionista e le altre cliniche restano fuori.
"""
import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accounts.models import Clinica, Richiedente, TipoRichiedente
from consulti.models import Richiesta, StatoRichiesta

User = get_user_model()


@pytest.fixture
def collega(mondo):
    return Richiedente.objects.create(
        user=User.objects.create_user('collega', 'collega@x.it', 'pw', first_name='Carla', last_name='Neri'),
        clinica=mondo.clinica)


@pytest.fixture
def estranei(db):
    altra = Richiedente.objects.create(user=User.objects.create_user('altra', 'altra@x.it', 'pw'),
                                       clinica=Clinica.objects.create(denominazione='Clinica Bianchi', approvata=True))
    libero = Richiedente.objects.create(user=User.objects.create_user('libero', 'libero@x.it', 'pw'),
                                        tipo=TipoRichiedente.LIBERO_PROFESSIONISTA, approvato=True)
    return altra, libero


def test_il_collega_vede_e_apre_il_caso_partito(client, mondo, caso_inviato, collega):
    client.force_login(collega.user)
    elenco = client.get(reverse('consulti:mie_richieste')).content.decode()
    assert '<h1>Casi della clinica</h1>' in elenco and caso_inviato.codice in elenco
    assert 'chiesto da' in elenco
    pagina = client.get(reverse('consulti:dettaglio', args=[caso_inviato.pk]))
    assert pagina.status_code == 200 and 'della tua clinica' in pagina.content.decode()
    allegato = caso_inviato.allegati.first()
    assert client.get(reverse('scarica_allegato', args=[allegato.pk])).status_code == 200
    # «Solo i miei» lo toglie dall'elenco.
    assert caso_inviato.codice not in client.get(reverse('consulti:mie_richieste') + '?miei=1').content.decode()


def test_chi_non_e_della_clinica_resta_fuori(client, caso_inviato, estranei):
    for estraneo in estranei:
        client.force_login(estraneo.user)
        assert client.get(reverse('consulti:dettaglio', args=[caso_inviato.pk])).status_code == 404
        assert client.get(reverse('scarica_allegato', args=[caso_inviato.allegati.first().pk])).status_code == 404
        assert caso_inviato.codice not in client.get(reverse('consulti:mie_richieste')).content.decode()
        assert client.post(reverse('consulti:annulla', args=[caso_inviato.pk])).status_code == 404
    caso_inviato.refresh_from_db()
    assert caso_inviato.stato == StatoRichiesta.INVIATA


def test_due_liberi_professionisti_non_si_vedono(client, db, estranei):
    """Senza clinica non c'e' condivisione: clinica vuota non vuol dire «stessa clinica»."""
    _altra, libero = estranei
    secondo = Richiedente.objects.create(user=User.objects.create_user('libero2', 'l2@x.it', 'pw'),
                                         tipo=TipoRichiedente.LIBERO_PROFESSIONISTA, approvato=True)
    caso = Richiesta.objects.create(tipo_esame='ECG', richiedente=libero, quesito='?', stato=StatoRichiesta.INVIATA)
    client.force_login(secondo.user)
    assert client.get(reverse('consulti:dettaglio', args=[caso.pk])).status_code == 404
    assert caso.codice not in client.get(reverse('consulti:mie_richieste')).content.decode()


def test_la_bozza_resta_di_chi_la_scrive(client, mondo, collega, crea_bozza):
    client.force_login(mondo.richiedente.user)
    bozza = crea_bozza(client, 'ECG', mondo.ref)
    client.force_login(collega.user)
    assert bozza.codice not in client.get(reverse('consulti:mie_richieste')).content.decode()
    assert client.get(reverse('consulti:dettaglio', args=[bozza.pk])).status_code == 404
    assert client.get(reverse('consulti:passo_carica', args=[bozza.pk])).status_code == 404
    assert client.post(reverse('consulti:annulla', args=[bozza.pk])).status_code == 404


def test_il_collega_agisce_e_resta_scritto_chi_e_stato(client, mondo, caso_in_carico, collega):
    """Carica l'integrazione, la consegna e scrive un messaggio: l'audit porta
    il suo nome, le email all'esperto partono, «Nuovo» resta di chi ha aperto."""
    caso_in_carico.chiedi_integrazione('Serve la derivazione II lunga.', mondo.ref.user)
    client.force_login(collega.user)
    r = client.post(reverse('consulti:carica_allegato', args=[caso_in_carico.pk]),
                    {'slot': 'ecg', 'sostituisci': caso_in_carico.allegati.first().pk,
                     'file': SimpleUploadedFile('lungo.pdf', b'%PDF-1.4 derivazione II', 'application/pdf')},
                    HTTP_ACCEPT='application/json')
    assert r.status_code == 200, r.content
    mail.outbox = []
    client.post(reverse('consulti:integrazioni_fatte', args=[caso_in_carico.pk]))
    assert not caso_in_carico.integrazioni.filter(evasa_il__isnull=True).exists()
    assert caso_in_carico.audit.get(azione='INTEGRAZIONE_EVASA').utente == collega.user
    assert [m.to for m in mail.outbox] == [[mondo.ref.user.email]]
    client.post(reverse('consulti:scrivi_messaggio', args=[caso_in_carico.pk]), {'testo': 'Caricato io per Giulia.'})
    assert caso_in_carico.commenti.filter(autore=collega.user).exists()


def test_la_risposta_resta_nuova_per_chi_ha_aperto_il_caso(client, mondo, caso_in_carico, collega, pdf_finto):
    from referti.models import Referto
    referto, _ = Referto.objects.get_or_create(richiesta=caso_in_carico)
    referto.conclusioni = 'Nei limiti.'
    referto.save()
    mail.outbox = []
    versione = referto.firma(mondo.ref.user)
    client.force_login(collega.user)
    assert client.get(reverse('consulti:dettaglio', args=[caso_in_carico.pk])).status_code == 200
    assert client.get(reverse('referti:stampa_versione', args=[versione.pk])).status_code == 200
    caso_in_carico.refresh_from_db()
    assert caso_in_carico.risposta_letta_il is None       # l'ha letta il collega, non chi l'ha chiesta
