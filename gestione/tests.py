"""La Gestione: chi entra, cosa vede, e le due azioni di emergenza.

Ogni transizione nuova del modello (sposta_da_gestione, annulla_da_gestione)
ha qui i suoi test, dagli stati ammessi e da quelli no: regola del progetto.
"""

from datetime import timedelta

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from consulti.models import Richiesta, StatoRichiesta, TransizioneNonValida
from gestione import casi as q


# ── Accesso ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('nome', ['gestione:cruscotto', 'gestione:casi'])
def test_solo_lo_staff_entra(client, mondo, nome):
    assert client.get(reverse(nome)).status_code == 302          # al login
    client.force_login(mondo.richiedente.user)
    assert client.get(reverse(nome)).status_code == 404          # non si dice che esiste
    client.force_login(mondo.ref.user)
    assert client.get(reverse(nome)).status_code == 404
    client.force_login(mondo.staff)
    assert client.get(reverse(nome)).status_code == 200


def test_le_azioni_non_sono_per_il_refertatore(client, caso_in_carico, mondo):
    client.force_login(mondo.ref.user)
    risp = client.post(reverse('gestione:annulla', args=[caso_in_carico.pk]), {'motivo': 'io'})
    assert risp.status_code == 404
    caso_in_carico.refresh_from_db()
    assert caso_in_carico.stato == StatoRichiesta.PRESA_IN_CARICO


# ── Elenco e ritardi ─────────────────────────────────────────────────────────

def test_bozze_fuori_ritardo_dentro(caso_inviato, mondo):
    bozza = Richiesta.objects.create(tipo_esame='ECG', richiedente=mondo.richiedente, clinica=mondo.clinica)
    assert bozza not in q.inviati()
    # 48 ore per tutti (TC3-09): 49 ore dopo l'invio il caso e' in ritardo.
    adesso = caso_inviato.inviata_il + timedelta(hours=49)
    assert [r.pk for r in q.elenco('ritardo', adesso=adesso)] == [caso_inviato.pk]
    assert q.elenco('ritardo', adesso=caso_inviato.inviata_il + timedelta(hours=1)) == []


def test_un_declinato_non_e_in_ritardo(caso_inviato, mondo):
    caso_inviato.declina('non posso', mondo.ref.user)
    riga = q.elenco('aperti', adesso=timezone.now() + timedelta(days=30))[0]
    assert riga.scadenza is None and not riga.in_ritardo


def test_cerca_per_paziente(caso_inviato):
    assert len(q.elenco('tutti', 'fid')) == 1 and q.elenco('tutti', 'zzz') == []


def test_pagine_si_aprono(client, caso_in_carico, mondo):
    client.force_login(mondo.staff)
    assert b'Fido' in client.get(reverse('gestione:casi')).content
    html = client.get(reverse('gestione:caso', args=[caso_in_carico.pk])).content.decode()
    assert 'Affida a un altro esperto' in html and 'Bruno Test' in html
    assert 'Anna Test' not in html.split('Affida a un altro esperto')[1].split('Annulla il caso')[0]


# ── sposta_da_gestione ───────────────────────────────────────────────────────

@pytest.mark.parametrize('prima', ['INVIATA', 'PRESA_IN_CARICO', 'DECLINATA'])
def test_sposta_dagli_stati_aperti(caso_inviato, mondo, prima):
    if prima == 'PRESA_IN_CARICO':
        caso_inviato.prendi_in_carico(mondo.ref, mondo.ref.user)
    elif prima == 'DECLINATA':
        caso_inviato.declina('ferie', mondo.ref.user)
    inviata_prima = caso_inviato.inviata_il
    precedente = caso_inviato.sposta_da_gestione(mondo.ref2, 'non risponde', mondo.staff)
    caso_inviato.refresh_from_db()
    assert precedente == mondo.ref.pk
    assert caso_inviato.stato == StatoRichiesta.INVIATA and caso_inviato.refertatore == mondo.ref2
    assert caso_inviato.inviata_il >= inviata_prima and caso_inviato.presa_in_carico_il is None
    evento = caso_inviato.audit.get(azione='SPOSTATA_DA_GESTIONE')
    assert evento.utente == mondo.staff and evento.dettaglio['motivo'] == 'non risponde'


