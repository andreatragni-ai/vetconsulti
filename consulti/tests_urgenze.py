"""Urgenza solo segnale (SPEC_teleconsulto_v3, TC3-02, decisione di Andre del
7/12/2026): la spunta «Urgente» mette il caso in cima alla lista del
consulente e lo segnala nelle pagine e nelle email. Niente supplemento,
niente 4 ore, nessun consulente escluso (prima del 7/12 un urgente andava
solo a chi accettava le urgenze, con risposta entro 4 ore e un supplemento).
Fixture in conftest.py: mondo, caso_inviato."""

import html
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from consulti import percorso, regole
from consulti.models import Allegato, CategoriaAllegato, Paziente, Richiesta, StatoRichiesta
from core.tipi import TipoEsame


def _t(risposta):
    return html.unescape(risposta.content.decode())


@pytest.fixture
def loggato(client, mondo):
    client.force_login(mondo.richiedente.user)
    return client


@pytest.fixture
def supplemento_a_listino(db):
    """Un supplemento urgenza rimasto nel listino (lo staging lo ha): non deve
    piu' entrare nel prezzo."""
    from listino.models import Supplemento, TipoSupplemento
    return Supplemento.objects.create(codice='URGENZA', descrizione='Risposta entro 4 ore',
                                      tipo=TipoSupplemento.URGENZA, importo=Decimal('25.00'),
                                      valido_dal=date(2026, 1, 1))


def _bozza_ecg(mondo, refertatore, urgenza=True):
    r = Richiesta.objects.create(tipo_esame=TipoEsame.ECG, richiedente=mondo.richiedente, clinica=mondo.clinica,
                                 refertatore=refertatore, urgenza=urgenza, quesito='Aritmia?')
    Paziente.objects.create(richiesta=r, nome='Fulmine')
    Allegato.da_upload(r, SimpleUploadedFile('ecg.pdf', b'%PDF-1.4 x', 'application/pdf'), CategoriaAllegato.ECG_PDF)
    return r


@pytest.fixture
def urgente_inviato(mondo):
    """Un ECG urgente inviato a `ref`, che dichiara 24 ore."""
    r = _bozza_ecg(mondo, mondo.ref)
    r.invia(mondo.richiedente.user)
    return r


# ── Passo 2: una spunta e basta ──────────────────────────────────────────────

def test_al_passo_2_urgente_e_una_spunta_e_non_cambia_le_schede(loggato, mondo, supplemento_a_listino):
    loggato.post(reverse('consulti:nuova'), {'tipo_esame': 'ECG', 'nome': 'Fido', 'specie': 'CANE', 'sesso': 'M'})
    pagina = _t(loggato.get(reverse('consulti:nuova_esame')))
    assert 'type="checkbox" name="urgenza"' in pagina and 'role="switch"' not in pagina
    assert 'il caso va in cima alla lista del consulente' in pagina
    assert 'Non accetta urgenze' not in pagina and 'supplemento urgenza' not in pagina
    assert 'entro 4 ore' not in pagina
    # Nessun consulente spento: tutti e due i referenti ECG si scelgono.
    for ref in (mondo.ref, mondo.ref2):
        assert f'id="esperto-{ref.pk}" value="{ref.pk}" required' in pagina


def test_un_urgente_va_a_qualunque_consulente(loggato, mondo):
    loggato.post(reverse('consulti:nuova'), {'tipo_esame': 'ECG', 'nome': 'Fido', 'specie': 'CANE', 'sesso': 'M'})
    risposta = loggato.post(reverse('consulti:nuova_esame'), {
        'refertatore': mondo.ref2.pk, 'quesito': 'x', 'azione': 'avanti', 'urgenza': 'on'})
    assert risposta.status_code == 302
    r = Richiesta.objects.get()
    assert r.urgenza and r.refertatore == mondo.ref2
    assert percorso.passo_2_completo(r)


# ── Prezzo e tempi: l'urgenza non li cambia ──────────────────────────────────

