"""
Le email del portale: partono quando la palla cambia mano.

- al refertatore: caso arrivato (anche dopo una riassegnazione), sollecito
  a meta' del tempo di risposta, presa in carico rilasciata per inattivita';
- al richiedente: referto o consulto pronto, rettificato, caso declinato e
  caso non refertabile (deve agire), integrazione chiesta;
- dalla Gestione, nelle emergenze: caso affidato a un altro esperto (al
  richiedente e a chi lo aveva; il nuovo riceve «caso arrivato») e caso
  annullato (al richiedente e all'esperto, se c'era);
- fuori dal singolo caso: al gestore quando qualcuno si iscrive (deve
  approvarlo) e al richiedente quando l'approvazione arriva (puo' inviare).

Nessuna email per la presa in carico: il richiedente la vede sul caso.

Niente dati clinici nelle email (SPEC v3, TC3-07, 5/12/2026): oggetto e
corpo nominano il caso solo con il codice, mai il paziente, il tipo di
esame, il quesito o un motivo scritto dall'esperto o dalla Gestione, e
nessun PDF allegato. Tutto il resto si legge sul portale, dopo l'accesso.
Le due email dell'iscrizione restano complete: non parlano di casi.

Tutte best-effort: non sollevano mai, lasciano una riga in InvioEmail. I
testi stanno in templates/notifiche/*.txt, i link sono assoluti da
CONSULTI_BASE_URL perche' spesso non c'e' una request (cron).
"""

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.template import Context, engines
from django.urls import reverse

from .models import EsitoInvio, InvioEmail, TipoInvio

logger = logging.getLogger('notifiche')


def _assoluto(percorso):
    return settings.CONSULTI_BASE_URL.rstrip('/') + percorso


def _link_richiesta(richiesta):
    return _assoluto(reverse('consulti:dettaglio', args=[richiesta.pk]))


def _link_refertazione(richiesta):
    return _assoluto(reverse('referti:refertazione', args=[richiesta.pk]))


def _testo(template, contesto):
    """Il corpo in testo semplice, SENZA l'escape HTML: con render_to_string
    «non e'» diventava «non e&#x27;» e un cognome come D'Angelo pure."""
    return engines['django'].engine.get_template(template).render(Context(contesto, autoescape=False))


def _caso(richiesta):
    """Come si nomina il caso nell'oggetto: solo il codice («caso
    TC-2026-0002»), mai il paziente o l'esame."""
    return f'caso {richiesta.codice}'


def _invia(tipo, destinatario, oggetto, template, contesto, richiesta=None, link=None):
    if not destinatario:
        InvioEmail.objects.create(destinatario='', oggetto=oggetto, tipo=tipo, richiesta=richiesta,
                                  esito=EsitoInvio.ERRORE, errore='Nessun indirizzo email.')
        return False
    if link is None:
        link = _link_richiesta(richiesta) if richiesta else settings.CONSULTI_BASE_URL
    contesto = {'base_url': settings.CONSULTI_BASE_URL, 'richiesta': richiesta, 'link': link, **contesto}
    corpo = _testo(template, contesto)
    try:
        messaggio = EmailMessage(subject=oggetto, body=corpo, to=[destinatario],
                                 reply_to=[settings.EMAIL_REPLY_TO])
        messaggio.send(fail_silently=False)
    except Exception as e:
        logger.exception('Email %s a %s non inviata', tipo, destinatario)
        InvioEmail.objects.create(destinatario=destinatario, oggetto=oggetto, tipo=tipo, richiesta=richiesta,
                                  esito=EsitoInvio.ERRORE, errore=str(e)[:2000])
        return False
    InvioEmail.objects.create(destinatario=destinatario, oggetto=oggetto, tipo=tipo, richiesta=richiesta,
                              esito=EsitoInvio.OK)
    return True


# ── Al refertatore ──────────────────────────────────────────────────────────

