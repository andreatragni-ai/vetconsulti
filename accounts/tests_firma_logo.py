"""Firma e logo dell'esperto (Andre, 12/12/2026).

La firma caricata si vedeva come «Attualmente: firme/...», un link a /media/
che il portale non serve mai (404). Ora ha l'anteprima dalla consegna
protetta, come la foto; il logo e' un campo nuovo, facoltativo, che va in
testa al PDF dei referti di ECG e Holter. Tutti e due si riducono da soli e
il file sostituito non resta sul disco.
"""

import io
import os

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from accounts.models import Refertatore

pytestmark = pytest.mark.django_db


def _png(lato_x=2400, lato_y=800, nome='firma.png'):
    b = io.BytesIO()
    Image.new('RGBA', (lato_x, lato_y), (0, 0, 0, 0)).save(b, 'PNG')
    return SimpleUploadedFile(nome, b.getvalue(), 'image/png')


def _con_immagini(ref):
    ref.firma = _png()
    ref.logo = _png(3000, 3000, 'logo.png')
    ref.save()
    return Refertatore.objects.get(pk=ref.pk)


def test_firma_e_logo_si_riducono_e_restano_trasparenti(mondo):
    ref = _con_immagini(mondo.ref)
    firma, logo = Image.open(ref.firma.path), Image.open(ref.logo.path)
    assert firma.size == (1200, 400) and firma.mode == 'RGBA'
    assert max(logo.size) == 450 and ref.logo.name.endswith('.png')


def test_il_file_sostituito_o_tolto_non_resta_sul_disco(mondo):
    ref = _con_immagini(mondo.ref)
    prima = ref.firma.path
    ref.firma = _png(600, 200, 'nuova.png')
    ref.save()
    assert not os.path.exists(prima) and os.path.exists(ref.firma.path)
    logo = ref.logo.path
    ref.logo = None
    ref.save()
    assert not os.path.exists(logo)


def test_anteprima_protetta_al_posto_del_link_a_media(client, mondo):
    ref = _con_immagini(mondo.ref)
    client.force_login(mondo.staff)
    pagina = client.get(reverse('gestione:refertatore', args=[ref.pk])).content.decode()
    assert '/media/' not in pagina and 'Attualmente' not in pagina
    for campo, togli in (('firma', 'Togli la firma'), ('logo', 'Togli il logo')):
        url = reverse('immagine_refertatore', args=[ref.pk, campo])
        assert f'<img src="{url}?v=' in pagina and togli in pagina
    client.force_login(ref.user)
    pagina = client.get(reverse('accounts:profilo_refertatore')).content.decode()
    assert '/media/' not in pagina and 'Togli la firma' in pagina and 'Logo per il referto' in pagina


def test_firma_e_logo_li_apre_solo_l_esperto_e_lo_staff(client, mondo):
    ref = _con_immagini(mondo.ref)
    url = reverse('immagine_refertatore', args=[ref.pk, 'firma'])
    for utente, atteso in ((ref.user, 200), (mondo.staff, 200), (mondo.ref2.user, 404),
                           (mondo.richiedente.user, 404), (mondo.estraneo, 404)):
        client.force_login(utente)
        assert client.get(url).status_code == atteso, utente
    client.force_login(mondo.staff)
    assert client.get(reverse('immagine_refertatore', args=[ref.pk, 'logo'])).status_code == 200
    assert client.get(reverse('immagine_refertatore', args=[ref.pk, 'user'])).status_code == 404
    assert client.get(reverse('immagine_refertatore', args=[mondo.ref2.pk, 'firma'])).status_code == 404   # non ce l'ha
    # La foto resta al suo indirizzo, per tutti gli autenticati.
    assert reverse('foto_refertatore', args=[ref.pk]).endswith('/foto/')


def test_il_logo_va_in_testa_al_referto_ecg_non_al_consulto_eco(mondo, caso_in_carico):
    from core.tipi import TipoEsame
    from consulti.models import Richiesta
    from referti.models import Referto
    from referti.pdf import html_referto
    ref = _con_immagini(mondo.ref)
    caso = Richiesta.objects.get(pk=caso_in_carico.pk)
    referto, _ = Referto.objects.get_or_create(richiesta=caso, defaults={'conclusioni': 'ok'})
    html = html_referto(referto)
    testata = html[html.index('<div class="testata">'):html.index('<h2>Paziente</h2>')]
    assert 'alt="logo"' in testata and ref.logo.name.split('/')[-1] in testata and 'file://' in testata
    Richiesta.objects.filter(pk=caso.pk).update(tipo_esame=TipoEsame.ECO)
    html = html_referto(Referto.objects.get(pk=referto.pk))
    assert 'alt="logo"' not in html and 'class="parti"' in html
