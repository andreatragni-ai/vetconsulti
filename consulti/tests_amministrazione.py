"""TC3-10, amministrazione (Andre 7/12/2026): lo sconto alla persona, il
consulente «Nessuna preferenza» che paga il listino e lo affida la Gestione,
la linguetta «Iscritti»."""

import csv
import html
import io
from decimal import Decimal

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accounts.models import CompetenzaRefertatore
from consulti.models import Allegato, CategoriaAllegato, Paziente, Richiesta, StatoRichiesta
from core.tipi import TipoEsame
from listino.prezzi import ORIGINE_LISTINO, ORIGINE_REFERTATORE, prezzo_effettivo
from registro.esporta import scrivi_csv
from registro.models import Prestazione
from registro.servizi import registra_prestazione


def _t(risposta):
    return html.unescape(risposta.content.decode())


def _sconta(richiedente, quanto, motivo):
    richiedente.sconto_percentuale = Decimal(quanto)
    richiedente.sconto_motivo = motivo
    richiedente.save()


def _bozza(mondo, **campi):
    r = Richiesta.objects.create(tipo_esame=TipoEsame.ECG, richiedente=mondo.richiedente, clinica=mondo.clinica,
                                 quesito='Aritmia?', **campi)
    Paziente.objects.create(richiesta=r, nome='Fido')
    Allegato.da_upload(r, SimpleUploadedFile('ecg.pdf', b'%PDF-1.4 tracciato', 'application/pdf'),
                       CategoriaAllegato.ECG_PDF, mondo.richiedente.user)
    return r


@pytest.fixture
def senza_preferenza(client, mondo, settings):
    """Un ECG inviato dal collega, dall'interfaccia, con «Nessuna preferenza»."""
    settings.EMAIL_GESTORE = 'gestore@x.it'
    r = _bozza(mondo, senza_preferenza=True)
    client.force_login(mondo.richiedente.user)
    assert client.post(reverse('consulti:invia', args=[r.pk])).status_code == 302
    client.logout()
    r.refresh_from_db()
    return r


# ── Lo sconto ────────────────────────────────────────────────────────────────

def test_lo_sconto_si_toglie_dall_imponibile_prima_dell_iva(mondo):
    p = prezzo_effettivo(TipoEsame.ECG, sconto=Decimal('20'))
    assert p.imponibile_pieno == Decimal('40.00') and p.imponibile == Decimal('32.00')
    assert p.totale == Decimal('39.04') and p.scontato and p.sconto_percentuale == Decimal('20.00')
    assert not prezzo_effettivo(TipoEsame.ECG).scontato


def test_il_passo_2_mostra_i_prezzi_gia_scontati(client, mondo):
    _sconta(mondo.richiedente, 25, 'studente')
    client.force_login(mondo.richiedente.user)
    client.post(reverse('consulti:nuova'), {'tipo_esame': 'ECG', 'nome': 'Fido', 'specie': 'CANE', 'sesso': 'M'})
    pagina = _t(client.get(reverse('consulti:nuova_esame')))
    assert 'sconto del' in pagina and '25%' in pagina and 'studente' in pagina
    assert 'Nessuna preferenza' in pagina
    assert '€ 36,60' in pagina or '€ 36.60' in pagina          # 40 - 25% = 30 + IVA 22%


def test_la_prestazione_copia_lo_sconto_e_il_motivo(caso_in_carico, mondo):
    _sconta(mondo.richiedente, 10, 'osservatorio')
    p = registra_prestazione(caso_in_carico)
    assert p.imponibile == Decimal('36.00') and p.sconto_percentuale == Decimal('10.00')
    assert p.sconto_motivo == 'osservatorio'
    # Cambiarlo dopo non tocca la prestazione gia' registrata.
    _sconta(mondo.richiedente, 0, '')
    p.refresh_from_db()
    assert p.sconto_percentuale == Decimal('10.00')


def test_senza_sconto_la_prestazione_non_ha_motivo(caso_in_carico, mondo):
    p = registra_prestazione(caso_in_carico)
    assert p.sconto_percentuale == 0 and p.sconto_motivo == '' and p.imponibile == Decimal('40.00')


