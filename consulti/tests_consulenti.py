"""Schede dei consulenti e disponibilita' (SPEC_teleconsulto_v3, TC3-09,
scelte e mockup approvati da Andre il 7/12/2026):

- tempo di risposta solo calcolato (mediana degli ultimi 90 giorni, da 5
  consulti), 48 ore per tutti come scadenza;
- interruttore «Disponibile» + assenza programmata dal/al: comincia da sola,
  non finisce da sola (promemoria il giorno dopo);
- 24 ore senza presa in carico: una email al gestore.
Fixture in conftest.py: mondo, caso_inviato, caso_in_carico."""

import html
from datetime import date, timedelta
from io import StringIO

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from consulti import tempi
from consulti.models import Paziente, Richiesta, StatoRichiesta
from core.tipi import TipoEsame
from notifiche.models import InvioEmail, TipoInvio


def _t(risposta):
    return html.unescape(risposta.content.decode())


def _sorveglia():
    out = StringIO()
    call_command('sorveglia_consulti', stdout=out)
    return out.getvalue()


def _chiuso(mondo, ore, giorni_fa=1, stato=StatoRichiesta.REFERTATA, ref=None):
    """Un caso chiuso `giorni_fa` giorni fa, `ore` ore dopo l'invio."""
    chiusa = timezone.now() - timedelta(days=giorni_fa)
    r = Richiesta.objects.create(tipo_esame=TipoEsame.ECG, richiedente=mondo.richiedente, clinica=mondo.clinica,
                                 refertatore=ref or mondo.ref, stato=stato,
                                 inviata_il=chiusa - timedelta(hours=ore), chiusa_il=chiusa)
    Paziente.objects.create(richiesta=r, nome='Fido')
    return r


# ── Tempo di risposta calcolato ──────────────────────────────────────────────

def test_a_parole():
    assert tempi.a_parole(0.4) == 'meno di un\'ora'
    assert tempi.a_parole(1.2) == '1 ora'
    assert tempi.a_parole(9.4) == '9 ore'
    assert tempi.a_parole(35) == '35 ore'
    assert tempi.a_parole(36) == '1 giorno e mezzo'
    assert tempi.a_parole(48) == '2 giorni'
    assert tempi.a_parole(61) == '2 giorni e mezzo'


@pytest.mark.django_db
def test_mediana_degli_ultimi_90_giorni_da_5_casi(mondo):
    for ore in (2, 5, 9, 12):
        _chiuso(mondo, ore)
    assert tempi.tempi_tipici([mondo.ref]) == {}                     # 4 casi: ancora «nuovo»
    _chiuso(mondo, 200)                                              # un caso lunghissimo non sposta la mediana
    assert tempi.tempi_tipici([mondo.ref]) == {mondo.ref.pk: {'ore': 9, 'casi': 5}}
    # Non contano: i vecchi, i declinati, quelli ancora aperti.
    _chiuso(mondo, 1, giorni_fa=91)
    _chiuso(mondo, 1, stato=StatoRichiesta.DECLINATA)
    assert tempi.tempi_tipici([mondo.ref])[mondo.ref.pk]['casi'] == 5
    # Il «non refertabile» e' una risposta e conta.
    _chiuso(mondo, 1, stato=StatoRichiesta.NON_REFERTABILE)
    assert tempi.tempi_tipici([mondo.ref])[mondo.ref.pk]['casi'] == 6


@pytest.mark.django_db
def test_la_scheda_mostra_il_tempo_calcolato(client, mondo, settings):
    settings.CONSULTI_TEMPO_MINIMO_CASI = 2
    from consulti import percorso
    riga = next(e for e in percorso.esperti_con_prezzo(TipoEsame.ECG) if e['refertatore'] == mondo.ref)
    assert riga['tempo'] is None
    _chiuso(mondo, 8)
    _chiuso(mondo, 10)
    riga = next(e for e in percorso.esperti_con_prezzo(TipoEsame.ECG) if e['refertatore'] == mondo.ref)
    assert riga['tempo'] == '9 ore' and riga['tempo_casi'] == 2


@pytest.mark.django_db
def test_il_profilo_non_chiede_piu_le_ore_ne_le_date(client, mondo):
    client.force_login(mondo.ref.user)
    pagina = _t(client.get(reverse('accounts:profilo_refertatore')))
    assert 'tempo_risposta_ore' not in pagina and 'Risposta (ore)' not in pagina
    assert 'name="p-assente_dal"' not in pagina
    assert 'id="interruttore-disponibile"' in pagina and 'Programma un\'assenza' in pagina


