import pytest
from django.contrib.auth.models import User

from accounts.models import Clinica, Richiedente
from consulti.models import Allegato, CategoriaAllegato, Richiesta, StatoAllegato
from core.tipi import TipoEsame
from django.core.files.uploadedfile import SimpleUploadedFile
from eco import transcodifica


@pytest.mark.django_db
def test_senza_ffmpeg_non_fallisce(settings):
    settings.FFMPEG_BIN = '/nessun/posto/ffmpeg'
    u = User.objects.create_user('v', 'v@x.it', 'pw')
    c = Clinica.objects.create(denominazione='C')
    r = Richiedente.objects.create(user=u, clinica=c)
    ric = Richiesta.objects.create(tipo_esame=TipoEsame.ECO, richiedente=r, clinica=c)
    a = Allegato.da_upload(ric, SimpleUploadedFile('clip.avi', b'x' * 100, 'video/avi'),
                           CategoriaAllegato.ECO_CLIP, u)
    from unittest import mock
    with mock.patch.object(transcodifica.logger, 'warning') as avviso:
        assert transcodifica.transcodifica(a) is False
    assert 'ffmpeg non trovato' in avviso.call_args[0][0]
    a.refresh_from_db()
    assert a.stato == StatoAllegato.CARICATO


# ── Catalogo: comando carica_catalogo_eco ────────────────────────────────────

@pytest.mark.django_db
def test_carica_catalogo_eco_dal_repo_e_idempotente():
    """Il catalogo di Andre in eco/catalogo/: 27 righe (25 obbligatorie, 2
    filmati liberi), 62 immagini di riferimento collegate. Rilanciato non
    duplica nulla e sostituisce le immagini."""
    import json
    from io import StringIO
    from django.core.management import call_command
    from eco.management.commands.carica_catalogo_eco import CATALOGO_PREDEFINITO
    from eco.models import ImmagineRiferimento, ProiezioneCatalogo

    righe = json.loads(CATALOGO_PREDEFINITO.read_text(encoding='utf-8'))['righe']
    collegamenti = sum(len(r.get('immagini_riferimento') or []) for r in righe)
    ProiezioneCatalogo.objects.create(codice='VECCHIA', nome='Voce della bozza', obbligatoria=True)
    out = StringIO()
    call_command('carica_catalogo_eco', stdout=out)
    assert ProiezioneCatalogo.objects.filter(attiva=True).count() == len(righe) == 31
    # Tre dal 15/11/2026 (erano 25): le altre restano nel catalogo, facoltative.
    assert ProiezioneCatalogo.objects.filter(attiva=True, obbligatoria=True).count() == 3
    assert list(ProiezioneCatalogo.objects.filter(libera=True).values_list('codice', flat=True)) == [
        'LIBERO_1', 'LIBERO_2', 'LIBERO_3', 'LIBERO_4', 'LIBERO_5', 'LIBERO_6']
    # 74 dall'11/09 sera: sottoxifoidea, misura LAD, vasi polmonari in M-mode e
    # polmonare da sinistra hanno avuto le loro immagini (tutte le obbligatorie ne hanno).
    assert ImmagineRiferimento.objects.count() == collegamenti == 73
    assert not ProiezioneCatalogo.objects.filter(
        attiva=True, libera=False, immagini__isnull=True).exists()
    # La voce che nel file non c'e' piu' si disattiva, non si cancella.
    assert not ProiezioneCatalogo.objects.get(codice='VECCHIA').attiva
    assert 'Disattivate' in out.getvalue() and 'VECCHIA' in out.getvalue()
    dx1 = ProiezioneCatalogo.objects.get(codice='DX1_B')
    assert [i.didascalia for i in dx1.immagini.all()] == ['Immagine ecografica', 'Posizione della sonda', 'Schema']
    assert dx1.istruzioni and dx1.deve_essere_visibile and dx1.serve_per
    sub = ProiezioneCatalogo.objects.get(codice='SUB_B')
    assert [i.didascalia for i in sub.immagini.all()] == [
        'Scansione sottoxifoidea', 'Posizione della sonda: dietro lo sterno']
    call_command('carica_catalogo_eco', stdout=StringIO())
    assert ProiezioneCatalogo.objects.count() == 32 and ImmagineRiferimento.objects.count() == 73


