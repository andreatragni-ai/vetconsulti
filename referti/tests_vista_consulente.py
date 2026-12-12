"""La pagina e l'elenco del consulente (SPEC_teleconsulto_v3, TC3-08, mockup
e scelte di Andre del 7/12/2026): «Casi ricevuti» con urgenti in cima e poi
per data, stati Nuovo / In lavorazione / Integrazione richiesta; la pagina
del caso a tre colonne (dati, visore, consulto e messaggi); i campi del
consulto eco si chiamano Osservazioni / Conclusioni / Consigli.
Fixture in conftest.py: mondo, caso_inviato, caso_in_carico."""

import html
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from consulti.models import Allegato, CategoriaAllegato, Paziente, Richiesta
from core.tipi import TipoEsame


def _t(risposta):
    return html.unescape(risposta.content.decode())


@pytest.fixture
def consulente(client, mondo):
    client.force_login(mondo.ref.user)
    return client


def _inviato(mondo, nome, urgenza=False, ore_fa=0):
    r = Richiesta.objects.create(tipo_esame=TipoEsame.ECG, richiedente=mondo.richiedente, clinica=mondo.clinica,
                                 refertatore=mondo.ref, quesito='Aritmia?', urgenza=urgenza)
    Paziente.objects.create(richiesta=r, nome=nome)
    Allegato.da_upload(r, SimpleUploadedFile('ecg.pdf', b'%PDF-1.4 x', 'application/pdf'), CategoriaAllegato.ECG_PDF)
    r.invia(mondo.richiedente.user)
    Richiesta.objects.filter(pk=r.pk).update(inviata_il=r.inviata_il - timedelta(hours=ore_fa))
    r.refresh_from_db()
    return r


def _elenco(client):
    return _t(client.get(reverse('consulti:casi_ricevuti')))


def test_urgenti_in_cima_poi_dal_piu_vecchio_senza_gruppo_da_decidere(consulente, mondo):
    in_lavoro = _inviato(mondo, 'Vecchio', ore_fa=10)
    in_lavoro.prendi_in_carico(mondo.ref, mondo.ref.user)
    _inviato(mondo, 'Nuovissimo', ore_fa=1)
    _inviato(mondo, 'Urgente', urgenza=True, ore_fa=0)
    elenco = _elenco(consulente).split('Da lavorare')[1]
    # Prima il caso nuovo veniva sopra quello in lavorazione: ora conta la data.
    assert elenco.index('Urgente') < elenco.index('Vecchio') < elenco.index('Nuovissimo')
    assert '2 nuovi' in _elenco(consulente) and 'da decidere' not in _elenco(consulente)


def test_gli_stati_del_consulente(consulente, mondo, caso_in_carico):
    nuovo = _inviato(mondo, 'Pallina')
    elenco = _elenco(consulente)
    assert '>Nuovo</span>' in elenco and '>In lavorazione</span>' in elenco
    caso_in_carico.chiedi_integrazione('Manca la II lunga.', mondo.ref.user)
    elenco = _elenco(consulente)
    assert '>Integrazione richiesta</span>' in elenco and '>In lavorazione</span>' not in elenco
    pagina = _t(consulente.get(reverse('referti:refertazione', args=[caso_in_carico.pk])))
    assert 'pill-stato--attesa">Integrazione richiesta</span>' in pagina
    pagina = _t(consulente.get(reverse('referti:refertazione', args=[nuovo.pk])))
    assert 'pill-stato--corso">Nuovo</span>' in pagina


def test_la_pagina_ha_tre_colonne_dati_visore_consulto(consulente, caso_in_carico):
    pagina = _t(consulente.get(reverse('referti:refertazione', args=[caso_in_carico.pk])))
    visore = pagina.index('col-xl-6 order-1 order-xl-2')
    consulto = pagina.index('col-xl-4 order-2 order-xl-3')
    dati = pagina.index('col-xl-2 order-3 order-xl-1 colonna-dati')
    assert visore < consulto < dati
    # Il consulto e i messaggi a destra, il paziente e il quesito a sinistra.
    assert consulto < pagina.index('id="messaggi"') < dati < pagina.index('Paziente e quesito')


def test_la_refertazione_ha_l_aspetto_del_redesign(consulente, mondo, caso_in_carico):
    # Mockup 6 dell'11/12/2026: pagina larga, quesito in evidenza prima degli
    # altri dati, editor con la barra della firma, declino fra le righe che
    # si aprono.
    pagina = _t(consulente.get(reverse('referti:refertazione', args=[caso_in_carico.pk])))
    assert '<div class="pagina-stretta pagina-referta">' in pagina
    assert 'class="torna-indietro"' in pagina and 'class="meta-referta"' in pagina
    assert pagina.index('class="dato-quesito"') < pagina.index('class="griglia-dati"')
    assert 'class="ovic-card scheda-editor"' in pagina and 'referto-barra' in pagina
    assert '<details class="azioni-secondarie pericolo">' in pagina
    nuovo = _inviato(mondo, 'Pallina')
    pagina = _t(consulente.get(reverse('referti:refertazione', args=[nuovo.pk])))
    assert 'class="btn-nuova btn-decisione"' in pagina


def test_campi_del_consulto_eco(client, mondo):
    from consulti import lessico
    assert lessico.per_tipo(TipoEsame.ECO).caselle == (
        'Osservazioni', 'Conclusioni', 'Consigli (terapia, ulteriori indagini)')
    # Il PDF lo hanno tutti (12/12/2026); cambia la testata: solo l'eco mette le due parti alla pari.
    assert lessico.per_tipo(TipoEsame.ECG).con_pdf and lessico.per_tipo(TipoEsame.ECO).con_pdf
    assert lessico.per_tipo(TipoEsame.ECO).due_parti and not lessico.per_tipo(TipoEsame.HOLTER).due_parti