def avvisa_caso_arrivato(richiesta):
    """Con l'ora entro cui rispondere (consulti.regole.scadenza)."""
    from consulti import regole
    ref = richiesta.refertatore
    if ref is None:
        return False
    return _invia(TipoInvio.CASO_ARRIVATO, ref.user.email,
                  f'[VetWay Consulti] Nuovo caso{" URGENTE" if richiesta.urgenza else ""}: {_caso(richiesta)}',
                  'notifiche/caso_arrivato.txt',
                  {'refertatore': ref, 'ore_risposta': regole.ore_risposta(richiesta),
                   'scadenza': regole.scadenza(richiesta)},
                  richiesta, link=_link_refertazione(richiesta))


def sollecita_refertatore(richiesta, ore_risposta=None):
    """Promemoria a meta' del tempo di risposta (sorveglia_consulti)."""
    ref = richiesta.refertatore
    if ref is None:
        return False
    return _invia(TipoInvio.SOLLECITO, ref.user.email,
                  f'[VetWay Consulti] Promemoria: {_caso(richiesta)} in attesa',
                  'notifiche/sollecito.txt', {'refertatore': ref, 'ore_risposta': ore_risposta},
                  richiesta, link=_link_refertazione(richiesta))


def ricorda_rientro(refertatore):
    """L'assenza programmata e' finita ma il consulente risulta ancora non
    disponibile: si riattiva a mano (TC3-09, sorveglia_consulti)."""
    return _invia(TipoInvio.RIENTRO, refertatore.user.email,
                  '[VetWay Consulti] Sei rientrato? Riattiva la disponibilita\'',
                  'notifiche/rientro.txt', {'refertatore': refertatore},
                  link=_assoluto(reverse('consulti:casi_ricevuti')))


def avvisa_presa_rilasciata(richiesta, ore=None):
    """La presa in carico e' scaduta ed e' stata rilasciata (sorveglia_consulti)."""
    ref = richiesta.refertatore
    if ref is None:
        return False
    return _invia(TipoInvio.RILASCIO, ref.user.email,
                  f'[VetWay Consulti] Caso {richiesta.codice} rimesso a disposizione',
                  'notifiche/rilascio.txt', {'refertatore': ref, 'ore': ore}, richiesta,
                  link=_link_refertazione(richiesta))


# ── Al richiedente ──────────────────────────────────────────────────────────

def avvisa_referto_pronto(richiesta, versione=None):
    return _invia(TipoInvio.REFERTO_PRONTO, richiesta.richiedente.user.email,
                  f'[VetWay Consulti] {richiesta.lessico.pronto}: {_caso(richiesta)}',
                  'notifiche/referto_pronto.txt', {'richiedente': richiesta.richiedente, 'versione': versione},
                  richiesta)


def avvisa_referto_rettificato(richiesta, versione):
    return _invia(TipoInvio.REFERTO_RETTIFICATO, richiesta.richiedente.user.email,
                  f'[VetWay Consulti] {richiesta.lessico.rettificato}: {_caso(richiesta)}, versione {versione.numero}',
                  'notifiche/referto_rettificato.txt', {'richiedente': richiesta.richiedente, 'versione': versione},
                  richiesta)


def avvisa_caso_declinato(richiesta, refertatore=None):
    return _invia(TipoInvio.CASO_DECLINATO, richiesta.richiedente.user.email,
                  f'[VetWay Consulti] Caso {richiesta.codice} declinato: scegli un altro esperto',
                  'notifiche/caso_declinato.txt',
                  {'richiedente': richiesta.richiedente, 'refertatore': refertatore or richiesta.refertatore},
                  richiesta)


def avvisa_non_refertabile(richiesta):
    return _invia(TipoInvio.NON_REFERTABILE, richiesta.richiedente.user.email,
                  f'[VetWay Consulti] Caso {richiesta.codice}: {richiesta.lessico.non_possibile.lower()}',
                  'notifiche/non_refertabile.txt', {'richiedente': richiesta.richiedente}, richiesta)


# ── Emergenze decise dalla Gestione ────────────────────────────────────────