@pytest.mark.django_db
def test_carica_catalogo_eco_rifiuta_un_file_sbagliato(tmp_path):
    import json
    from django.core.management import CommandError, call_command
    from eco.models import ProiezioneCatalogo
    file = tmp_path / 'catalogo.json'
    file.write_text(json.dumps({'righe': [
        {'codice': 'A', 'nome': 'A', 'finestra': 'NESSUNA', 'tipo_media': 'CLIP'},
        {'codice': 'B', 'nome': 'B', 'finestra': 'ALTRO', 'tipo_media': 'CLIP', 'libera': True, 'obbligatoria': True},
        {'codice': 'C', 'nome': 'C', 'finestra': 'ALTRO', 'tipo_media': 'CLIP', 'immagini_riferimento': ['no.jpg']},
    ]}))
    with pytest.raises(CommandError) as errore:
        call_command('carica_catalogo_eco', str(file))
    messaggio = str(errore.value)
    assert 'finestra sconosciuta' in messaggio and 'non puo\' essere obbligatorio' in messaggio
    assert 'no.jpg non trovata' in messaggio
    assert not ProiezioneCatalogo.objects.exists()


@pytest.mark.django_db
def test_carica_catalogo_eco_accetta_una_didascalia_esplicita(tmp_path):
    """Una voce puo' essere {"file", "didascalia"}: serve a citare la fonte di
    una figura presa da un articolo. La forma con il solo nome resta valida."""
    import json
    from PIL import Image
    from django.core.management import call_command
    from eco.models import ProiezioneCatalogo
    cartella = tmp_path / 'img'; cartella.mkdir()
    for nome in ('fig_mmode.jpg', 'fig_schema.jpg'):
        Image.new('RGB', (8, 8)).save(cartella / nome)
    file = tmp_path / 'catalogo.json'
    file.write_text(json.dumps({'righe': [{
        'codice': 'PVPA', 'nome': 'Vasi polmonari', 'finestra': 'PARASTERNALE_DESTRA', 'tipo_media': 'STATICA',
        'immagini_riferimento': [{'file': 'fig_mmode.jpg', 'didascalia': 'Birettoni et al., JVC 2016'}, 'fig_schema.jpg'],
    }]}))
    call_command('carica_catalogo_eco', str(file), '--immagini', str(cartella))
    immagini = list(ProiezioneCatalogo.objects.get(codice='PVPA').immagini.order_by('ordine'))
    assert [i.didascalia for i in immagini] == ['Birettoni et al., JVC 2016', 'Schema']


def _righe_catalogo():
    import json
    from eco.management.commands.carica_catalogo_eco import CATALOGO_PREDEFINITO
    with open(CATALOGO_PREDEFINITO, encoding='utf-8') as f:
        return json.load(f)['righe']


def test_i_filmati_del_catalogo_chiedono_da_3_a_4_secondi():
    """Quanto deve durare una clip si dice con le stesse parole ovunque, e le
    parole vengono dai due numeri di settings (5/12/2026: da 3 a 4 secondi,
    niente piu' cicli). Se un giorno i numeri cambiano, questo test fa cadere
    anche il catalogo, che va riscritto: e' il punto, perche' le istruzioni
    le legge chi acquisisce."""
    from django.conf import settings as cfg
    attesa = f'Filmato da {cfg.ECO_CLIP_SECONDI_MIN} a {cfg.ECO_CLIP_SECONDI_MAX} secondi.'
    filmati = [r for r in _righe_catalogo() if r['tipo_media'] == 'CLIP']
    assert len(filmati) == 18  # 12 proiezioni + 6 filmati liberi (le righe «Altro»)
    assert all(r['istruzioni'].startswith(attesa) for r in filmati)
    assert not any('circa' in r['istruzioni'] or 'decina' in r['istruzioni'] for r in _righe_catalogo())
    assert not any('cicli cardiaci interi' in r['istruzioni'] for r in _righe_catalogo())


def test_le_zone_e_il_catalogo_dicono_la_stessa_regola():
    from consulti.regole import frase_durata_clip
    from consulti.views_percorso import TESTI_ZONA
    frase = frase_durata_clip()
    assert frase == 'da 3 a 4 secondi'
    assert frase in TESTI_ZONA['CLIP'][2] and frase in TESTI_ZONA['ENTRAMBI'][2]
    assert not any('circa' in t for testi in TESTI_ZONA.values() for t in testi)


