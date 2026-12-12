"""
La pagina di refertazione e le rotte del referto.

Una pagina sola per il refertatore assegnato, che cambia con lo stato:

- INVIATA: visore degli allegati + dati del caso + decisione (prendi in
  carico / declina), cosi' si decide guardando il materiale;
- PRESA_IN_CARICO: visore + editor del referto (bozza, salvataggio
  automatico ogni 30 s) + firma + «non refertabile»;
- REFERTATA: referto firmato, storico versioni, rettifica;
- altri stati: in lettura.

Salvare e firmare sono rotte DIVERSE: `salva_bozza` non cambia mai lo stato,
`firma` e `rettifica` lavorano sul testo gia' salvato (la pagina salva
prima di mandare la conferma).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from consulti import anagrafica, filo, regole
from consulti.forms import DeclinaForm, NonRefertabileForm
from consulti.elenco_file import gruppi_file
from consulti.models import StatoRichiesta, TransizioneNonValida
from consulti.motivi import FRASI_DECLINA
from consulti.permessi import (caso_del_refertatore, e_refertatore_assegnato, e_richiedente,
                               puo_leggere_referto, registra_accesso_staff, registra_accesso_storico)
from consulti.racconto import racconta
from core.tipi import TipoEsame
from core.views_media import consegna
from . import pdf
from .blocchi import classificazione_leggibile
from .forms import RefertoForm
from .models import PdfEsameNonValido, Referto, RefertoGiaFirmato, RefertoNonFirmabile, VersioneReferto

STATI_CON_EDITOR = (StatoRichiesta.PRESA_IN_CARICO, StatoRichiesta.REFERTATA)


def _voci_visore(richiesta):
    """Gli allegati per il visore nell'ordine del catalogo, a gruppi per
    finestra acustica (consulti/elenco_file.py). Il primo PDF (il referto
    dell'ecografo, il tracciato ECG, il referto Holter) o, se manca, il primo
    file e' quello aperto all'arrivo."""
    gruppi = gruppi_file(richiesta, con_chieste=True)
    voci = [v for g in gruppi for v in g['voci']]
    iniziale = next((v for v in voci if v['genere'] == 'pdf'), voci[0] if voci else None)
    return gruppi, voci, iniziale


def _chiedi_proiezioni(richiesta):
    """«+ Chiedi un'altra proiezione» (solo eco, finche' si decide o si
    referta): le voci del catalogo che il caso non ha ancora e l'id del
    pannello che il «+» sotto le miniature apre."""
    pannelli = {StatoRichiesta.INVIATA: 'prendi-con-riserva', StatoRichiesta.PRESA_IN_CARICO: 'chiedi-integrazioni'}
    if richiesta.tipo_esame != TipoEsame.ECO or richiesta.stato not in pannelli:
        return {}
    from eco import righe
    return {'voci_da_chiedere': righe.da_chiedere(richiesta),
            'puo_chiedere_proiezioni': pannelli[richiesta.stato]}


def _frasi_declina(refertatore):
    frasi = list(FRASI_DECLINA)
    if refertatore.assente_al:
        frasi = [f'Assente fino al {refertatore.assente_al:%d/%m/%Y}.' if f.startswith('Assente') else f
                 for f in frasi]
    return frasi


@login_required
def refertazione(request, pk):
    if request.user.is_staff and not hasattr(request.user, 'refertatore'):
        return redirect('consulti:dettaglio', pk=pk)
    richiesta = caso_del_refertatore(request.user, pk)
    if richiesta.stato == StatoRichiesta.BOZZA:
        raise Http404
    referto = None
    form = None
    if richiesta.stato == StatoRichiesta.PRESA_IN_CARICO:
        referto, _ = Referto.objects.get_or_create(richiesta=richiesta)
    else:
        referto = Referto.objects.filter(richiesta=richiesta).first()
    if referto is not None and richiesta.stato in STATI_CON_EDITOR:
        form = RefertoForm(instance=referto)
    versioni = list(referto.versioni.all()) if referto else []
    gruppi, voci, iniziale = _voci_visore(richiesta)
    # Cosa era atteso e cosa e' arrivato: la stessa regola dell'invio
    # (consulti/regole.py). `consigliati_totali` serve alla riga di verdetto
    # «Esame completo: 4 su 4 elementi suggeriti» quando non manca niente.
    elementi = regole.elementi_obbligatori(richiesta)
    consigliati = [e for e in elementi if not e.blocca]
    ore = regole.ore_risposta(richiesta)   # 4 se urgente
    scadenza = regole.scadenza(richiesta)
    voci_filo = filo.costruisci(richiesta, request.user)
    filo.segna_letto(richiesta, request.user)
    return render(request, 'referti/refertazione.html', {
        'richiesta': richiesta,
        'referto': referto,
        'form': form,
        'versioni': versioni,
        'ultima': versioni[0] if versioni else None,
        'classificazione_ultima': (classificazione_leggibile(richiesta.tipo_esame, versioni[0].classificazione)
                                   if versioni else []),
        'rettifica_in_corso': bool(referto and referto.firmato and referto.modificato_dopo_la_firma()),
        'gruppi_visore': gruppi,
        'voci_visore': voci,
        'iniziale': iniziale,
        'ore_risposta': ore,
        'scadenza': scadenza,
        'form_declina': DeclinaForm(),
        'frasi_declina': _frasi_declina(richiesta.refertatore),
        'form_nr': NonRefertabileForm(tipo_esame=richiesta.tipo_esame),
        'racconto': racconta(richiesta.audit.select_related('utente')),
        'filo': voci_filo,
        'puo_scrivere': filo.puo_scrivere(request.user, richiesta),
        'scrivi_a': richiesta.richiedente.user.get_full_name(),
        # Integrazioni: cosa e' stato chiesto e le due rotte del form.
        'integrazione_aperta': richiesta.integrazione_aperta(),
        'consigliati_mancanti': [e for e in consigliati if not e.fatto],
        'consigliati_totali': len(consigliati),
        'url_prendi': reverse('consulti:prendi_in_carico', args=[richiesta.pk]),
        'url_integrazione': reverse('consulti:chiedi_integrazione', args=[richiesta.pk]),
        **_chiedi_proiezioni(richiesta),
        # Gli altri casi dello stesso paziente, anche di colleghi: i referti
        # firmati si aprono, le pagine dei casi no (consulti/anagrafica.py).
        'storico': anagrafica.storico_per(request.user, richiesta),
    })


@login_required
@require_POST
def salva_bozza(request, pk):
    """Salva la copia di lavoro. Mai una firma, mai un cambio di stato.
    Con htmx risponde un frammento con l'ora del salvataggio."""
    richiesta = caso_del_refertatore(request.user, pk)
    if richiesta.stato not in STATI_CON_EDITOR:
        messaggio = f'Il caso e\' «{richiesta.get_stato_display()}»: il {richiesta.lessico.documento} non si modifica.'
        if request.htmx:
            return render(request, 'referti/_stato_salvataggio.html', {'errore': messaggio}, status=409)
        messages.error(request, messaggio)
        return redirect('referti:refertazione', pk=pk)
    referto, _ = Referto.objects.get_or_create(richiesta=richiesta)
    form = RefertoForm(request.POST, instance=referto)
    if not form.is_valid():
        errore = '; '.join(f'{form.fields[c].label}: {" ".join(e)}' if c in form.fields else ' '.join(e)
                           for c, e in form.errors.items())
        if request.htmx:
            return render(request, 'referti/_stato_salvataggio.html', {'errore': errore}, status=400)
        messages.error(request, f'Bozza non salvata: {errore}')
        return redirect('referti:refertazione', pk=pk)
    form.save()
    if request.htmx:
        return render(request, 'referti/_stato_salvataggio.html', {'salvato_il': timezone.localtime()})
    messages.success(request, 'Bozza salvata.')
    return redirect('referti:refertazione', pk=pk)