def avvisa_caso_tolto(richiesta, refertatore):
    """A chi aveva il caso: non e' piu' suo, non ci lavori. Il motivo non si
    scrive — «sei stato lento» non si dice per email; se serve, telefona Andre."""
    if refertatore is None:
        return False
    return _invia(TipoInvio.CASO_TOLTO, refertatore.user.email,
                  f'[VetWay Consulti] Caso {richiesta.codice} affidato a un altro esperto',
                  'notifiche/caso_tolto.txt', {'refertatore': refertatore}, richiesta,
                  link=settings.CONSULTI_BASE_URL)


def avvisa_richiedente_spostato(richiesta):
    return _invia(TipoInvio.CASO_SPOSTATO, richiesta.richiedente.user.email,
                  f'[VetWay Consulti] Caso {richiesta.codice} affidato a un altro esperto',
                  'notifiche/caso_spostato.txt',
                  {'richiedente': richiesta.richiedente, 'scadenza': _scadenza(richiesta)}, richiesta)


def avvisa_caso_annullato(richiesta, motivo, refertatore=None):
    """Al richiedente sempre; all'esperto se ne aveva uno, perche' smetta di
    lavorarci. Torna quante email sono partite."""
    partite = int(_invia(TipoInvio.CASO_ANNULLATO, richiesta.richiedente.user.email,
                         f'[VetWay Consulti] Caso {richiesta.codice} annullato',
                         'notifiche/caso_annullato.txt',
                         {'destinatario': richiesta.richiedente.user.get_full_name(), 'motivo': motivo,
                          'al_richiedente': True}, richiesta))
    if refertatore is not None:
        partite += int(_invia(TipoInvio.CASO_ANNULLATO, refertatore.user.email,
                              f'[VetWay Consulti] Caso {richiesta.codice} annullato',
                              'notifiche/caso_annullato.txt',
                              {'destinatario': refertatore.nome_completo, 'motivo': motivo,
                               'al_richiedente': False}, richiesta, link=settings.CONSULTI_BASE_URL))
    return partite


def _scadenza(richiesta):
    from consulti import regole
    return regole.scadenza(richiesta)


# ── Integrazioni: l'esame arrivato non basta ────────────────────────────────

def avvisa_integrazione_chiesta(richiesta, integrazione):
    """L'esperto ha accettato con riserva, o chiede altro durante la presa in
    carico: il richiedente deve sapere cosa serve e che puo' caricarlo."""
    return _invia(TipoInvio.INTEGRAZIONE, richiesta.richiedente.user.email,
                  f'[VetWay Consulti] Servono integrazioni: {_caso(richiesta)}',
                  'notifiche/integrazione_chiesta.txt',
                  {'richiedente': richiesta.richiedente, 'refertatore': richiesta.refertatore,
                   'integrazione': integrazione},
                  richiesta)


def avvisa_caso_riaperto(richiesta):
    """L'esperto ha riaperto un caso gia' firmato: chi ha chiesto deve
    sapere che il referto e' in revisione (e, se serve, che puo' caricare)."""
    return _invia(TipoInvio.CASO_RIAPERTO, richiesta.richiedente.user.email,
                  f'[VetWay Consulti] Caso riaperto: {_caso(richiesta)}',
                  'notifiche/caso_riaperto.txt',
                  {'richiedente': richiesta.richiedente, 'refertatore': richiesta.refertatore,
                   'con_file': richiesta.integrazione_aperta() is not None},
                  richiesta)


def avvisa_integrazione_arrivata(richiesta, quante=0):
    """Il richiedente ha caricato ed e' tornato a dire «fatto»: il caso e'
    di nuovo completo per quanto lo sara'."""
    ref = richiesta.refertatore
    if ref is None:
        return False
    return _invia(TipoInvio.INTEGRAZIONE_OK, ref.user.email,
                  f'[VetWay Consulti] Integrazioni arrivate: {_caso(richiesta)}',
                  'notifiche/integrazione_arrivata.txt',
                  {'refertatore': ref, 'quante': quante}, richiesta,
                  link=_link_refertazione(richiesta))


