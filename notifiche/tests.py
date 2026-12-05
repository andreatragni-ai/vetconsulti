from unittest import mock

import pytest
from django.contrib.auth.models import User
from django.core import mail

from accounts.models import Clinica, Refertatore, Richiedente
from consulti.models import Paziente, Richiesta
from core.tipi import TipoEsame
from notifiche.models import InvioEmail
from notifiche.servizi import avvisa_caso_arrivato, avvisa_referto_pronto


@pytest.mark.django_db
def test_avvisi_registrati(settings):
    settings.CONSULTI_BASE_URL = 'https://consulti.test'
    c = Clinica.objects.create(denominazione='C')
    ric = Richiedente.objects.create(user=User.objects.create_user('v', 'v@x.it', 'pw'), clinica=c)
    ref = Refertatore.objects.create(user=User.objects.create_user('r', 'r@x.it', 'pw'))
    r = Richiesta.objects.create(tipo_esame=TipoEsame.ECG, richiedente=ric, clinica=c, refertatore=ref)
    Paziente.objects.create(richiesta=r, nome='Fido')
    assert avvisa_caso_arrivato(r)
    assert avvisa_referto_pronto(r)
    assert len(mail.outbox) == 2
    # Il refertatore arriva alla sua pagina di refertazione, il richiedente al caso.
    assert f'https://consulti.test/referti/caso/{r.pk}/' in mail.outbox[0].body
    assert f'https://consulti.test/consulti/{r.pk}/' in mail.outbox[1].body
    assert InvioEmail.objects.filter(esito='OK').count() == 2


@pytest.mark.django_db
def test_senza_refertatore_non_si_invia():
    c = Clinica.objects.create(denominazione='C')
    ric = Richiedente.objects.create(user=User.objects.create_user('v', 'v@x.it', 'pw'), clinica=c)
    r = Richiesta.objects.create(tipo_esame=TipoEsame.ECG, richiedente=ric, clinica=c)
    assert avvisa_caso_arrivato(r) is False


def test_referto_pronto_senza_pdf_rimanda_al_portale(caso_in_carico):
    """Nessun PDF allegato, mai: l'email rimanda al portale (TC3-07)."""
    assert avvisa_referto_pronto(caso_in_carico, None)
    email = mail.outbox[-1]
    assert not email.attachments and 'sulla pagina del caso' in email.body
    assert InvioEmail.objects.get(tipo='REFERTO_PRONTO').allegati == ''


def test_email_non_partita_resta_registrata(caso_inviato, settings):
    from notifiche.servizi import avvisa_caso_declinato
    settings.EMAIL_BACKEND = 'nessun.backend.Inesistente'
    caso_inviato.declina('Non referto gatti.')
    assert avvisa_caso_declinato(caso_inviato) is False
    invio = InvioEmail.objects.get(tipo='CASO_DECLINATO')
    assert invio.esito == 'ERRORE' and invio.errore


# ── Le due email dell'iscrizione (12/09/2026) ──────────────────────────────

@pytest.mark.django_db
def test_iscrizione_avvisa_il_gestore(settings):
    """Chi approva lo scopre per email, non guardando la pagina di gestione."""
    from notifiche.servizi import avvisa_gestore_iscrizione
    settings.EMAIL_GESTORE = 'andre@vetway.it'
    settings.CONSULTI_BASE_URL = 'https://consulti.test'
    c = Clinica.objects.create(denominazione='Clinica Blu')          # non approvata
    ric = Richiedente.objects.create(
        user=User.objects.create_user('v', 'v@x.it', 'pw', first_name='Luca', last_name='Verdi'),
        clinica=c, telefono='02 123')
    assert avvisa_gestore_iscrizione(ric)
    email = mail.outbox[-1]
    assert email.to == ['andre@vetway.it']
    assert 'DA APPROVARE' in email.subject and 'Luca Verdi' in email.subject
    assert 'Clinica Blu' in email.body and 'NUOVA, da approvare' in email.body
    assert 'Dati di fatturazione: mancanti' in email.body
    assert 'https://consulti.test/gestione/iscrizioni/' in email.body
    assert InvioEmail.objects.get(tipo='ISCRIZIONE').esito == 'OK'


