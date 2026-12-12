"""«I miei casi», la pagina del collega (SPEC_teleconsulto_v3, TC3-04, mockup
approvato da Andre il 7/12/2026): in alto «Nuovo caso»; «In attesa» con le
integrazioni richieste in cima («+ Carica») e le bozze in fondo («Riprendi»);
«Refertati di recente» (CONSULTI_RECENTI_GIORNI) con «Nuovo» sulle risposte
non ancora aperte; «Tutti i casi chiusi» con declinati e annullati.
Fixture in conftest.py: mondo, caso_inviato, caso_in_carico, pdf_finto."""

import html
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from consulti.models import Allegato, CategoriaAllegato, Paziente, Richiesta
from core.tipi import TipoEsame
from referti.models import Referto


def _t(risposta):
    return html.unescape(risposta.content.decode())


def _dash(client, **extra):
    return _t(client.get(reverse('consulti:mie_richieste'), extra))


@pytest.fixture
def loggato(client, mondo):
    client.force_login(mondo.richiedente.user)
    return client


def _caso(mondo, nome, inviato=True):
    r = Richiesta.objects.create(tipo_esame=TipoEsame.ECG, richiedente=mondo.richiedente, clinica=mondo.clinica,
                                 refertatore=mondo.ref, quesito='Aritmia?')
    Paziente.objects.create(richiesta=r, nome=nome)
    if inviato:
        Allegato.da_upload(r, SimpleUploadedFile('ecg.pdf', b'%PDF-1.4 x', 'application/pdf'),
                           CategoriaAllegato.ECG_PDF)
        r.invia(mondo.richiedente.user)
    return r


def _refertato(mondo, nome):
    r = _caso(mondo, nome)
    r.prendi_in_carico(mondo.ref, mondo.ref.user)
    referto = Referto.objects.create(richiesta=r, conclusioni='Ritmo sinusale.')
    referto.firma(mondo.ref.user)
    r.refresh_from_db()
    return r


def _sezione(pagina, titolo):
    """Il pezzo di pagina dal titolo della sezione alla fine della sua tabella."""
    return pagina.split(f'<h2>{titolo}</h2>')[1].split('</table>')[0]


# ── Testata e menu ───────────────────────────────────────────────────────────

def test_in_alto_nuovo_caso_e_il_menu_dice_i_miei_casi(loggato):
    pagina = _dash(loggato)
    assert '<h1>Casi della clinica</h1>' in pagina      # chi lavora in una clinica (12/12/2026)
    assert f'btn-principale" href="{reverse("consulti:nuova")}"' in pagina
    assert 'I miei casi' in pagina.split('<nav')[1] and 'Nuovo caso' in pagina.split('<nav')[1]
    assert 'Le mie richieste' not in pagina and 'Nuova richiesta' not in pagina
    assert 'Nessun caso in attesa.' in pagina and 'Nessuna risposta negli ultimi 30 giorni.' in pagina


# ── In attesa ────────────────────────────────────────────────────────────────

def test_in_attesa_integrazione_in_cima_e_bozza_in_fondo(loggato, mondo):
    bozza = _caso(mondo, 'Rocky', inviato=False)
    inviato = _caso(mondo, 'Pallina')
    integrazione = _caso(mondo, 'Birba')
    integrazione.prendi_in_carico(mondo.ref, mondo.ref.user)
    integrazione.chiedi_integrazione('Manca la derivazione II lunga.', mondo.ref.user)
    pagina = _sezione(_dash(loggato), 'In attesa')
    assert pagina.index('Birba') < pagina.index('Pallina') < pagina.index('Rocky')
    assert 'Integrazione richiesta' in pagina and '«Manca la derivazione II lunga.»' in pagina
    assert f'href="{reverse("consulti:passo_carica", args=[integrazione.pk])}"' in pagina
    assert f'href="{reverse("consulti:dettaglio", args=[bozza.pk])}">Riprendi<' in pagina
    entro = timezone.localtime(inviato.inviata_il + timedelta(hours=48))   # 48 per tutti (TC3-09)
    assert f'risposta attesa entro il {entro:%d/%m} alle {entro:%H:%M}' in pagina


def test_integrazione_evasa_torna_presa_in_carico(loggato, mondo, caso_in_carico):
    caso_in_carico.chiedi_integrazione('Serve altro.', mondo.ref.user)
    caso_in_carico.evadi_integrazioni(mondo.richiedente.user)
    pagina = _sezione(_dash(loggato), 'In attesa')
    assert 'Integrazione richiesta' not in pagina and 'Presa in carico' in pagina
    assert 'in lavorazione dal' in pagina


# ── Refertati di recente e «Nuovo» ───────────────────────────────────────────

