"""Le parole seguono il tipo di esame (29-30/11/2026): per ECG e Holter si
referta, per l'eco si da' un consulto. Un posto solo le decide."""

import html

import pytest
from django.core import mail
from django.urls import reverse

from consulti import lessico
from consulti.models import Richiesta, StatoRichiesta
from core.tipi import TipoEsame


@pytest.fixture
def eco_inviata_a_ref(mondo):
    """Un'eco INVIATA dal richiedente del mondo a `ref`, reso referente eco."""
    from django.core.files.uploadedfile import SimpleUploadedFile
    from accounts.models import CompetenzaRefertatore
    from consulti.models import Allegato, CategoriaAllegato, Paziente
    CompetenzaRefertatore.objects.create(refertatore=mondo.ref, tipo_esame=TipoEsame.ECO, referente=True)
    r = Richiesta.objects.create(tipo_esame=TipoEsame.ECO, richiedente=mondo.richiedente, clinica=mondo.clinica,
                                 refertatore=mondo.ref, quesito='Soffio?')
    Paziente.objects.create(richiesta=r, nome='Luna')
    Allegato.da_upload(r, SimpleUploadedFile('referto.pdf', b'%PDF-1.4', 'application/pdf'),
                       CategoriaAllegato.ECO_REFERTO_PDF, mondo.richiedente.user)
    r.invia(mondo.richiedente.user)
    return r


def test_il_lessico_segue_il_tipo():
    assert lessico.per_tipo(TipoEsame.ECO).ruolo == 'consulente'
    assert lessico.per_tipo(TipoEsame.ECG).ruolo == 'refertatore'
    assert lessico.per_tipo(TipoEsame.HOLTER).documento == 'referto'
    assert lessico.per_tipo(None) is lessico.REFERTO
    assert lessico.CONSULTO.Documento == 'Consulto' and lessico.REFERTO.Ruolo == 'Refertatore'
    assert lessico.CONSULTO.natura_pdf and not lessico.REFERTO.natura_pdf


@pytest.mark.django_db
def test_lo_stato_si_legge_col_tipo(mondo):
    eco = Richiesta(tipo_esame=TipoEsame.ECO, richiedente=mondo.richiedente, stato=StatoRichiesta.REFERTATA)
    ecg = Richiesta(tipo_esame=TipoEsame.ECG, richiedente=mondo.richiedente, stato=StatoRichiesta.REFERTATA)
    assert eco.stato_leggibile == 'Consulto emesso' and ecg.stato_leggibile == 'Refertato'
    eco.stato = ecg.stato = StatoRichiesta.NON_REFERTABILE
    assert eco.stato_leggibile == 'Consulto non possibile' and ecg.stato_leggibile == 'Non refertabile'
    eco.stato = StatoRichiesta.INVIATA
    assert eco.stato_leggibile == 'Inviata'          # gli altri stati non cambiano


def test_la_pagina_dell_eco_parla_di_consulto(client, mondo, eco_inviata_a_ref):
    client.force_login(mondo.ref.user)
    eco_inviata_a_ref.prendi_in_carico(mondo.ref, mondo.ref.user)
    pagina = html.unescape(client.get(reverse('referti:refertazione', args=[eco_inviata_a_ref.pk])).content.decode())
    assert 'Consulto cardiologico' in pagina and 'Osservazioni' in pagina and 'Consigli (terapia' in pagina
    assert "Su questo materiale non si puo' dare un consulto" in pagina
    assert "Il caso non e' refertabile" not in pagina


def test_la_pagina_dell_ecg_parla_di_referto(client, mondo, caso_in_carico):
    client.force_login(mondo.ref.user)
    pagina = html.unescape(client.get(reverse('referti:refertazione', args=[caso_in_carico.pk])).content.decode())
    assert '>Referto<' in pagina and 'Conclusioni' in pagina and "Il caso non e' refertabile" in pagina
    assert 'Consulto cardiologico' not in pagina


def test_le_email_e_il_pdf_dell_eco(client, mondo, eco_inviata_a_ref, pdf_finto):
    from referti.models import Referto
    from referti.pdf import html_referto
    eco_inviata_a_ref.prendi_in_carico(mondo.ref, mondo.ref.user)
    referto = Referto.objects.create(richiesta=eco_inviata_a_ref, conclusioni='Ipertrofia concentrica.')
    pdf_html = html.unescape(html_referto(referto))
    assert 'Consulto cardiologico —' in pdf_html
    assert "resta titolare dell'esame e del suo referto" in pdf_html
    # L'email la manda la vista della firma, non il modello.
    mail.outbox.clear()
    client.force_login(mondo.ref.user)
    client.post(reverse('referti:firma', args=[eco_inviata_a_ref.pk]))
    assert 'Consulto pronto' in mail.outbox[-1].subject
    eco_inviata_a_ref.refresh_from_db()
    assert eco_inviata_a_ref.stato_leggibile == 'Consulto emesso'


def test_la_navbar_e_gli_elenchi_dicono_esperto(client, mondo):
    # «I miei casi» (TC3-04, mockup approvato da Andre il 7/12/2026) dice
    # «Consulente», come il passo 2 «Motivo e consulente»; dal redesign
    # (mockup 4, 11/12/2026) lo dice anche l'archivio dei casi chiusi.
    client.force_login(mondo.richiedente.user)
    pagina = html.unescape(client.get(reverse('consulti:mie_richieste')).content.decode())
    assert '<th>Consulente</th>' in pagina and 'Refertatore' not in pagina
    archivio = html.unescape(client.get(reverse('consulti:mie_richieste') + '?chiusi=1').content.decode())
    assert '<th>Consulente</th>' in archivio and 'Refertatore' not in archivio