@pytest.mark.django_db
def test_iscrizione_in_clinica_approvata_non_chiede_nulla(settings):
    """Un collega invitato in una clinica gia' approvata: l'avviso parte
    comunque (c'e' una persona nuova) ma dice che non serve fare niente."""
    from notifiche.servizi import avvisa_gestore_iscrizione
    settings.EMAIL_GESTORE = 'andre@vetway.it'
    c = Clinica.objects.create(denominazione='Clinica Rossi', approvata=True)
    capo = User.objects.create_user('capo', 'capo@x.it', 'pw', first_name='Gina', last_name='Bianchi')
    ric = Richiedente.objects.create(
        user=User.objects.create_user('v', 'v@x.it', 'pw', first_name='Luca', last_name='Verdi'), clinica=c)
    assert avvisa_gestore_iscrizione(ric, invitante=capo)
    email = mail.outbox[-1]
    assert 'DA APPROVARE' not in email.subject
    assert 'Invitato da: Gina Bianchi' in email.body
    assert 'Non devi fare nulla' in email.body


@pytest.mark.django_db
def test_approvazione_avvisa_il_richiedente(settings):
    from notifiche.servizi import avvisa_richiedente_approvato
    settings.CONSULTI_BASE_URL = 'https://consulti.test'
    c = Clinica.objects.create(denominazione='Clinica Rossi', approvata=True)
    ric = Richiedente.objects.create(
        user=User.objects.create_user('v', 'v@x.it', 'pw', first_name='Luca', last_name='Verdi'), clinica=c)
    assert avvisa_richiedente_approvato(ric)
    email = mail.outbox[-1]
    assert email.to == ['v@x.it'] and 'profilo e\' attivo' in email.subject
    # Senza dati di fatturazione l'email lo dice, e manda alla nuova richiesta.
    assert 'dati per la fatturazione elettronica' in email.body
    assert 'https://consulti.test/consulti/nuova/' in email.body
    assert InvioEmail.objects.get(tipo='APPROVAZIONE').esito == 'OK'


# ── Niente dati clinici nelle email (SPEC v3, TC3-07, 5/12/2026) ────────────

def test_nessuna_email_del_caso_porta_dati_clinici(caso_in_carico, mondo):
    """Ogni email che parla di un caso lo nomina con il codice e basta: mai
    il paziente, l'esame, il quesito, un motivo o un PDF allegato."""
    from consulti.models import Integrazione
    from notifiche import servizi
    from referti.models import Referto

    caso = caso_in_carico
    caso.motivo_rifiuto = 'Motivo clinico SEGRETO'
    referto = Referto.objects.create(richiesta=caso, conclusioni='Conclusione SEGRETA')
    with mock.patch('referti.pdf.genera_pdf', return_value=b'%PDF-1.4 finto'):
        versione = referto.firma(mondo.ref.user)
    integrazione = Integrazione(richiesta=caso, testo='Testo SEGRETO')
    mail.outbox.clear()
    servizi.avvisa_caso_arrivato(caso)
    servizi.sollecita_refertatore(caso, 24)
    servizi.avvisa_presa_rilasciata(caso, 24)
    servizi.avvisa_referto_pronto(caso, versione)
    servizi.avvisa_referto_rettificato(caso, versione)
    servizi.avvisa_caso_declinato(caso)
    servizi.avvisa_non_refertabile(caso)
    servizi.avvisa_caso_tolto(caso, mondo.ref)
    servizi.avvisa_richiedente_spostato(caso)
    servizi.avvisa_caso_annullato(caso, 'Motivo clinico SEGRETO', mondo.ref)
    servizi.avvisa_integrazione_chiesta(caso, integrazione)
    servizi.avvisa_integrazione_arrivata(caso, 2)
    assert len(mail.outbox) == 13
    for email in mail.outbox:
        testo = email.subject + email.body
        assert caso.codice in testo, email.subject
        for riservato in ('Fido', 'Elettrocardiogramma', 'Aritmia', 'SEGRET', '&#x27;'):
            assert riservato not in testo, (email.subject, riservato)
        assert not email.attachments, email.subject