def test_il_csv_dice_sconto_e_motivo(caso_in_carico, mondo):
    _sconta(mondo.richiedente, 10, 'osservatorio')
    registra_prestazione(caso_in_carico)
    file = io.StringIO()
    scrivi_csv(Prestazione.objects.all(), file)
    righe = list(csv.DictReader(io.StringIO(file.getvalue()), delimiter=';'))
    assert righe[0]['sconto_percentuale'] == '10.00' and righe[0]['sconto_motivo'] == 'osservatorio'


# ── Nessuna preferenza ───────────────────────────────────────────────────────

def test_il_passo_2_accetta_nessuna_preferenza(client, mondo):
    client.force_login(mondo.richiedente.user)
    client.post(reverse('consulti:nuova'), {'tipo_esame': 'ECG', 'nome': 'Fido', 'specie': 'CANE', 'sesso': 'M'})
    risposta = client.post(reverse('consulti:nuova_esame'),
                           {'refertatore': 'nessuna', 'quesito': 'Cosa ne pensi?', 'azione': 'avanti'})
    assert risposta.status_code == 302
    r = Richiesta.objects.get()
    assert r.senza_preferenza and r.refertatore is None


def test_senza_scelta_ne_nessuna_preferenza_il_passo_2_si_ferma(client, mondo):
    client.force_login(mondo.richiedente.user)
    client.post(reverse('consulti:nuova'), {'tipo_esame': 'ECG', 'nome': 'Fido', 'specie': 'CANE', 'sesso': 'M'})
    risposta = client.post(reverse('consulti:nuova_esame'), {'quesito': 'x', 'azione': 'avanti'})
    assert risposta.status_code == 200 and not Richiesta.objects.exists()


def test_inviato_senza_preferenza_avvisa_il_gestore_e_aspetta(senza_preferenza, mondo):
    r = senza_preferenza
    assert r.stato == StatoRichiesta.INVIATA and r.da_assegnare and r.stato_leggibile == 'Da assegnare'
    email = [m for m in mail.outbox if m.to == ['gestore@x.it']]
    assert len(email) == 1 and 'Caso da assegnare' in email[0].subject and r.codice in email[0].subject
    assert 'Fido' not in email[0].body and 'Aritmia' not in email[0].body          # TC3-07
    # Nessun consulente avvisato: non ce n'e' ancora uno.
    assert not [m for m in mail.outbox if m.to in (['ref@x.it'], ['ref2@x.it'])]


def test_il_cruscotto_lo_mette_in_da_assegnare_e_lo_si_affida(client, senza_preferenza, mondo):
    r = senza_preferenza
    client.force_login(mondo.staff)
    pagina = _t(client.get(reverse('gestione:cruscotto')))
    assert 'Da assegnare' in pagina and pagina.count(f'href="{reverse("gestione:caso", args=[r.pk])}"') == 1   # non anche altrove
    mail.outbox.clear()
    risposta = client.post(reverse('gestione:sposta', args=[r.pk]),
                           {'refertatore': mondo.ref.pk, 'torna': 'cruscotto'})
    assert risposta.status_code == 302 and risposta.url == reverse('gestione:cruscotto')
    r.refresh_from_db()
    assert r.refertatore == mondo.ref and r.stato == StatoRichiesta.INVIATA and not r.da_assegnare
    destinatari = {m.to[0] for m in mail.outbox}
    assert destinatari == {'ref@x.it', 'vet@x.it'}
    al_collega = next(m for m in mail.outbox if m.to == ['vet@x.it'])
    assert 'affidato' in al_collega.subject
    assert r.audit.filter(azione='SPOSTATA_DA_GESTIONE').exists()


