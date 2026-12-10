"""Test di sorveglia_consulti: sollecito al refertatore a meta' del tempo di
risposta (48 ore per tutti dal 7/12/2026: sollecito a 24, una volta sola per
invio), --prova che non tocca nulla, rilascio delle prese in carico scadute
con l'avviso al refertatore. L'avviso al gestore e il promemoria di rientro
(TC3-09) stanno in tests_consulenti.py.
Fixture in conftest.py: mondo, caso_inviato, caso_in_carico."""

from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.utils import timezone

from consulti.models import Richiesta, StatoRichiesta
from notifiche.models import InvioEmail, TipoInvio


# ── sorveglia_consulti: sollecito a meta' tempo e rilascio ──────────────────

def _indietro(richiesta, ore, campo='inviata_il'):
    Richiesta.objects.filter(pk=richiesta.pk).update(**{campo: timezone.now() - timedelta(hours=ore)})
    richiesta.refresh_from_db()


def _sorveglia(*argomenti):
    out = StringIO()
    call_command('sorveglia_consulti', *argomenti, stdout=out)
    return out.getvalue()


def _solleciti():
    return [m for m in mail.outbox if 'Promemoria' in m.subject]


def test_sollecito_a_meta_tempo_una_volta_sola(caso_inviato, mondo):
    _indietro(caso_inviato, 23)                      # 48 h per tutti: meta' = 24 h
    assert 'Nessun caso da sollecitare' in _sorveglia()
    _indietro(caso_inviato, 25)
    out = _sorveglia()
    assert caso_inviato.codice in out
    assert len(_solleciti()) == 1 and _solleciti()[0].to == ['ref@x.it']
    assert '48 ore' in _solleciti()[0].body
    assert caso_inviato.audit.filter(azione='SOLLECITO').count() == 1
    _sorveglia()
    _sorveglia()
    assert len(_solleciti()) == 1                     # idempotente
    assert caso_inviato.audit.filter(azione='SOLLECITO').count() == 1


def test_sollecito_prova_non_invia_nulla(caso_inviato):
    _indietro(caso_inviato, 25)
    out = _sorveglia('--prova')
    assert '[prova]' in out and caso_inviato.codice in out
    assert not mail.outbox and not caso_inviato.audit.filter(azione='SOLLECITO').exists()


def test_sollecito_riparte_dopo_la_riassegnazione(caso_inviato, mondo):
    _indietro(caso_inviato, 25)
    _sorveglia()
    caso_inviato.declina('no')
    caso_inviato.riassegna(mondo.ref2)               # meta' = 24 h, di nuovo
    _sorveglia()
    assert len(_solleciti()) == 1                     # il nuovo esperto ha appena ricevuto il caso
    with mock.patch('django.utils.timezone.now', return_value=timezone.now() + timedelta(hours=25)):
        _sorveglia()
    assert [m.to for m in _solleciti()] == [['ref@x.it'], ['ref2@x.it']]


def test_rilascio_delle_prese_in_carico_scadute(caso_in_carico, settings):
    settings.CONSULTI_ORE_PRESA_IN_CARICO = 24
    _indietro(caso_in_carico, 30, 'presa_in_carico_il')
    assert '[prova]' in _sorveglia('--prova')
    caso_in_carico.refresh_from_db()
    assert caso_in_carico.stato == StatoRichiesta.PRESA_IN_CARICO and not mail.outbox
    out = _sorveglia()
    caso_in_carico.refresh_from_db()
    assert caso_in_carico.stato == StatoRichiesta.INVIATA and 'rilasciata' in out
    assert caso_in_carico.audit.filter(azione='RILASCIATA').exists()
    assert InvioEmail.objects.filter(tipo=TipoInvio.RILASCIO, destinatario='ref@x.it').count() == 1
    # Nello stesso giro il caso appena rilasciato non riceve anche il sollecito.
    assert not InvioEmail.objects.filter(tipo=TipoInvio.SOLLECITO).exists()




# ── Rilascio e integrazioni (bug trovato all'audit TC3-00, 5/12/2026) ───────
# Il caso preso in carico che aspetta i file del collega non e' «fermo»: se
# tornasse INVIATA, `apre_al_caricamento` diventerebbe falso, il collega non
# potrebbe piu' caricare e l'integrazione resterebbe aperta per sempre.

def test_rilascio_risparmia_il_caso_con_integrazione_aperta(caso_in_carico, mondo, settings):
    settings.CONSULTI_ORE_PRESA_IN_CARICO = 24
    caso_in_carico.chiedi_integrazione('Serve il transmitralico.', mondo.ref.user)
    _indietro(caso_in_carico, 30, 'presa_in_carico_il')
    _sorveglia()
    caso_in_carico.refresh_from_db()
    assert caso_in_carico.stato == StatoRichiesta.PRESA_IN_CARICO
    assert caso_in_carico.apre_al_caricamento
    assert not caso_in_carico.audit.filter(azione='RILASCIATA').exists()
    assert not InvioEmail.objects.filter(tipo=TipoInvio.RILASCIO).exists()


def test_rilascio_conta_le_ore_da_quando_l_integrazione_e_arrivata(caso_in_carico, mondo, settings):
    settings.CONSULTI_ORE_PRESA_IN_CARICO = 24
    caso_in_carico.chiedi_integrazione('Serve il transmitralico.', mondo.ref.user)
    _indietro(caso_in_carico, 30, 'presa_in_carico_il')
    caso_in_carico.evadi_integrazioni(mondo.richiedente.user)
    _sorveglia()                                      # i file sono appena arrivati: l'esperto ha 24 h
    caso_in_carico.refresh_from_db()
    assert caso_in_carico.stato == StatoRichiesta.PRESA_IN_CARICO
    with mock.patch('django.utils.timezone.now', return_value=timezone.now() + timedelta(hours=25)):
        _sorveglia()
    caso_in_carico.refresh_from_db()
    assert caso_in_carico.stato == StatoRichiesta.INVIATA


def test_caso_rilasciato_con_integrazione_aperta_accetta_ancora_i_file(caso_in_carico, mondo):
    """TC-2026-0004 su staging (10/12/2026): rilasciato il 30/11, prima del
    fix del 5/12, con l'integrazione aperta. Il collega deve poter caricare
    lo stesso e dire «Ho caricato le integrazioni»."""
    caso_in_carico.chiedi_integrazione('Mancano EPSS in M-mode e i flussi.', mondo.ref.user)
    caso_in_carico.rilascia_presa_in_carico(motivo='Rilascio automatico dopo 24 ore senza referto.')
    caso_in_carico.refresh_from_db()
    assert caso_in_carico.stato == StatoRichiesta.INVIATA
    assert caso_in_carico.apre_al_caricamento
    assert not caso_in_carico.modificabile
    caso_in_carico.evadi_integrazioni(mondo.richiedente.user)
    assert not caso_in_carico.apre_al_caricamento