@pytest.mark.parametrize('stato', ['BOZZA', 'REFERTATA', 'NON_REFERTABILE', 'ANNULLATA'])
def test_sposta_rifiutato_dagli_altri_stati(caso_inviato, mondo, stato):
    Richiesta.objects.filter(pk=caso_inviato.pk).update(stato=stato)
    caso_inviato.refresh_from_db()
    with pytest.raises(TransizioneNonValida):
        caso_inviato.sposta_da_gestione(mondo.ref2, 'motivo', mondo.staff)


def test_sposta_vuole_motivo_ed_esperto_giusto(caso_inviato, mondo):
    with pytest.raises(TransizioneNonValida, match='motivo'):
        caso_inviato.sposta_da_gestione(mondo.ref2, '  ', mondo.staff)
    with pytest.raises(TransizioneNonValida, match='gia'):
        caso_inviato.sposta_da_gestione(mondo.ref, 'motivo', mondo.staff)
    mondo.ref2.competenze.update(referente=False)
    with pytest.raises(TransizioneNonValida, match='referente'):
        caso_inviato.sposta_da_gestione(mondo.ref2, 'motivo', mondo.staff)
    caso_inviato.refresh_from_db()
    assert caso_inviato.refertatore == mondo.ref and not caso_inviato.audit.filter(
        azione='SPOSTATA_DA_GESTIONE').exists()


def test_sposta_un_urgente_a_qualunque_referente(caso_inviato, mondo):
    """Dal 7/12/2026 l'urgenza e' solo un segnale (TC3-02): nessuno escluso."""
    Richiesta.objects.filter(pk=caso_inviato.pk).update(urgenza=True)
    caso_inviato.refresh_from_db()
    caso_inviato.sposta_da_gestione(mondo.ref2, 'motivo', mondo.staff)
    assert caso_inviato.refertatore == mondo.ref2


def test_sposta_dalla_pagina_avvisa_tutti(client, caso_in_carico, mondo):
    client.force_login(mondo.staff)
    mail.outbox.clear()
    risp = client.post(reverse('gestione:sposta', args=[caso_in_carico.pk]),
                       {'refertatore': mondo.ref2.pk, 'motivo': 'in ospedale'})
    assert risp.status_code == 302
    destinatari = sorted(d for e in mail.outbox for d in e.to)
    assert destinatari == ['ref2@x.it', 'ref@x.it', 'vet@x.it']
    al_richiedente = next(e for e in mail.outbox if e.to == ['vet@x.it'])
    assert 'in ospedale' not in al_richiedente.body      # il motivo resta alla gestione
    al_vecchio = next(e for e in mail.outbox if e.to == ['ref@x.it'])
    assert 'in ospedale' not in al_vecchio.body


# ── annulla_da_gestione ──────────────────────────────────────────────────────

@pytest.mark.parametrize('prima', ['INVIATA', 'PRESA_IN_CARICO', 'DECLINATA'])
def test_annulla_dagli_stati_aperti(caso_inviato, mondo, prima):
    if prima == 'PRESA_IN_CARICO':
        caso_inviato.prendi_in_carico(mondo.ref, mondo.ref.user)
    elif prima == 'DECLINATA':
        caso_inviato.declina('ferie', mondo.ref.user)
    caso_inviato.annulla_da_gestione('ritirato al telefono', mondo.staff)
    caso_inviato.refresh_from_db()
    assert caso_inviato.stato == StatoRichiesta.ANNULLATA and caso_inviato.chiusa_il
    assert caso_inviato.audit.get(azione='ANNULLATA_DA_GESTIONE').dettaglio['motivo'] == 'ritirato al telefono'
    assert not hasattr(caso_inviato, 'prestazione')


@pytest.mark.parametrize('stato', ['BOZZA', 'REFERTATA', 'NON_REFERTABILE', 'ANNULLATA'])
def test_annulla_rifiutato_dagli_altri_stati(caso_inviato, mondo, stato):
    Richiesta.objects.filter(pk=caso_inviato.pk).update(stato=stato)
    caso_inviato.refresh_from_db()
    with pytest.raises(TransizioneNonValida):
        caso_inviato.annulla_da_gestione('motivo', mondo.staff)


def test_annulla_vuole_il_motivo(caso_inviato, mondo):
    with pytest.raises(TransizioneNonValida):
        caso_inviato.annulla_da_gestione('', mondo.staff)