def test_il_catalogo_chiede_tre_filmati(settings):
    """La decisione del 15/11/2026: obbligatori il referto dell'ecografo e
    TRE clip B-mode. Le altre 22 proiezioni restano nel catalogo, ma
    facoltative. Se un giorno si cambia idea, si cambia qui e nel JSON."""
    righe = _righe_catalogo()
    obbligatorie = [r for r in righe if r.get('obbligatoria')]
    assert [r['codice'] for r in obbligatorie] == ['DX1_B', 'DX3_B', 'SX1_B']
    assert all(r['tipo_media'] == 'CLIP' for r in obbligatorie)
    assert len([r for r in righe if not r.get('obbligatoria') and not r.get('libera')]) == 22
    # Nessuna delle tre e' un filmato libero, e l'ordine e' quello dell'esame.
    assert [r['ordine'] for r in obbligatorie] == sorted(r['ordine'] for r in obbligatorie)


# ── Durata e codec: cosa arriva dall'ecografo (17/11/2026) ──────────────────

def test_sonda_senza_ffprobe_non_rompe_niente(settings):
    """Sul Mac di sviluppo ffprobe non c'e': `sonda` torna None e chi la
    chiama tira dritto, come fa gia' la transcodifica."""
    from eco import transcodifica
    settings.FFMPEG_BIN = '/nessun/posto/ffmpeg'
    assert transcodifica.ffprobe_disponibile() is None
    assert transcodifica.sonda('/qualsiasi/file.avi') is None


@pytest.mark.django_db
def test_misura_scrive_durata_e_codec(mondo, tmp_path, monkeypatch):
    """Quello che ffprobe trova finisce sull'allegato: la durata serve
    all'avviso, il codec a sapere cosa mandano gli ecografi (del Mindray
    sappiamo, di Esaote no)."""
    from django.core.files.uploadedfile import SimpleUploadedFile
    from consulti.models import Allegato, CategoriaAllegato, Richiesta
    from core.tipi import TipoEsame
    from eco import transcodifica

    caso = Richiesta.objects.create(tipo_esame=TipoEsame.ECO, richiedente=mondo.richiedente,
                                    clinica=mondo.clinica, refertatore=mondo.ref)
    allegato = Allegato.da_upload(caso, SimpleUploadedFile('c.avi', b'finta', 'video/x-msvideo'),
                                  CategoriaAllegato.ECO_CLIP, mondo.richiedente.user)
    monkeypatch.setattr(transcodifica, 'sonda', lambda percorso: {
        'codec': 'msmpeg4v3', 'durata_s': 7.5, 'larghezza': 1260, 'altezza': 910, 'fps': 30.0})
    assert transcodifica.misura(allegato)['codec'] == 'msmpeg4v3'
    allegato.refresh_from_db()
    assert allegato.codec == 'msmpeg4v3' and float(allegato.durata_s) == 7.5
    # 7,5 s sono piu' del massimo: la pagina lo dice, nessuno blocca niente.
    assert 'Piu\' lunga di 4 secondi' in allegato.avviso_durata
    allegato.durata_s = 3.5
    assert allegato.avviso_durata == ''
    # 1,6 s (quello che il Mindray esporta di serie) e' troppo corto: si avvisa.
    allegato.durata_s = 1.6
    assert 'Piu\' corta di 3 secondi' in allegato.avviso_durata


@pytest.mark.django_db
def test_la_durata_non_riguarda_le_immagini(mondo):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from consulti.models import Allegato, CategoriaAllegato, Richiesta
    from core.tipi import TipoEsame
    caso = Richiesta.objects.create(tipo_esame=TipoEsame.ECO, richiedente=mondo.richiedente,
                                    clinica=mondo.clinica, refertatore=mondo.ref)
    statica = Allegato.da_upload(caso, SimpleUploadedFile('i.png', b'\x89PNG', 'image/png'),
                                 CategoriaAllegato.ECO_STATICA, mondo.richiedente.user)
    statica.durata_s = 99
    assert statica.avviso_durata == ''


