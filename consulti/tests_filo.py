"""Il filo del caso (SPEC_teleconsulto_v3, TC3-06, mockup approvato da Andre il
7/12/2026): messaggi tra collega e consulente, integrazioni come messaggi
speciali, fatti del caso in grigio; si scrive anche dopo la chiusura; una
email per messaggio, senza il testo; «Nuovi» e «N messaggi nuovi».
Fixture in conftest.py: mondo, caso_inviato, caso_in_carico."""

import html

import pytest
from django.core import mail
from django.urls import reverse

from consulti import filo
from consulti.models import Commento, Paziente, Richiesta, StatoRichiesta
from core.tipi import TipoEsame
from notifiche.models import InvioEmail, TipoInvio


def _t(risposta):
    return html.unescape(risposta.content.decode())


def _scrivi(client, richiesta, testo, **extra):
    return client.post(reverse('consulti:scrivi_messaggio', args=[richiesta.pk]), {'testo': testo, **extra})


@pytest.fixture
def collega(client, mondo):
    client.force_login(mondo.richiedente.user)
    return client


@pytest.fixture
def consulente(mondo):
    from django.test import Client
    c = Client()
    c.force_login(mondo.ref.user)
    return c


def _pagina_collega(client, r):
    return _t(client.get(reverse('consulti:dettaglio', args=[r.pk])))


def _pagina_consulente(client, r):
    return _t(client.get(reverse('referti:refertazione', args=[r.pk])))


# ── Scrivere e leggere ───────────────────────────────────────────────────────

def test_collega_e_consulente_si_scrivono(collega, consulente, mondo, caso_in_carico):
    mail.outbox.clear()
    risposta = _scrivi(consulente, caso_in_carico, 'Il gatto era sedato?')
    assert risposta.url == reverse('referti:refertazione', args=[caso_in_carico.pk]) + '#messaggi'
    pagina = _pagina_collega(collega, caso_in_carico)
    assert '<div class="nonletti">Nuovi</div>' in pagina
    assert 'Anna Test</span>Il gatto era sedato?' in pagina
    risposta = _scrivi(collega, caso_in_carico, 'No, sveglio.')
    assert risposta.url == reverse('consulti:dettaglio', args=[caso_in_carico.pk]) + '#messaggi'
    pagina = _pagina_consulente(consulente, caso_in_carico)
    assert 'Mario Rossi</span>No, sveglio.' in pagina and 'Tu</span>Il gatto era sedato?' in pagina
    assert Commento.objects.count() == 2
    # I fatti del caso stanno nel filo, l'audit dice solo che c'e' un messaggio.
    assert 'Hai preso in carico il caso' in pagina
    assert caso_in_carico.audit.filter(azione='MESSAGGIO').count() == 2
    assert 'sedato' not in str(list(caso_in_carico.audit.values_list('dettaglio', flat=True)))


def test_una_email_per_messaggio_senza_il_testo(collega, consulente, mondo, caso_in_carico):
    mail.outbox.clear()
    _scrivi(collega, caso_in_carico, 'Prima domanda riservata')
    _scrivi(collega, caso_in_carico, 'Seconda domanda riservata')
    assert len(mail.outbox) == 2
    m = mail.outbox[0]
    assert m.to == [mondo.ref.user.email] and m.subject == f'[VetWay Consulti] Nuovo messaggio: caso {caso_in_carico.codice}'
    assert 'riservata' not in m.body and 'Mario Rossi ti ha scritto' in m.body
    assert reverse('referti:refertazione', args=[caso_in_carico.pk]) in m.body
    _scrivi(consulente, caso_in_carico, 'Risposta')
    assert mail.outbox[-1].to == [mondo.richiedente.user.email]
    assert reverse('consulti:dettaglio', args=[caso_in_carico.pk]) in mail.outbox[-1].body
    assert InvioEmail.objects.filter(tipo=TipoInvio.MESSAGGIO).count() == 3


def test_si_scrive_anche_dopo_la_chiusura(collega, mondo, caso_in_carico):
    caso_in_carico.segna_non_refertabile('Tracciato illeggibile.', mondo.ref.user)
    _scrivi(collega, caso_in_carico, 'Posso rifarlo domani?')
    assert Commento.objects.filter(richiesta=caso_in_carico).exists()
    assert 'name="testo" id="testo-messaggio"' in _pagina_collega(collega, caso_in_carico)