def test_nessuna_preferenza_paga_il_listino_anche_col_consulente_che_costa_di_piu(client, senza_preferenza,
                                                                                   mondo):
    CompetenzaRefertatore.objects.filter(refertatore=mondo.ref).update(prezzo_personalizzato=Decimal('100.00'))
    assert prezzo_effettivo(TipoEsame.ECG, refertatore=mondo.ref).origine == ORIGINE_REFERTATORE
    r = senza_preferenza
    r.sposta_da_gestione(mondo.ref, 'prova', mondo.staff)
    r.prendi_in_carico(mondo.ref, mondo.ref.user)
    p = registra_prestazione(r)
    assert p.imponibile == Decimal('40.00') and p.origine_prezzo == ORIGINE_LISTINO
    assert p.refertatore == mondo.ref


def test_un_caso_normale_non_e_da_assegnare(caso_inviato):
    assert not caso_inviato.da_assegnare and caso_inviato.stato_leggibile == 'Inviata'


# ── Iscritti ─────────────────────────────────────────────────────────────────

def test_iscritti_solo_per_la_gestione(client, mondo):
    client.force_login(mondo.richiedente.user)
    assert client.get(reverse('gestione:iscritti')).status_code == 404
    client.force_login(mondo.staff)
    pagina = _t(client.get(reverse('gestione:iscritti')))
    assert 'Iscritti' in pagina and 'vet@x.it' in pagina


def test_lo_sconto_si_salva_dagli_iscritti_e_vuole_il_motivo(client, mondo):
    client.force_login(mondo.staff)
    url = reverse('gestione:iscritto_sconto', args=[mondo.richiedente.pk])
    p = f's{mondo.richiedente.pk}-'
    risposta = client.post(url, {p + 'sconto_percentuale': '20', p + 'sconto_motivo': ' '}, follow=True)
    assert 'Scrivi il motivo' in _t(risposta)
    mondo.richiedente.refresh_from_db()
    assert mondo.richiedente.sconto_percentuale == 0

    client.post(url, {p + 'sconto_percentuale': '20', p + 'sconto_motivo': 'studente'})
    mondo.richiedente.refresh_from_db()
    assert mondo.richiedente.sconto_percentuale == Decimal('20') and mondo.richiedente.sconto_motivo == 'studente'

    # Sconto a zero: il motivo se ne va con lui.
    client.post(url, {p + 'sconto_percentuale': '0', p + 'sconto_motivo': 'studente'})
    mondo.richiedente.refresh_from_db()
    assert mondo.richiedente.sconto_percentuale == 0 and mondo.richiedente.sconto_motivo == ''


def test_lo_sconto_oltre_100_e_rifiutato(client, mondo):
    client.force_login(mondo.staff)
    p = f's{mondo.richiedente.pk}-'
    client.post(reverse('gestione:iscritto_sconto', args=[mondo.richiedente.pk]),
                {p + 'sconto_percentuale': '150', p + 'sconto_motivo': 'troppo'})
    mondo.richiedente.refresh_from_db()
    assert mondo.richiedente.sconto_percentuale == 0


def test_la_dicitura_del_pagamento_e_la_richiesta_del_consulto(client, mondo):
    """Andre 7/12/2026: finche' il modello economico non e' deciso, non si
    promette «si paga solo a risposta firmata»."""
    client.force_login(mondo.richiedente.user)
    client.post(reverse('consulti:nuova'), {'tipo_esame': 'ECG', 'nome': 'Fido', 'specie': 'CANE', 'sesso': 'M'})
    pagina = _t(client.get(reverse('consulti:nuova_esame')))
    assert 'si paga la richiesta del consulto' in pagina and 'risposta firmata' not in pagina


def test_il_riepilogo_senza_preferenza_non_dice_invia_a_puntini(client, mondo):
    """Il pulsante diceva «Invia a ...»: con «Nessuna preferenza» dice «Invia»
    e spiega che il caso lo affida la Gestione."""
    r = _bozza(mondo, senza_preferenza=True)
    client.force_login(mondo.richiedente.user)
    pagina = _t(client.get(reverse('consulti:passo_riepilogo', args=[r.pk])))
    assert 'Invia a ...' not in pagina and 'affidiamo noi il caso' in pagina