@login_required
@require_POST
def firma(request, pk):
    """Prima firma, dal testo salvato. Solo il refertatore assegnato."""
    richiesta = caso_del_refertatore(request.user, pk)
    referto = Referto.objects.filter(richiesta=richiesta).first()
    if referto is None or not (referto.conclusioni or '').strip():
        messages.error(request, 'Le conclusioni sono vuote: scrivile e salva prima di firmare.')
        return redirect('referti:refertazione', pk=pk)
    try:
        versione = referto.firma(request.user)
    except (RefertoGiaFirmato, RefertoNonFirmabile, TransizioneNonValida, PermissionError) as e:
        messages.error(request, str(e))
        return redirect('referti:refertazione', pk=pk)
    from notifiche.servizi import avvisa_referto_pronto
    inviata = avvisa_referto_pronto(richiesta, versione)
    messages.success(request, f'{richiesta.lessico.Documento} {richiesta.codice} firmato.'
                     + (' Il richiedente e\' stato avvisato via email.' if inviata
                        else ' ATTENZIONE: l\'email al richiedente non e\' partita.'))
    return redirect('referti:refertazione', pk=pk)


@login_required
@require_POST
def rettifica(request, pk):
    """Emette la versione n+1 dalla copia di lavoro salvata e dal motivo salvato."""
    richiesta = caso_del_refertatore(request.user, pk)
    referto = get_object_or_404(Referto, richiesta=richiesta)
    try:
        versione = referto.rettifica(request.user)
    except (RefertoNonFirmabile, PermissionError) as e:
        messages.error(request, str(e))
        return redirect('referti:refertazione', pk=pk)
    from notifiche.servizi import avvisa_referto_rettificato
    avvisa_referto_rettificato(richiesta, versione)
    messages.success(request, f'Rettifica emessa: versione {versione.numero}. Il richiedente e\' stato avvisato.')
    return redirect('referti:refertazione', pk=pk)


