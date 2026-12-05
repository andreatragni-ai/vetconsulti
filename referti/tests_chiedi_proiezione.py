"""
«+ Chiedi un'altra proiezione»: il consulente chiede delle righe con
l'integrazione (eco/righe.py: chiedi), il collega le ritrova nel passo 3 e
il consulente ritrova i file al loro posto nel visore.
"""

import html
import re

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accounts.models import CompetenzaRefertatore
from consulti.models import Allegato, CategoriaAllegato, Paziente, Richiesta, TransizioneNonValida
from core.tipi import TipoEsame
from eco.models import Finestra, ProiezioneCaricata, ProiezioneCatalogo, RigaAggiunta, TipoMedia

MP4 = b'\x00\x00\x00\x18ftypmp42 finto filmato'


def _t(risposta):
    return html.unescape(risposta.content.decode())


@pytest.fixture
def cat(db):
    crea = ProiezioneCatalogo.objects.create
    return {
        'ap4': crea(codice='AP4', nome='Apicale 4 camere', finestra=Finestra.PARASTERNALE_SINISTRA,
                    tipo_media=TipoMedia.CLIP, obbligatoria=True, ordine=1),
        'lax': crea(codice='LAX', nome='Asse lungo 4 camere', finestra=Finestra.PARASTERNALE_DESTRA,
                    tipo_media=TipoMedia.CLIP, obbligatoria=True, ordine=2),
        'ap5': crea(codice='AP5', nome='Apicale 5 camere color', finestra=Finestra.PARASTERNALE_SINISTRA,
                    tipo_media=TipoMedia.CLIP, ordine=3),
        'lib1': crea(codice='LIB1', nome='Filmato libero 1', tipo_media=TipoMedia.CLIP, libera=True, ordine=0),
        'lib2': crea(codice='LIB2', nome='Filmato libero 2', tipo_media=TipoMedia.CLIP, libera=True, ordine=1),
    }


@pytest.fixture
def eco(mondo, cat):
    """Un'eco INVIATA a `ref` con il file della sola Apicale 4 camere."""
    CompetenzaRefertatore.objects.create(refertatore=mondo.ref, tipo_esame=TipoEsame.ECO, referente=True)
    r = Richiesta.objects.create(tipo_esame=TipoEsame.ECO, richiedente=mondo.richiedente, clinica=mondo.clinica,
                                 refertatore=mondo.ref, quesito='Soffio?')
    Paziente.objects.create(richiesta=r, nome='Luna', specie='GATTO')
    a = Allegato.da_upload(r, SimpleUploadedFile('ap4.mp4', MP4, 'video/mp4'), CategoriaAllegato.ECO_CLIP)
    ProiezioneCaricata.objects.create(richiesta=r, proiezione=cat['ap4'], allegato=a)
    r.stato, r.inviata_il = 'INVIATA', r.creata_il
    r.save()
    return r


def _pagina(client, mondo, r):
    client.force_login(mondo.ref.user)
    return _t(client.get(reverse('referti:refertazione', args=[r.pk])))


def test_il_consulente_vede_il_piu_e_le_voci_che_mancano(client, mondo, eco, cat):
    pagina = _pagina(client, mondo, eco)
    assert 'data-chiedi-proiezione="prendi-con-riserva"' in pagina and 'chiedi_proiezione.js' in pagina
    scelta = pagina[pagina.index('data-scelta-proiezioni'):]
    # Una di base rimasta vuota si chiede; quella con il file no; i liberi passano da «Altro».
    assert f'name="proiezione" value="{cat["lax"].pk}"' in scelta
    assert f'name="proiezione" value="{cat["ap5"].pk}"' in scelta
    assert f'value="{cat["ap4"].pk}"' not in scelta and f'value="{cat["lib1"].pk}"' not in scelta
    assert 'name="altro"' in scelta


def test_riserva_con_le_sole_proiezioni(client, mondo, eco, cat):
    client.force_login(mondo.ref.user)
    r = client.post(reverse('consulti:prendi_in_carico', args=[eco.pk]),
                    {'riserva': 'si', 'testo': '', 'proiezione': [cat['ap5'].pk], 'altro': ['vena cava caudale']})
    assert r.status_code == 302
    eco.refresh_from_db()
    assert eco.stato == 'PRESA_IN_CARICO' and eco.con_riserva
    integrazione = eco.integrazione_aperta()
    assert integrazione.testo == 'Proiezioni da aggiungere: Apicale 5 camere color; Altro: vena cava caudale.'
    assert integrazione.note == ''
    righe = {r.proiezione_id: r for r in integrazione.righe.all()}
    assert set(righe) == {cat['ap5'].pk, cat['lib1'].pk} and righe[cat['lib1'].pk].testo == 'vena cava caudale'
    assert righe[cat['ap5'].pk].aggiunta_da == mondo.ref.user
    # La mail resta generica: niente nomi di proiezioni.
    assert len(mail.outbox) == 1 and 'Apicale' not in mail.outbox[0].body and 'cava' not in mail.outbox[0].body