def test_annulla_dalla_pagina_avvisa_richiedente_ed_esperto(client, caso_in_carico, mondo):
    client.force_login(mondo.staff)
    mail.outbox.clear()
    client.post(reverse('gestione:annulla', args=[caso_in_carico.pk]), {'motivo': 'paziente deceduto'})
    assert sorted(d for e in mail.outbox for d in e.to) == ['ref@x.it', 'vet@x.it']
    assert not any('paziente deceduto' in e.body for e in mail.outbox)   # il motivo sta sul caso
    # Il richiedente legge la decisione nella storia del suo caso, col motivo.
    client.force_login(mondo.richiedente.user)
    html = client.get(reverse('consulti:dettaglio', args=[caso_in_carico.pk])).content.decode()
    assert 'la gestione ha annullato il caso' in html and 'paziente deceduto' in html


def test_errore_di_transizione_torna_con_un_messaggio(client, caso_inviato, mondo):
    client.force_login(mondo.staff)
    risp = client.post(reverse('gestione:sposta', args=[caso_inviato.pk]),
                       {'refertatore': mondo.ref2.pk, 'motivo': ''}, follow=True)
    assert 'Serve un motivo' in risp.content.decode()


# ── Refertatori ─────────────────────────────────────────────────────────────

def _post_refertatore(ref, **extra):
    from accounts.forms import competenze_complete
    dati = {
        'u-first_name': ref.user.first_name or 'Anna', 'u-last_name': ref.user.last_name or 'Test',
        'u-email': ref.user.email, 'r-titolo': ref.titolo, 'r-specializzazione': '', 'r-numero_iscrizione': '',
        'r-ordine_provinciale': '', 'r-messaggio': '', 'r-attivo': 'on', 'r-assente_dal': '', 'r-assente_al': '',
        'r-soggetto_emittente': 'SOCIETA',
        'k-TOTAL_FORMS': '3', 'k-INITIAL_FORMS': '3', 'k-MIN_NUM_FORMS': '0', 'k-MAX_NUM_FORMS': '1000',
    }
    for i, c in enumerate(competenze_complete(ref)):
        dati.update({f'k-{i}-id': c.pk, f'k-{i}-tipo_esame': c.tipo_esame,
                     f'k-{i}-prezzo_personalizzato': '', f'k-{i}-tempo_risposta_ore': c.tempo_risposta_ore or ''})
        if c.referente:
            dati[f'k-{i}-referente'] = 'on'
    dati.update(extra)
    return dati


def test_scheda_refertatore_salva_competenze_e_disponibilita(client, mondo):
    from accounts.models import CompetenzaRefertatore
    client.force_login(mondo.staff)
    url = reverse('gestione:refertatore', args=[mondo.ref.pk])
    assert client.get(url).status_code == 200
    ecg = next(i for i in range(3) if CompetenzaRefertatore.objects.order_by('tipo_esame')
               .filter(refertatore=mondo.ref)[i].tipo_esame == 'ECG')
    risp = client.post(url, _post_refertatore(mondo.ref, **{
        f'k-{ecg}-prezzo_personalizzato': '55.00',
        'r-assente_al': '2030-01-10', 'u-last_name': 'Verdi'}))
    assert risp.status_code == 302
    mondo.ref.refresh_from_db()
    comp = mondo.ref.competenza_per('ECG')
    assert str(comp.prezzo_personalizzato) == '55.00'
    assert str(mondo.ref.assente_al) == '2030-01-10' and mondo.ref.user.last_name == 'Verdi'


def test_in_proprio_senza_dati_non_salva_niente(client, mondo):
    from accounts.models import DatiFatturazione
    client.force_login(mondo.staff)
    url = reverse('gestione:refertatore', args=[mondo.ref.pk])
    risp = client.post(url, _post_refertatore(mondo.ref, **{'r-soggetto_emittente': 'REFERTATORE',
                                                              'u-last_name': 'Cambiato'}))
    assert risp.status_code == 200 and 'Non salvato' in risp.content.decode()
    mondo.ref.refresh_from_db()
    assert mondo.ref.soggetto_emittente == 'SOCIETA' and mondo.ref.user.last_name == 'Test'
    n = DatiFatturazione.objects.count()

    risp = client.post(url, _post_refertatore(mondo.ref, **{
        'r-soggetto_emittente': 'REFERTATORE', 'f-intestatario': 'Anna Test', 'f-partita_iva': '01234567897',
        'f-indirizzo_sede': 'Via Po 1', 'f-cap': '10100', 'f-comune': 'Torino', 'f-provincia': 'TO',
        'f-nazione': 'IT', 'f-codice_sdi': 'ABC1234', 'f-regime_iva': 'FORFETTARIO'}))
    assert risp.status_code == 302
    mondo.ref.refresh_from_db()
    assert mondo.ref.soggetto_emittente == 'REFERTATORE' and mondo.ref.dati_fatturazione.comune == 'Torino'
    assert DatiFatturazione.objects.count() == n + 1