@login_required
@require_POST
def riapri(request, pk):
    """Chi ha firmato riapre il caso (Richiesta.riapri): motivo obbligatorio,
    e con la spunta chi ha chiesto puo' di nuovo caricare file."""
    richiesta = caso_del_refertatore(request.user, pk)
    try:
        richiesta.riapri(request.POST.get('motivo'), request.user, con_file=bool(request.POST.get('con_file')))
    except TransizioneNonValida as e:
        messages.error(request, str(e))
        return redirect('referti:refertazione', pk=pk)
    from notifiche.servizi import avvisa_caso_riaperto
    avvisa_caso_riaperto(richiesta)
    messages.success(request, f'Caso {richiesta.codice} riaperto. Chi l\'ha chiesto e\' stato avvisato via email.')
    return redirect('referti:refertazione', pk=pk)


@login_required
@xframe_options_sameorigin
def anteprima(request, pk):
    """PDF della copia di lavoro, con la scritta BOZZA. Solo il refertatore,
    e solo dove il documento ha un PDF (lessico.con_pdf: oggi tutti)."""
    richiesta = caso_del_refertatore(request.user, pk)
    if not richiesta.lessico.con_pdf:
        raise Http404
    referto = get_object_or_404(Referto, richiesta=richiesta)
    risposta = HttpResponse(pdf.genera_pdf(referto), content_type='application/pdf')
    risposta['Content-Disposition'] = f'inline; filename="{richiesta.codice}_anteprima.pdf"'
    return risposta


# ── Il PDF dell'esame, dal software di chi referta (solo Holter) ─────────────

def _risposta_pdf_esame(request, richiesta, referto, errore=None):
    """Con htmx il riquadro aggiornato (anche con l'errore: sempre 200, cosi'
    htmx lo mostra); senza, si torna alla pagina con un messaggio."""
    if request.htmx:
        return render(request, 'referti/_pdf_esame.html',
                      {'richiesta': richiesta, 'referto': referto, 'errore_pdf_esame': errore})
    if errore:
        messages.error(request, errore)
    return redirect(reverse('referti:refertazione', args=[richiesta.pk]) + '#pdf-esame')


def _referto_per_pdf_esame(request, pk):
    """(richiesta, referto, errore): il referto su cui si lavora, o perche' no."""
    richiesta = caso_del_refertatore(request.user, pk)
    if richiesta.tipo_esame != TipoEsame.HOLTER:
        raise Http404
    if richiesta.stato not in STATI_CON_EDITOR:
        return richiesta, Referto.objects.filter(richiesta=richiesta).first(), (
            f'Il caso e\' «{richiesta.stato_leggibile}»: il PDF dell\'esame non si cambia.')
    # Come salva_bozza: la copia di lavoro nasce qui se non c'e' ancora (prima
    # rispondeva «il PDF non si cambia» a un caso appena preso in carico).
    referto, _ = Referto.objects.get_or_create(richiesta=richiesta)
    return richiesta, referto, None