def test_niente_messaggi_su_annullati_vuoti_e_di_estranei(client, collega, mondo, caso_inviato):
    _scrivi(collega, caso_inviato, '   ')
    assert not Commento.objects.exists()
    client.force_login(mondo.ref2.user)       # un altro consulente
    assert _scrivi(client, caso_inviato, 'x').status_code == 404
    client.force_login(mondo.staff)           # lo staff legge e basta
    assert _scrivi(client, caso_inviato, 'x').status_code == 404
    assert 'id="testo-messaggio"' not in _pagina_collega(client, caso_inviato)
    caso_inviato.annulla(mondo.richiedente.user)
    _scrivi(collega, caso_inviato, 'Ci sei?')
    assert not Commento.objects.exists()


# ── Integrazione come messaggio speciale ─────────────────────────────────────

def test_la_spunta_integrazione_apre_il_caricamento(collega, consulente, mondo, caso_in_carico):
    mail.outbox.clear()
    pagina = _pagina_consulente(consulente, caso_in_carico)
    assert 'name="integrazione" value="si"' in pagina and 'Chiedi integrazioni al collega' not in pagina
    _scrivi(consulente, caso_in_carico, 'Manca la derivazione II lunga.', integrazione='si')
    assert not Commento.objects.exists()
    integrazione = caso_in_carico.integrazione_aperta()
    assert integrazione.testo == 'Manca la derivazione II lunga.'
    assert 'Servono integrazioni' in mail.outbox[-1].subject
    pagina = _pagina_collega(collega, caso_in_carico)
    assert 'Integrazione richiesta · Anna Test' in pagina
    assert f'href="{reverse("consulti:passo_carica", args=[caso_in_carico.pk])}"' in pagina
    caso_in_carico.evadi_integrazioni(mondo.richiedente.user)
    pagina = _pagina_collega(collega, caso_in_carico)
    assert 'File caricati il' in pagina and 'Carica i file' not in pagina


def test_la_spunta_c_e_solo_a_caso_preso_in_carico(consulente, caso_inviato):
    assert 'name="integrazione"' not in _pagina_consulente(consulente, caso_inviato)


# ── Messaggi nuovi negli elenchi ─────────────────────────────────────────────

def test_messaggi_nuovi_negli_elenchi_finche_non_apri(collega, consulente, mondo, caso_in_carico):
    _scrivi(consulente, caso_in_carico, 'Uno')
    _scrivi(consulente, caso_in_carico, 'Due')
    assert '2 messaggi nuovi' in _t(collega.get(reverse('consulti:mie_richieste')))
    _pagina_collega(collega, caso_in_carico)
    assert 'messaggi nuovi' not in _t(collega.get(reverse('consulti:mie_richieste')))
    _scrivi(collega, caso_in_carico, 'Tre')
    assert '1 messaggio nuovo' in _t(consulente.get(reverse('consulti:casi_ricevuti')))
    _pagina_consulente(consulente, caso_in_carico)
    assert 'messaggio nuovo' not in _t(consulente.get(reverse('consulti:casi_ricevuti')))


# ── Il filo: ordine e caricamenti raggruppati ────────────────────────────────

def test_tanti_file_di_fila_sono_una_riga(mondo, db):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from consulti.models import Allegato, CategoriaAllegato
    r = Richiesta.objects.create(tipo_esame=TipoEsame.ECG, richiedente=mondo.richiedente, clinica=mondo.clinica,
                                 refertatore=mondo.ref)
    Paziente.objects.create(richiesta=r, nome='Fido')
    for i in range(3):
        Allegato.da_upload(r, SimpleUploadedFile(f'f{i}.pdf', b'%PDF-1.4', 'application/pdf'),
                           CategoriaAllegato.ECG_PDF, mondo.richiedente.user)
    r.invia(mondo.richiedente.user)
    voci = filo.costruisci(r, mondo.ref.user)
    testi = [v['testo'] for v in voci]
    assert 'ha caricato 3 file' in testi and not any('f1.pdf' in t for t in testi)
    assert [v['quando'] for v in voci] == sorted(v['quando'] for v in voci)
    # Chi guarda i propri fatti legge «Hai ...».
    mie = [v['testo'] for v in filo.costruisci(r, mondo.richiedente.user) if v['tipo'] == 'evento']
    assert 'Hai caricato 3 file' in mie and any(t.startswith('Hai inviato il caso') for t in mie)
    assert r.stato == StatoRichiesta.INVIATA