@pytest.mark.django_db
def test_il_profilo_del_consulente_ha_l_aspetto_del_redesign(client, mondo):
    # Mockup 7 dell'11/12/2026: colonna del profilo, una riga per competenza
    # con «Referente» e il prezzo (vuoto = listino), un solo «Salva profilo».
    client.force_login(mondo.ref.user)
    pagina = _t(client.get(reverse('accounts:profilo_refertatore')))
    assert '<div class="pagina-stretta pagina-profilo">' in pagina
    assert pagina.count('<div class="competenza">') == 3 and 'placeholder="listino"' in pagina
    assert pagina.count('Salva profilo') == 1 and 'class="salva-profilo"' in pagina
    assert 'tbl-risultati' not in pagina


# ── Disponibile e assenza programmata ────────────────────────────────────────

@pytest.mark.django_db
def test_assenza_comincia_da_sola_e_non_finisce_da_sola(mondo):
    ref, oggi = mondo.ref, date.today()
    ref.programma_assenza(oggi + timedelta(days=2), oggi + timedelta(days=5))
    assert ref.disponibile_oggi                                       # futura: per ora disponibile
    ref.programma_assenza(oggi - timedelta(days=1), oggi + timedelta(days=5))
    assert not ref.disponibile_oggi and ref.rientro == oggi + timedelta(days=6)
    ref.programma_assenza(oggi - timedelta(days=9), oggi + timedelta(days=0))
    assert not ref.disponibile_oggi and not ref.rientro_mancato
    # Finita ieri: resta non disponibile, senza «rientra il» passato.
    ref.assente_al = oggi - timedelta(days=1)
    ref.save()
    assert not ref.disponibile_oggi and ref.rientro is None and ref.rientro_mancato
    ref.riattiva()
    ref.refresh_from_db()
    assert ref.disponibile_oggi and ref.assente_dal is None and ref.assente_al is None


@pytest.mark.django_db
def test_riattivare_non_cancella_un_assenza_futura(mondo):
    ref, oggi = mondo.ref, date.today()
    ref.programma_assenza(oggi + timedelta(days=10), oggi + timedelta(days=20))
    ref.spegni()
    assert not ref.disponibile_oggi
    ref.riattiva()
    ref.refresh_from_db()
    assert ref.disponibile_oggi and ref.assente_dal == oggi + timedelta(days=10)


@pytest.mark.django_db
def test_interruttore_e_assenza_da_casi_ricevuti(client, mondo):
    client.force_login(mondo.ref.user)
    url = reverse('accounts:disponibilita')
    ricevuti = reverse('consulti:casi_ricevuti')
    pagina = _t(client.get(ricevuti))
    assert 'id="interruttore-disponibile"' in pagina and 'name="azione" value="spegni"' in pagina
    risposta = client.post(url, {'azione': 'spegni', 'torna': ricevuti})
    assert risposta.url == ricevuti + '#disponibilita'
    mondo.ref.refresh_from_db()
    assert mondo.ref.non_disponibile
    assert 'Non disponibile' in _t(client.get(ricevuti))
    client.post(url, {'azione': 'accendi', 'torna': ricevuti})
    mondo.ref.refresh_from_db()
    assert mondo.ref.disponibile_oggi
    # Assenza: «al» prima di «dal» o gia' passato si rifiuta.
    oggi = date.today()
    client.post(url, {'azione': 'assenza', 'dal': str(oggi + timedelta(days=5)), 'al': str(oggi + timedelta(days=2))})
    mondo.ref.refresh_from_db()
    assert mondo.ref.assente_al is None
    client.post(url, {'azione': 'assenza', 'dal': '', 'al': str(oggi - timedelta(days=2))})
    mondo.ref.refresh_from_db()
    assert mondo.ref.assente_al is None
    client.post(url, {'azione': 'assenza', 'dal': str(oggi + timedelta(days=1)), 'al': str(oggi + timedelta(days=3))})
    mondo.ref.refresh_from_db()
    assert mondo.ref.assente_al == oggi + timedelta(days=3)
    client.post(url, {'azione': 'togli_assenza'})
    mondo.ref.refresh_from_db()
    assert mondo.ref.assente_dal is None and mondo.ref.assente_al is None