@login_required
def pdf_esame(request, pk):
    """POST: allega o sostituisce il PDF dell'esame sulla copia di lavoro.
    GET: lo apre (solo chi referta: e' ancora bozza). Mai una firma."""
    if request.method != 'POST':
        richiesta = caso_del_refertatore(request.user, pk)
        referto = Referto.objects.filter(richiesta=richiesta).first()
        if referto is None or not referto.pdf_esame:
            raise Http404
        return consegna(referto.pdf_esame.name, nome_scaricato=referto.pdf_esame_nome, inline=True)
    richiesta, referto, errore = _referto_per_pdf_esame(request, pk)
    if errore is None:
        file_obj = request.FILES.get('pdf_esame')
        if file_obj is None:
            errore = 'Scegli il PDF dell\'esame da allegare.'
        else:
            try:
                referto.allega_pdf_esame(file_obj, request.user)
            except (PdfEsameNonValido, PermissionError) as e:
                errore = str(e)
    return _risposta_pdf_esame(request, richiesta, referto, errore)


@login_required
@require_POST
def pdf_esame_togli(request, pk):
    richiesta, referto, errore = _referto_per_pdf_esame(request, pk)
    if errore is None:
        try:
            referto.togli_pdf_esame(request.user)
        except PermissionError as e:
            errore = str(e)
    return _risposta_pdf_esame(request, richiesta, referto, errore)


@login_required
@xframe_options_sameorigin
def pdf_esame_versione(request, pk):
    """Il PDF dell'esame allegato a una versione firmata: lo legge chi legge
    il referto (stessa regola, stessa traccia degli accessi)."""
    versione = get_object_or_404(VersioneReferto.objects.select_related('referto__richiesta__richiedente'), pk=pk)
    richiesta = versione.referto.richiesta
    if not _puo_vedere_versioni(request.user, richiesta) or not versione.pdf_esame:
        raise Http404
    pagina = f'PDF dell\'esame, {richiesta.lessico.documento} v{versione.numero}'
    registra_accesso_staff(request.user, richiesta, pagina)
    registra_accesso_storico(request.user, richiesta, pagina)
    return consegna(versione.pdf_esame.name, inline=True,
                    nome_scaricato=f'{richiesta.codice}_v{versione.numero}_esame.pdf')


# ── PDF delle versioni firmate ───────────────────────────────────────────────

def _puo_vedere_versioni(utente, richiesta):
    """La regola sta in consulti/permessi.py, con le altre: staff, chi ha
    chiesto, l'esperto assegnato, e l'esperto di un altro caso dello stesso
    paziente (lo storico)."""
    return puo_leggere_referto(utente, richiesta)


def _consegna_versione(request, versione):
    """Il PDF della versione (generato ora se manca: e' il caso dei consulti
    eco firmati fra il 5 e il 12/12/2026, quando l'eco non aveva PDF). Dove
    il documento non ha PDF (lessico.con_pdf falso: oggi nessuno) la stessa
    versione si legge in una pagina. L'accesso si registra in tutti e due i casi."""
    richiesta = versione.referto.richiesta
    lessico = richiesta.lessico
    pagina = f'{"PDF " if lessico.con_pdf else ""}{lessico.documento} v{versione.numero}'
    registra_accesso_staff(request.user, richiesta, pagina)
    registra_accesso_storico(request.user, richiesta, pagina)
    if not lessico.con_pdf:
        return render(request, 'referti/versione_letta.html', {
            'richiesta': richiesta, 'ultima': versione, 'versioni': [],
            'classificazione_ultima': classificazione_leggibile(richiesta.tipo_esame, versione.classificazione),
        })
    nome = pdf.nome_file(versione)
    if not versione.pdf:
        contenuto = pdf.contenuto_pdf(versione)
        if contenuto is None:
            raise Http404
    return consegna(versione.pdf.name, nome_scaricato=nome)


@login_required
def stampa(request, pk):
    """PDF dell'ultima versione firmata del referto `pk`. Per il refertatore,
    finche' non e' firmato, e' l'anteprima della bozza."""
    referto = get_object_or_404(Referto.objects.select_related('richiesta__richiedente'), pk=pk)
    richiesta = referto.richiesta
    if not _puo_vedere_versioni(request.user, richiesta):
        raise Http404
    ultima = referto.ultima_versione
    if ultima is not None:
        return _consegna_versione(request, ultima)
    if e_refertatore_assegnato(request.user, richiesta):
        return redirect('referti:anteprima', pk=richiesta.pk)
    raise Http404  # il richiedente e lo staff non vedono bozze


@login_required
def stampa_versione(request, pk):
    versione = get_object_or_404(VersioneReferto.objects.select_related('referto__richiesta__richiedente'), pk=pk)
    if not _puo_vedere_versioni(request.user, versione.referto.richiesta):
        raise Http404
    return _consegna_versione(request, versione)