def test_nuovo_finche_non_apri_il_caso(loggato, mondo, pdf_finto):
    r = _refertato(mondo, 'Luna')
    recenti = _sezione(_dash(loggato), 'Refertati di recente')
    assert 'Luna' in recenti and 'badge-nuovo' in recenti and 'Refertato' in recenti
    assert 'In attesa' not in recenti
    loggato.get(reverse('consulti:dettaglio', args=[r.pk]))
    assert 'badge-nuovo' not in _sezione(_dash(loggato), 'Refertati di recente')


def test_lo_staff_che_guarda_non_toglie_nuovo(client, loggato, mondo, pdf_finto):
    r = _refertato(mondo, 'Luna')
    client.force_login(mondo.staff)
    client.get(reverse('consulti:dettaglio', args=[r.pk]))
    r.refresh_from_db()
    assert r.risposta_letta_il is None and r.risposta_da_leggere


def test_la_rettifica_rimette_nuovo(loggato, mondo, pdf_finto):
    r = _refertato(mondo, 'Luna')
    loggato.get(reverse('consulti:dettaglio', args=[r.pk]))
    referto = r.referto
    referto.conclusioni, referto.motivo_rettifica = 'Ritmo sinusale. BAV I grado.', 'PR lungo.'
    referto.save()
    referto.rettifica(mondo.ref.user)
    recenti = _sezione(_dash(loggato), 'Refertati di recente')
    assert 'badge-nuovo' in recenti and 'rettificato' in recenti


def test_anche_il_chiuso_senza_risposta_e_nei_recenti(loggato, mondo, caso_in_carico):
    caso_in_carico.segna_non_refertabile('Tracciato illeggibile.', mondo.ref.user)
    recenti = _sezione(_dash(loggato), 'Refertati di recente')
    assert 'Fido' in recenti and 'badge-nuovo' in recenti


def test_vecchi_declinati_e_annullati_stanno_in_tutti_i_casi_chiusi(loggato, mondo, pdf_finto, settings):
    vecchio = _refertato(mondo, 'Vecchio')
    Richiesta.objects.filter(pk=vecchio.pk).update(chiusa_il=timezone.now() - timedelta(days=31))
    _caso(mondo, 'Declinato').declina('Non riesco.', mondo.ref.user)
    _caso(mondo, 'Annullato').annulla(mondo.richiedente.user)
    pagina = _dash(loggato)
    recenti = _sezione(pagina, 'Refertati di recente')
    assert 'Vecchio' not in recenti and 'Declinato' not in recenti and 'Annullato' not in pagina.split('Refertati di recente')[1]
    assert 'Tutti i casi chiusi' in pagina
    archivio = _dash(loggato, chiusi='1')
    assert all(n in archivio for n in ('Vecchio', 'Declinato', 'Annullato'))
    settings.CONSULTI_RECENTI_GIORNI = 60
    assert 'Vecchio' in _sezione(_dash(loggato), 'Refertati di recente')


def test_lo_staff_vede_i_casi_di_tutti(client, mondo, caso_inviato):
    client.force_login(mondo.staff)
    assert 'Fido' in _sezione(_dash(client), 'In attesa')


def test_casi_chiusi_e_profilo_hanno_l_aspetto_del_redesign(loggato, mondo):
    """Mockup 4 (11/12/2026): casi chiusi con lo stesso elenco di «I miei
    casi» e «← I miei casi» per tornare; profilo a riquadri in colonna, con
    i campi in griglia e «Salva» nel piede di ogni riquadro."""
    chiusi = loggato.get(reverse('consulti:mie_richieste') + '?chiusi=1').content.decode()
    assert '<h1>Casi chiusi</h1>' in chiusi and '<table class="tbl-casi">' in chiusi
    assert 'class="torna-indietro" href="' + reverse('consulti:mie_richieste') in chiusi
    profilo = loggato.get(reverse('accounts:profilo_richiedente')).content.decode()
    assert '<div class="pagina-stretta pagina-profilo">' in profilo
    assert profilo.count('<div class="griglia-campi">') >= 2
    for quale in ('richiedente', 'fatturazione'):
        assert f'name="salva" value="{quale}"' in profilo


def test_il_consulto_firmato_ha_un_riquadro_per_sezione_e_le_conclusioni_in_evidenza(client, mondo):
    """Scelta C del mockup tc3_consulto_sezioni (11/12/2026)."""
    r = _refertato(mondo, 'Sezioni')
    client.force_login(mondo.richiedente.user)
    pagina = client.get(reverse('consulti:dettaglio', args=[r.pk])).content.decode()
    assert pagina.count('class="sezione-consulto"') == 2 and pagina.count('class="sezione-consulto chiave"') == 1
    chiave = pagina.split('sezione-consulto chiave')[1].split('sezione-consulto"')[0]
    assert 'Ritmo sinusale.' in chiave