@pytest.mark.django_db
def test_disponibilita_solo_per_i_consulenti_e_niente_redirect_fuori(client, mondo):
    client.force_login(mondo.richiedente.user)
    assert client.post(reverse('accounts:disponibilita'), {'azione': 'spegni'}).status_code == 404
    client.force_login(mondo.ref.user)
    risposta = client.post(reverse('accounts:disponibilita'), {'azione': 'spegni', 'torna': 'https://altro.it/'})
    assert risposta.url.startswith(reverse('consulti:casi_ricevuti'))


@pytest.mark.django_db
def test_chi_non_e_disponibile_si_vede_ma_non_si_sceglie(mondo):
    from consulti import percorso
    mondo.ref.spegni()
    riga = next(e for e in percorso.esperti_con_prezzo(TipoEsame.ECG) if e['refertatore'] == mondo.ref)
    assert not riga['sceglibile'] and riga['rientro'] is None


@pytest.mark.django_db
def test_avviso_di_assenza_finita_in_casi_ricevuti(client, mondo):
    mondo.ref.assente_dal = date.today() - timedelta(days=10)
    mondo.ref.assente_al = date.today() - timedelta(days=1)
    mondo.ref.save()
    client.force_login(mondo.ref.user)
    pagina = _t(client.get(reverse('consulti:casi_ricevuti')))
    assert 'La tua assenza e\' finita' in pagina and 'sei ancora <strong>Non disponibile</strong>' in pagina


# ── Il cron: avviso al gestore e promemoria di rientro ───────────────────────

@pytest.mark.django_db
def test_avviso_al_gestore_dopo_24_ore_una_volta(caso_inviato, mondo, settings):
    settings.EMAIL_GESTORE = 'gestore@x.it'
    Richiesta.objects.filter(pk=caso_inviato.pk).update(inviata_il=timezone.now() - timedelta(hours=23))
    _sorveglia()
    assert not InvioEmail.objects.filter(tipo=TipoInvio.CASO_FERMO).exists()
    Richiesta.objects.filter(pk=caso_inviato.pk).update(inviata_il=timezone.now() - timedelta(hours=25))
    out = _sorveglia()
    assert 'gestore avvisato' in out
    m = next(m for m in mail.outbox if m.to == ['gestore@x.it'])
    assert m.subject == f'[VetWay Consulti] Caso fermo da 24 ore: {caso_inviato.codice}'
    assert reverse('gestione:caso', args=[caso_inviato.pk]) in m.body and 'Fido' not in m.body
    _sorveglia()
    assert InvioEmail.objects.filter(tipo=TipoInvio.CASO_FERMO).count() == 1
    # Non si vede nel filo di chi ha chiesto, si' nella storia per lo staff.
    from consulti import filo
    assert not any('gestore' in v['testo'] for v in filo.costruisci(caso_inviato, mondo.richiedente.user))


@pytest.mark.django_db
def test_niente_avviso_al_gestore_se_preso_in_carico(caso_in_carico):
    Richiesta.objects.filter(pk=caso_in_carico.pk).update(inviata_il=timezone.now() - timedelta(hours=30))
    _sorveglia()
    assert not InvioEmail.objects.filter(tipo=TipoInvio.CASO_FERMO).exists()


@pytest.mark.django_db
def test_il_cruscotto_mostra_i_casi_fermi(client, caso_inviato, mondo):
    client.force_login(mondo.staff)
    assert 'Nessuno li ha presi in carico' not in _t(client.get(reverse('gestione:cruscotto')))
    Richiesta.objects.filter(pk=caso_inviato.pk).update(inviata_il=timezone.now() - timedelta(hours=25))
    pagina = _t(client.get(reverse('gestione:cruscotto')))
    assert 'Nessuno li ha presi in carico</h2><span class="conta numero">1</span>' in pagina


@pytest.mark.django_db
def test_promemoria_di_rientro_una_volta(mondo):
    mondo.ref.assente_dal = date.today() - timedelta(days=5)
    mondo.ref.assente_al = date.today()
    mondo.ref.save()
    _sorveglia()
    assert not InvioEmail.objects.filter(tipo=TipoInvio.RIENTRO).exists()        # ancora assente oggi
    mondo.ref.assente_al = date.today() - timedelta(days=1)
    mondo.ref.save()
    _sorveglia()
    _sorveglia()
    invii = InvioEmail.objects.filter(tipo=TipoInvio.RIENTRO)
    assert invii.count() == 1 and invii.get().destinatario == mondo.ref.user.email
    m = next(m for m in mail.outbox if 'Riattiva' in m.subject)
    assert reverse('consulti:casi_ricevuti') in m.body
    mondo.ref.refresh_from_db()
    assert not mondo.ref.disponibile_oggi                                          # il cron non riattiva