def avvisa_messaggio(richiesta, autore, destinatario):
    """Un messaggio nel filo del caso (TC3-06): una email per messaggio
    (decisione di Andre del 7/12/2026), con chi ha scritto e il link, mai il
    testo: resta sul portale (TC3-07)."""
    if destinatario is None:
        return False
    al_consulente = richiesta.refertatore_id and richiesta.refertatore.user_id == destinatario.id
    link = _link_refertazione(richiesta) if al_consulente else _link_richiesta(richiesta)
    return _invia(TipoInvio.MESSAGGIO, destinatario.email,
                  f'[VetWay Consulti] Nuovo messaggio: {_caso(richiesta)}',
                  'notifiche/messaggio_nuovo.txt',
                  {'destinatario': destinatario, 'autore': autore.get_full_name() or autore.get_username()},
                  richiesta, link=link)


# ── Iscrizione: al gestore e al richiedente ─────────────────────────────────

def avvisa_gestore_iscrizione(richiedente, invitante=None):
    """Qualcuno si e' iscritto: chi approva lo deve sapere senza guardare la
    pagina di gestione ogni mattina.

    Parte anche se il soggetto e' gia' approvato (un collega invitato in una
    clinica approvata): vale come «c'e' una persona nuova nel portale», che
    e' un'informazione da avere comunque. Il testo dice se serve un ok o no.
    """
    approvato = richiedente.approvazione_ok()
    soggetto = richiedente.soggetto_fatturazione
    return _invia(TipoInvio.ISCRIZIONE, settings.EMAIL_GESTORE,
                  '[VetWay Consulti] Nuova iscrizione{}: {}'.format(
                      '' if approvato else ' DA APPROVARE', richiedente.denominazione),
                  'notifiche/iscrizione.txt',
                  {'richiedente': richiedente, 'soggetto': soggetto, 'approvato': approvato,
                   'invitante': invitante},
                  link=_assoluto(reverse('gestione:iscrizioni')))


def avvisa_richiedente_approvato(richiedente):
    """L'ok e' arrivato: da adesso le sue richieste partono. Il link porta
    alla nuova richiesta, non al profilo: e' quello che vuole fare."""
    return _invia(TipoInvio.APPROVAZIONE, richiedente.user.email,
                  '[VetWay Consulti] Il tuo profilo e\' attivo',
                  'notifiche/approvazione.txt',
                  {'richiedente': richiedente, 'puo_richiedere': richiedente.puo_richiedere},
                  link=_assoluto(reverse('consulti:nuova')))


def avvisa_gestore_caso_fermo(richiesta, ore):
    """Nessuno ha preso in carico il caso entro `ore` dall'invio: il gestore
    lo affida a un altro consulente dalla Gestione (TC3-09). Solo codice,
    tipo e consulente: niente paziente ne' quesito (TC3-07)."""
    return _invia(TipoInvio.CASO_FERMO, settings.EMAIL_GESTORE,
                  f'[VetWay Consulti] Caso fermo da {ore} ore: {richiesta.codice}',
                  'notifiche/caso_fermo.txt', {'ore': ore}, richiesta,
                  link=_assoluto(reverse('gestione:caso', args=[richiesta.pk])))


def avvisa_gestore_da_assegnare(richiesta):
    """Un caso partito con «Nessuna preferenza»: tocca al gestore affidarlo
    (TC3-10). Solo codice e tipo (TC3-07)."""
    return _invia(TipoInvio.DA_ASSEGNARE, settings.EMAIL_GESTORE,
                  f'[VetWay Consulti] Caso da assegnare{" URGENTE" if richiesta.urgenza else ""}: {richiesta.codice}',
                  'notifiche/da_assegnare.txt', {}, richiesta,
                  link=_assoluto(reverse('gestione:cruscotto')))


def avvisa_richiedente_affidato(richiesta):
    """«Nessuna preferenza»: il caso ora ha un consulente (TC3-10)."""
    from consulti import regole
    return _invia(TipoInvio.CASO_AFFIDATO, richiesta.richiedente.user.email,
                  f'[VetWay Consulti] Il tuo {_caso(richiesta)} e\' stato affidato',
                  'notifiche/caso_affidato.txt',
                  {'richiedente': richiesta.richiedente, 'scadenza': regole.scadenza(richiesta)}, richiesta)