def test_email_di_un_altro_account_rifiutata(client, mondo):
    client.force_login(mondo.staff)
    risp = client.post(reverse('gestione:refertatore', args=[mondo.ref.pk]),
                       _post_refertatore(mondo.ref, **{'u-email': 'ref2@x.it'}))
    assert risp.status_code == 200 and 'usa gia&#x27; questa email' in risp.content.decode()


def test_nuovo_refertatore_manda_invito_e_porta_alla_scheda(client, mondo):
    from accounts.models import Refertatore
    client.force_login(mondo.staff)
    mail.outbox.clear()
    risp = client.post(reverse('gestione:refertatore_nuovo'), {
        'first_name': 'Carla', 'last_name': 'Neri', 'email': 'carla@x.it', 'username': 'cneri',
        'titolo': 'Dott.ssa', 'tipi_referente': ['ECO']})
    nuovo = Refertatore.objects.get(user__username='cneri')
    assert risp.status_code == 302 and risp.url == reverse('gestione:refertatore', args=[nuovo.pk])
    assert nuovo.referta('ECO') and [e.to for e in mail.outbox] == [['carla@x.it']]


def test_rimanda_l_invito_salva_prima_l_email_corretta(client, mondo):
    """Andre, 12/12/2026: email dell'esperto sbagliata alla creazione; la
    correggeva e premeva «Rimanda l'invito», ma il bottone stava in un modulo
    a parte: la correzione si perdeva e l'invito ripartiva verso l'indirizzo
    sbagliato. Ora il bottone e' del modulo della scheda: salva, poi invita."""
    client.force_login(mondo.staff)
    url = reverse('gestione:refertatore', args=[mondo.ref.pk])
    pagina = client.get(url).content.decode()
    assert 'form="scheda-esperto" name="poi" value="invito"' in pagina and 'id="scheda-esperto"' in pagina
    mail.outbox.clear()
    risp = client.post(url, _post_refertatore(mondo.ref, **{'u-email': 'giusta@x.it', 'poi': 'invito'}), follow=True)
    mondo.ref.user.refresh_from_db()
    assert mondo.ref.user.email == 'giusta@x.it'
    assert [e.to for e in mail.outbox] == [['giusta@x.it']]
    assert 'Invito rimandato a giusta@x.it' in risp.content.decode()
    # Se la scheda non si salva, l'invito non parte e lo si dice.
    mail.outbox.clear()
    risp = client.post(url, _post_refertatore(mondo.ref, **{'u-email': 'ref2@x.it', 'poi': 'invito'}))
    testo = risp.content.decode().replace('&#x27;', '\'')
    assert risp.status_code == 200 and 'L\'invito non e\' partito' in testo and not mail.outbox
    # Il «Salva» normale non manda inviti.
    client.post(url, _post_refertatore(mondo.ref, **{'u-email': 'altra@x.it'}))
    assert not mail.outbox


def test_i_dati_di_fatturazione_nascosti_non_fermano_il_salva(client, mondo):
    """Andre, 12/12/2026: sulla scheda di un esperto che fattura tramite la
    societa' il «Salva» non faceva niente. I dati di fatturazione «in
    proprio» erano nascosti ma obbligatori, e il browser fermava l'invio
    senza poter mostrare dove: nascosti, ora sono anche disabilitati."""
    from accounts.models import SoggettoEmittente
    client.force_login(mondo.staff)
    assert mondo.ref.soggetto_emittente == SoggettoEmittente.SOCIETA
    pagina = client.get(reverse('gestione:refertatore', args=[mondo.ref.pk])).content.decode()
    assert '<fieldset id="blocco-dati-propri" class="mt-3" hidden disabled>' in pagina
    assert 'blocco.hidden = blocco.disabled' in pagina