def test_niente_supplemento_ne_nel_riepilogo_ne_nella_prestazione(loggato, mondo, supplemento_a_listino):
    from registro.servizi import registra_prestazione
    r = _bozza_ecg(mondo, mondo.ref)
    normale = _bozza_ecg(mondo, mondo.ref, urgenza=False)
    pagina = _t(loggato.get(reverse('consulti:passo_riepilogo', args=[r.pk])))
    assert 'urgenza €' not in pagina and 'in cima alla lista del consulente' in pagina
    assert registra_prestazione(r).totale == registra_prestazione(normale).totale


def test_scadenza_48_ore_anche_se_urgente(urgente_inviato):
    """48 ore per tutti (TC3-09), l'urgenza non le cambia (TC3-02)."""
    assert regole.ore_risposta(urgente_inviato) == 48
    assert regole.scadenza(urgente_inviato) == urgente_inviato.inviata_il + timedelta(hours=48)


def test_riassegnare_un_urgente_a_chiunque_referti(mondo, urgente_inviato):
    urgente_inviato.declina('Non riesco.')
    assert regole.perche_non_puoi_riassegnare(urgente_inviato, mondo.ref2) is None
    urgente_inviato.riassegna(mondo.ref2)
    assert urgente_inviato.stato == StatoRichiesta.INVIATA and urgente_inviato.refertatore == mondo.ref2


# ── Il segnale: in cima alla lista, nelle pagine e nelle email ───────────────

def test_l_urgente_sta_in_cima_ai_casi_ricevuti(client, mondo, caso_inviato):
    urgente = _bozza_ecg(mondo, mondo.ref)
    urgente.invia(mondo.richiedente.user)          # inviato dopo, ma sta sopra
    client.force_login(mondo.ref.user)
    elenco = _t(client.get(reverse('consulti:casi_ricevuti')))
    assert elenco.index(urgente.codice) < elenco.index(caso_inviato.codice)
    assert '<span class="ore">48 h (urgente)</span>' in elenco
    # Redesign (mockup 5, 11/12/2026): filetto rosso sull'urgente, blu sul
    # nuovo non urgente; «Decidi» e' il pulsante pieno dei casi nuovi.
    assert '<table class="tbl-casi tbl-ricevuti">' in elenco
    assert 'class="riga-cliccabile riga-urgente"' in elenco and 'class="riga-cliccabile riga-nuova"' in elenco
    assert 'class="btn-secondario btn-azione"' in elenco and '>Decidi</a>' in elenco


def test_pagine_del_caso_dicono_urgente_senza_4_ore(client, mondo, urgente_inviato):
    client.force_login(mondo.ref.user)
    pagina = _t(client.get(reverse('referti:refertazione', args=[urgente_inviato.pk])))
    assert 'urgente</strong> · risposta attesa 48 h' in pagina and ' 4 h' not in pagina
    assert 'class="segnale-urgenza pieno"' in pagina
    client.force_login(mondo.richiedente.user)
    entro = timezone.localtime(urgente_inviato.inviata_il + timedelta(hours=48))
    pagina = _t(client.get(reverse('consulti:dettaglio', args=[urgente_inviato.pk])))
    assert f'Risposta attesa entro il {entro:%d/%m} alle {entro:%H:%M} (segnato come urgente).' in pagina


def test_email_caso_arrivato_urgente(urgente_inviato):
    from notifiche.servizi import avvisa_caso_arrivato
    mail.outbox.clear()
    avvisa_caso_arrivato(urgente_inviato)
    assert 'URGENTE' in mail.outbox[0].subject
    assert 'segnato come urgente' in mail.outbox[0].body and '(48 ore)' in mail.outbox[0].body


def test_il_profilo_del_consulente_non_chiede_piu_le_urgenze(client, mondo):
    client.force_login(mondo.ref.user)
    pagina = _t(client.get(reverse('accounts:profilo_refertatore')))
    assert 'Accetta urgenze' not in pagina and '4 ore' not in pagina