@pytest.mark.django_db
def test_la_transcodifica_cancella_l_originale(mondo, monkeypatch):
    """Convertita la clip, l'AVI di partenza non deve restare orfano sul
    disco (17/11/2026: pesava cinque volte l'MP4 e portava il nome del
    cliente stampato nei fotogrammi). Senza ffmpeg sul Mac si finge: il
    comando «scrive» un MP4 finto dove ffmpeg scriverebbe il suo."""
    import subprocess
    from django.core.files.uploadedfile import SimpleUploadedFile
    from consulti.models import Allegato, CategoriaAllegato, Richiesta, StatoAllegato
    from core.tipi import TipoEsame
    from eco import transcodifica

    caso = Richiesta.objects.create(tipo_esame=TipoEsame.ECO, richiedente=mondo.richiedente,
                                    clinica=mondo.clinica, refertatore=mondo.ref)
    allegato = Allegato.da_upload(caso, SimpleUploadedFile('c.avi', b'RIFF finto', 'video/x-msvideo'),
                                  CategoriaAllegato.ECO_CLIP, mondo.richiedente.user)
    originale = allegato.file.name
    deposito = allegato.file.storage
    assert deposito.exists(originale)

    def ffmpeg_finto(comando, **kw):
        with open(comando[-1], 'wb') as f:
            f.write(b'\x00\x00\x00\x18ftypmp42 convertito')
        return subprocess.CompletedProcess(comando, 0)

    monkeypatch.setattr(transcodifica, 'ffmpeg_disponibile', lambda: True)
    monkeypatch.setattr(transcodifica.subprocess, 'run', ffmpeg_finto)
    assert transcodifica.transcodifica(allegato)
    allegato.refresh_from_db()
    assert allegato.stato == StatoAllegato.TRANSCODIFICATO and allegato.file.name.endswith('.mp4')
    assert deposito.exists(allegato.file.name)
    assert not deposito.exists(originale)           # l'AVI non c'e' piu'
    assert caso.audit.filter(azione='ALLEGATO_TRANSCODIFICATO').exists()


@pytest.mark.django_db
def test_se_la_transcodifica_fallisce_l_originale_resta(mondo, monkeypatch):
    import subprocess
    from django.core.files.uploadedfile import SimpleUploadedFile
    from consulti.models import Allegato, CategoriaAllegato, Richiesta, StatoAllegato
    from core.tipi import TipoEsame
    from eco import transcodifica

    caso = Richiesta.objects.create(tipo_esame=TipoEsame.ECO, richiedente=mondo.richiedente,
                                    clinica=mondo.clinica, refertatore=mondo.ref)
    allegato = Allegato.da_upload(caso, SimpleUploadedFile('c.avi', b'RIFF finto', 'video/x-msvideo'),
                                  CategoriaAllegato.ECO_CLIP, mondo.richiedente.user)
    originale = allegato.file.name

    def ffmpeg_rotto(comando, **kw):
        raise subprocess.CalledProcessError(1, comando, stderr=b'Unknown codec')

    monkeypatch.setattr(transcodifica, 'ffmpeg_disponibile', lambda: True)
    monkeypatch.setattr(transcodifica.subprocess, 'run', ffmpeg_rotto)
    assert not transcodifica.transcodifica(allegato)
    allegato.refresh_from_db()
    assert allegato.stato == StatoAllegato.CARICATO and allegato.file.name == originale
    assert allegato.file.storage.exists(originale)
    assert caso.audit.filter(azione='ALLEGATO_NON_CONVERTITO').exists()


# ── La coda di conversione e la fascia (5/12/2026) ──────────────────────────

def _clip_in_coda(mondo, nome='c.avi'):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from consulti.models import Allegato, CategoriaAllegato, Richiesta, StatoAllegato
    from core.tipi import TipoEsame
    caso = Richiesta.objects.create(tipo_esame=TipoEsame.ECO, richiedente=mondo.richiedente,
                                    clinica=mondo.clinica, refertatore=mondo.ref)
    allegato = Allegato.da_upload(caso, SimpleUploadedFile(nome, b'RIFF finto', 'video/x-msvideo'),
                                  CategoriaAllegato.ECO_CLIP, mondo.richiedente.user)
    allegato.stato = StatoAllegato.DA_CONVERTIRE
    allegato.save(update_fields=['stato'])
    return caso, allegato


def _ffmpeg_finto(comandi):
    """Finge ffmpeg: scrive un file dove ffmpeg scriverebbe il suo (MP4 o
    fotogramma JPEG) e ricorda i comandi."""
    import io
    import subprocess
    from PIL import Image

    def esegui(comando, **kw):
        comandi.append(comando)
        destinazione = comando[-1]
        if destinazione.endswith('.jpg'):
            buf = io.BytesIO()
            Image.new('RGB', (40, 30), 'gray').save(buf, 'JPEG')
            dati = buf.getvalue()
        elif destinazione.endswith('.mp4'):
            dati = b'\x00\x00\x00\x18ftypmp42 convertito'
        else:                                   # ffmpeg -i <file>: chiede la durata
            return subprocess.CompletedProcess(comando, 1, b'', b'Duration: 00:00:03.50, start')
        with open(destinazione, 'wb') as f:
            f.write(dati)
        return subprocess.CompletedProcess(comando, 0, b'', b'')
    return esegui


def test_il_filtro_copre_la_fascia_alta(settings):
    settings.ECO_OSCURA_FASCIA_ALTA = 0.1
    assert 'drawbox=x=0:y=0:w=iw:h=ceil(ih*0.1000):color=black:t=fill' in transcodifica.filtro_video()
    settings.ECO_OSCURA_FASCIA_ALTA = 0
    assert 'drawbox' not in transcodifica.filtro_video()