# ── Iscrizioni ──────────────────────────────────────────────────────────────

def test_iscrizioni_in_attesa_prima(client, mondo):
    from django.contrib.auth.models import User
    from accounts.models import Clinica, Richiedente
    c = Clinica.objects.create(denominazione='Clinica Nuova')
    Richiedente.objects.create(user=User.objects.create_user('n', 'n@x.it', 'pw'), clinica=c)
    client.force_login(mondo.staff)
    html = client.get(reverse('gestione:iscrizioni')).content.decode()
    attesa, approvati = html.split('Gia\' approvati')
    assert 'Clinica Nuova' in attesa and 'Clinica Rossi' in approvati


# ── Listino ─────────────────────────────────────────────────────────────────

def test_cambia_prezzo_chiude_il_vecchio_e_non_tocca_il_passato(mondo):
    from datetime import date
    from decimal import Decimal
    from listino.cambi import CambioNonValido, cambia_prezzo
    from listino.models import VoceListino
    from listino.prezzi import prezzo_effettivo
    oggi = timezone.localdate()
    dal = oggi + timedelta(days=10)
    cambia_prezzo('ECG', Decimal('45.00'), Decimal('22'), dal)
    vecchia = VoceListino.objects.get(tipo_esame='ECG', valido_dal=date(2020, 1, 1))
    assert vecchia.valido_al == dal - timedelta(days=1)
    assert prezzo_effettivo('ECG', giorno=oggi).imponibile == Decimal('40.00')
    assert prezzo_effettivo('ECG', giorno=dal).imponibile == Decimal('45.00')
    with pytest.raises(CambioNonValido, match='passato'):
        cambia_prezzo('ECG', Decimal('1'), Decimal('22'), oggi - timedelta(days=1))
    with pytest.raises(CambioNonValido, match='gia'):
        cambia_prezzo('ECG', Decimal('1'), Decimal('22'), dal)


def test_cambia_supplemento(mondo):
    from decimal import Decimal
    from listino.cambi import cambia_supplemento
    from listino.models import Supplemento
    s = Supplemento.objects.create(codice='URG', descrizione='Urgenza', tipo='URGENZA',
                                   percentuale=Decimal('50'), valido_dal=timezone.localdate() - timedelta(days=30))
    dal = timezone.localdate() + timedelta(days=1)
    nuovo = cambia_supplemento(s, dal, percentuale=Decimal('60'))
    s.refresh_from_db()
    assert s.valido_al == timezone.localdate() and nuovo.percentuale == Decimal('60')
    assert nuovo.codice.startswith('URGENZA-')


def test_pagina_listino_programma_un_prezzo(client, mondo):
    client.force_login(mondo.staff)
    assert '40,00' in client.get(reverse('gestione:listino')).content.decode()
    dal = (timezone.localdate() + timedelta(days=3)).isoformat()
    risp = client.post(reverse('gestione:listino_cambia', args=['ECG']),
                       {'prezzo': '42,50', 'aliquota': '22', 'dal': dal}, follow=True)
    assert '42,50' in risp.content.decode()


# ── Prestazioni ─────────────────────────────────────────────────────────────

def test_prestazioni_del_mese_csv_e_stato(client, caso_in_carico, mondo):
    from registro.servizi import registra_prestazione
    p = registra_prestazione(caso_in_carico)
    client.force_login(mondo.staff)
    mese = f'{p.data:%Y-%m}'
    html = client.get(reverse('gestione:prestazioni'), {'mese': mese}).content.decode()
    assert caso_in_carico.codice in html and str(p.totale).replace('.', ',') in html
    csv = client.get(reverse('gestione:prestazioni'), {'mese': mese, 'csv': 1})
    assert csv['Content-Type'].startswith('text/csv') and caso_in_carico.codice in csv.content.decode()
    risp = client.post(reverse('gestione:fatturazione_cambia', args=[p.pk]),
                       {'stato': 'FATTURATA', 'numero_fattura': '12/2026', 'data_fattura': '2026-09-30',
                        'torna': 'https://altrove.example'})
    assert risp.url == f'{reverse("gestione:prestazioni")}?mese={mese}'     # mai un indirizzo dal form
    p.fatturazione.refresh_from_db()
    assert p.fatturazione.stato == 'FATTURATA' and p.fatturazione.numero_fattura == '12/2026'