def test_in_lavorazione_le_righe_chieste_aspettano_nel_visore(client, mondo, eco, cat):
    eco.prendi_in_carico(mondo.ref, mondo.ref.user)
    eco.chiedi_integrazione('In decubito sinistro, se riesci.', mondo.ref.user,
                            proiezioni=[cat['lax'].pk], altri=['cava'])
    assert eco.integrazione_aperta().note == 'In decubito sinistro, se riesci.'
    pagina = _pagina(client, mondo, eco)
    elenco = pagina[pagina.index('class="visore-elenco"'):pagina.index('visore-didascalia')]
    assert elenco.count('Chiesta · in attesa del collega') == 2
    assert elenco.index('Parasternale destra') < elenco.index('Asse lungo 4 camere') < elenco.index('Altro: cava')
    assert 'data-chiedi-proiezione="chiedi-integrazioni"' in pagina
    scelta = pagina[pagina.index('data-scelta-proiezioni'):]
    assert f'value="{cat["lax"].pk}"' not in scelta  # gia' chiesta, non si richiede


def test_il_collega_ritrova_le_righe_nel_passo_3_e_le_riempie(client, mondo, eco, cat):
    eco.prendi_in_carico(mondo.ref, mondo.ref.user)
    eco.chiedi_integrazione('', mondo.ref.user, proiezioni=[cat['ap5'].pk], altri=['vena cava caudale'])
    client.force_login(mondo.richiedente.user)
    url = reverse('consulti:passo_carica', args=[eco.pk])
    pagina = _t(client.get(url))
    assert 'Chieste dal consulente' in pagina and pagina.count('Chiesta dal consulente') == 2
    assert f'<a href="#proiezione_{cat["ap5"].pk}">Apicale 5 camere color</a>' in pagina
    assert f'<a href="#proiezione_{cat["lib1"].pk}">Altro: vena cava caudale</a>' in pagina
    assert 'Togli la riga' not in pagina
    # Non si tolgono.
    r = client.post(reverse('consulti:riga_togli', args=[eco.pk]), {'proiezione': cat['ap5'].pk}, follow=True)
    assert 'l\'ha chiesta il consulente' in _t(r) and eco.righe_aggiunte.count() == 2
    # Si riempiono: «Altro» senza riscrivere la nota.
    for p in (cat['ap5'], cat['lib1']):
        r = client.post(reverse('consulti:carica_allegato', args=[eco.pk]),
                        {'slot': 'proiezione', 'proiezione': p.pk,
                         'file': SimpleUploadedFile(f'{p.codice}.mp4', MP4, 'video/mp4')},
                        HTTP_ACCEPT='application/json')
        assert r.status_code == 200, r.content
    assert eco.proiezioni.get(proiezione=cat['lib1']).nota == 'vena cava caudale'
    # Il consulente ritrova i file al loro posto, non piu' «in attesa».
    pagina = _pagina(client, mondo, eco)
    elenco = pagina[pagina.index('class="visore-elenco"'):pagina.index('visore-didascalia')]
    assert 'in attesa del collega' not in elenco
    assert re.findall(r'<span class="nome">([^<]+)</span>', elenco) == [
        'Apicale 4 camere', 'Apicale 5 camere color', 'Altro: vena cava caudale']


def test_senza_note_ne_proiezioni_non_parte(client, mondo, eco, cat):
    eco.prendi_in_carico(mondo.ref, mondo.ref.user)
    client.force_login(mondo.ref.user)
    r = client.post(reverse('consulti:chiedi_integrazione', args=[eco.pk]), {'testo': ''}, follow=True)
    assert 'scegli le proiezioni' in _t(r) and not eco.integrazioni.exists()


def test_troppi_altro_non_lasciano_niente_a_meta(mondo, eco, cat):
    eco.prendi_in_carico(mondo.ref, mondo.ref.user)
    with pytest.raises(TransizioneNonValida, match='Troppe righe'):
        eco.chiedi_integrazione('', mondo.ref.user, proiezioni=[cat['ap5'].pk], altri=['a', 'b', 'c'])
    assert not eco.integrazioni.exists() and not RigaAggiunta.objects.exists()


def test_una_riga_gia_aggiunta_dal_collega_passa_all_integrazione(mondo, eco, cat):
    RigaAggiunta.objects.create(richiesta=eco, proiezione=cat['ap5'], aggiunta_da=mondo.richiedente.user)
    eco.prendi_in_carico(mondo.ref, mondo.ref.user)
    integrazione = eco.chiedi_integrazione('', mondo.ref.user, proiezioni=[cat['ap5'].pk])
    riga = eco.righe_aggiunte.get()
    assert riga.integrazione == integrazione and riga.aggiunta_da == mondo.richiedente.user


def test_ecg_non_chiede_righe(caso_in_carico, mondo, cat):
    with pytest.raises(TransizioneNonValida):
        caso_in_carico.chiedi_integrazione('', mondo.ref.user, proiezioni=[cat['ap5'].pk])
    assert not RigaAggiunta.objects.exists()