@pytest.mark.django_db
def test_converti_clip_svuota_la_coda_con_fascia_e_miniatura_nuove(mondo, monkeypatch, settings):
    """Il cron converte, copre la fascia e butta la miniatura del browser
    (fatta dall'originale, nome del cliente compreso) per rifarla dal MP4."""
    from io import StringIO
    from django.core.files.base import ContentFile
    from django.core.management import call_command
    from consulti.models import StatoAllegato

    settings.ECO_OSCURA_FASCIA_ALTA = 0.08
    caso, allegato = _clip_in_coda(mondo)
    allegato.anteprima.save('anteprima.jpg', ContentFile(b'miniatura del browser'), save=True)
    vecchia = allegato.anteprima.name
    comandi = []
    monkeypatch.setattr(transcodifica, 'ffmpeg_disponibile', lambda: True)
    monkeypatch.setattr(transcodifica.subprocess, 'run', _ffmpeg_finto(comandi))
    from consulti import anteprime
    monkeypatch.setattr(anteprime.subprocess, 'run', _ffmpeg_finto(comandi))
    uscita = StringIO()
    call_command('converti_clip', stdout=uscita)
    allegato.refresh_from_db()
    assert allegato.stato == StatoAllegato.TRANSCODIFICATO and allegato.file.name.endswith('.mp4')
    conversione = next(c for c in comandi if c[-1].endswith('.mp4'))
    assert any('drawbox' in parte for parte in conversione)
    assert allegato.anteprima and allegato.anteprima.name != vecchia
    assert not allegato.anteprima.storage.exists(vecchia)
    assert 'TRANSCODIFICATO' in uscita.getvalue()
    # Un secondo giro non trova nulla da fare.
    comandi.clear()
    call_command('converti_clip', stdout=StringIO())
    assert not comandi


@pytest.mark.django_db
def test_senza_ffmpeg_la_clip_resta_in_coda(mondo, monkeypatch):
    from io import StringIO
    from django.core.management import call_command
    from consulti.models import StatoAllegato
    _caso, allegato = _clip_in_coda(mondo)
    monkeypatch.setattr(transcodifica, 'ffmpeg_disponibile', lambda: False)
    uscita = StringIO()
    call_command('converti_clip', stdout=uscita)
    allegato.refresh_from_db()
    assert allegato.stato == StatoAllegato.DA_CONVERTIRE and '1 clip restano in coda' in uscita.getvalue()


@pytest.mark.django_db
def test_un_errore_che_si_ripeterebbe_non_resta_in_coda(mondo, monkeypatch):
    """Un file sparito dal disco non va ritentato ogni minuto per sempre:
    torna CARICATO con l'evento, come un formato che ffmpeg rifiuta."""
    from io import StringIO
    from django.core.management import call_command
    from consulti.models import StatoAllegato
    caso, allegato = _clip_in_coda(mondo)
    allegato.file.storage.delete(allegato.file.name)
    monkeypatch.setattr(transcodifica, 'ffmpeg_disponibile', lambda: True)
    call_command('converti_clip', stdout=StringIO())
    allegato.refresh_from_db()
    assert allegato.stato == StatoAllegato.CARICATO
    assert caso.audit.filter(azione='ALLEGATO_NON_CONVERTITO').exists()


@pytest.mark.django_db
def test_la_migrazione_mette_in_coda_le_clip_mai_convertite(mondo):
    """Le clip rimaste CARICATO (thread morto a meta') entrano in coda; quelle
    che ffmpeg ha gia' rifiutato no."""
    import importlib
    from django.apps import apps
    from consulti.models import StatoAllegato
    migrazione = importlib.import_module('consulti.migrations.0009_clip_da_convertire')
    caso, persa = _clip_in_coda(mondo, 'persa.avi')
    _c, rifiutata = _clip_in_coda(mondo, 'rifiutata.avi')
    for a in (persa, rifiutata):
        a.stato = StatoAllegato.CARICATO
        a.save(update_fields=['stato'])
    rifiutata.richiesta.registra('ALLEGATO_NON_CONVERTITO', None, allegato=rifiutata.pk)
    migrazione.metti_in_coda(apps, None)
    persa.refresh_from_db()
    rifiutata.refresh_from_db()
    assert persa.stato == StatoAllegato.DA_CONVERTIRE and rifiutata.stato == StatoAllegato.CARICATO