# ── Redesign dell'11/12/2026 (mockup 9): Gestione, i casi ──────────────────

@pytest.mark.django_db
def test_la_gestione_dei_casi_ha_l_aspetto_del_redesign(client, caso_in_carico, mondo):
    client.force_login(mondo.staff)
    fare = client.get(reverse('gestione:cruscotto')).content.decode()
    # Le sezioni stanno sotto la barra, fuori dal contenuto, con la voce attiva.
    assert fare.index('class="gestione-sezioni"') < fare.index('pagina-stretta pagina-gestione')
    assert 'class="attiva" aria-current="page" href="%s"' % reverse('gestione:cruscotto') in fare
    assert '<h1>Da fare</h1>' in fare and 'nav-tabs' not in fare
    casi = client.get(reverse('gestione:casi')).content.decode()
    assert 'tbl-casi tbl-gestione' in casi and 'class="segmenti"' in casi and 'tondo-paziente' in casi
    caso = client.get(reverse('gestione:caso', args=[caso_in_carico.pk])).content.decode()
    assert 'testa-caso-gestione' in caso and 'class="dato-quesito"' in caso
    assert 'class="azioni-secondarie pericolo"' in caso


@pytest.mark.django_db
def test_persone_e_prezzi_hanno_l_aspetto_del_redesign(client, caso_in_carico, mondo):
    """Mockup 10 (11/12/2026): ogni pagina della Gestione ha la riga delle
    sezioni sotto la barra, la colonna centrata e niente testate vecchie."""
    client.force_login(mondo.staff)
    pagine = {nome: client.get(reverse('gestione:' + nome)).content.decode()
              for nome in ('iscrizioni', 'iscritti', 'refertatori', 'refertatore_nuovo', 'listino', 'prestazioni')}
    pagine['refertatore'] = client.get(reverse('gestione:refertatore', args=[mondo.ref.pk])).content.decode()
    for nome, html in pagine.items():
        assert 'class="gestione-sezioni"' in html and 'pagina-stretta' in html and 'pagina-gestione' in html, nome
        assert 'tbl-risultati' not in html and 'btn-outline-secondary' not in html, nome
    assert '<h1>Iscrizioni</h1>' in pagine['iscrizioni'] and '<h1>Listino</h1>' in pagine['listino']
    assert 'class="sconto"' in pagine['iscritti']
    assert 'class="pill-stato pill-stato--ok">Disponibile' in pagine['refertatori']
    assert pagine['refertatore'].count('class="riga-leva"') == 3 and 'class="competenza"' in pagine['refertatore']
    assert 'class="prezzo-grande"' in pagine['listino']
    assert 'class="barra-mese"' in pagine['prestazioni']


def test_la_pillola_etichetta_non_esce_dall_elenco_degli_esperti():
    """La pillola «etichetta» (Gestione, Esperti) vale solo dentro
    `.etichette`: scritta senza contenitore prendeva anche il testo dei passi
    di «Nuovo caso», bianco su chiaro e quindi illeggibile nel passo attuale
    (12/12/2026), e il tasto «Detta»."""
    import re

    from django.conf import settings

    css = (settings.BASE_DIR / 'static/consulti/css/consulti.css').read_text()
    assert '.etichette .etichetta {' in css
    assert not re.search(r'^\.etichetta\s*\{', css, flags=re.M)


def test_la_scheda_del_caso_in_gestione_lascia_la_traccia_dello_staff(client, mondo, caso_in_carico):
    """Collaudo del 12/12/2026: dalla pagina del caso lo staff lasciava
    ACCESSO_STAFF, dalla scheda in Gestione (dove legge le stesse cose) no."""
    client.force_login(mondo.staff)
    assert not caso_in_carico.audit.filter(azione='ACCESSO_STAFF').exists()
    assert client.get(reverse('gestione:caso', args=[caso_in_carico.pk])).status_code == 200
    traccia = caso_in_carico.audit.get(azione='ACCESSO_STAFF')
    assert traccia.utente == mondo.staff and traccia.dettaglio['pagina'] == 'scheda in Gestione'
    # Chi ha chiesto non la vede nel racconto del suo caso.
    client.force_login(mondo.richiedente.user)
    assert 'come staff' not in client.get(reverse('consulti:dettaglio', args=[caso_in_carico.pk])).content.decode()
