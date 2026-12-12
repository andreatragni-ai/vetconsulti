"""
La richiesta di consulto e cio' che le sta attorno.

## Il codice e' un contatore per anno, non un id

`TC-2026-0042` si legge al telefono, si scrive su una fattura, non salta
quando una bozza viene cancellata. Il contatore si incrementa dentro una
transazione con select_for_update: due richieste create nello stesso istante
non prendono lo stesso numero (su Postgres; sqlite serializza da solo).

## Le transizioni sono metodi, non assegnazioni

Nessuno scrive `richiesta.stato = 'INVIATA'` da fuori: si chiama `invia()`,
che controlla da dove si parte, applica le regole di consulti/regole.py,
mette la data giusta e scrive l'audit. Se una transizione non e' ammessa
solleva TransizioneNonValida con una frase per l'utente.

## L'intestatario non e' sempre una clinica

Chi chiede puo' essere una clinica o un singolo veterinario: `clinica` e'
nulla nel secondo caso e `intestatario()` ritorna chi va in testa al
referto e alla fattura, senza che chi lo usa debba distinguere.

## L'audit non si tocca

EventoAudit e' append-only: save() rifiuta di modificare una riga esistente
e delete() solleva. Non e' paranoia: e' l'unica cosa che permette, fra sei
mesi, di dire chi ha preso in carico cosa e quando.
"""

import hashlib
import mimetypes
import os

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from accounts.models import Clinica, Refertatore, Richiedente
from core.tipi import TipoEsame


class TransizioneNonValida(Exception):
    """Il messaggio e' pensato per l'utente."""


class ContatoreAnno(models.Model):
    """Ultimo progressivo assegnato in un anno. Una riga per anno."""

    anno = models.PositiveIntegerField(unique=True)
    ultimo = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = 'Contatore annuale'
        verbose_name_plural = 'Contatori annuali'

    def __str__(self):
        return f'{self.anno}: {self.ultimo}'

    @classmethod
    def prossimo_codice(cls, anno):
        with transaction.atomic():
            contatore, _ = cls.objects.select_for_update().get_or_create(anno=anno)
            contatore.ultimo += 1
            contatore.save(update_fields=['ultimo'])
            return f'TC-{anno}-{contatore.ultimo:04d}'


class StatoRichiesta(models.TextChoices):
    BOZZA = 'BOZZA', 'Bozza'
    INVIATA = 'INVIATA', 'Inviata'
    PRESA_IN_CARICO = 'PRESA_IN_CARICO', 'Presa in carico'
    REFERTATA = 'REFERTATA', 'Chiuso con risposta'
    NON_REFERTABILE = 'NON_REFERTABILE', 'Chiuso senza risposta'
    DECLINATA = 'DECLINATA', 'Declinata'
    ANNULLATA = 'ANNULLATA', 'Annullata'


STATI_CHIUSI = (StatoRichiesta.REFERTATA, StatoRichiesta.NON_REFERTABILE,
                StatoRichiesta.DECLINATA, StatoRichiesta.ANNULLATA)


class Richiesta(models.Model):
    codice = models.CharField(max_length=15, unique=True, editable=False)
    tipo_esame = models.CharField(max_length=10, choices=TipoEsame.choices, db_index=True)
    richiedente = models.ForeignKey(Richiedente, on_delete=models.PROTECT, related_name='richieste')
    clinica = models.ForeignKey(
        Clinica, on_delete=models.PROTECT, null=True, blank=True, related_name='richieste',
        help_text='Vuota se chiede un libero professionista.')
    refertatore = models.ForeignKey(
        Refertatore, on_delete=models.PROTECT, null=True, blank=True, related_name='richieste')
    # «Nessuna preferenza» (TC3-10): il collega non sceglie, il caso parte
    # senza consulente e la Gestione lo affida. Resta vero anche dopo
    # l'affidamento: il prezzo e' quello di listino (scelta di Andre del 7/12).
    senza_preferenza = models.BooleanField(default=False)
    urgenza = models.BooleanField(default=False)
    stato = models.CharField(
        max_length=20, choices=StatoRichiesta.choices, default=StatoRichiesta.BOZZA, db_index=True)
    inviata_incompleta = models.BooleanField(
        default=False,
        help_text='Inviata senza tutte le proiezioni consigliate, con presa d\'atto del richiedente.')
    con_riserva = models.BooleanField(
        default=False,
        help_text='Presa in carico con riserva: l\'esperto ha chiesto integrazioni.')

    quesito = models.TextField(blank=True, help_text='Cosa si chiede al collega.')
    anamnesi = models.TextField(blank=True)
    terapia = models.TextField(blank=True, help_text='Terapia in corso.')
    motivo_esame = models.CharField(max_length=200, blank=True)

    creata_il = models.DateTimeField(auto_now_add=True)
    inviata_il = models.DateTimeField(null=True, blank=True)
    presa_in_carico_il = models.DateTimeField(null=True, blank=True)
    chiusa_il = models.DateTimeField(null=True, blank=True)
    risposta_letta_il = models.DateTimeField(
        null=True, blank=True,
        help_text='Quando chi ha chiesto ha aperto il caso chiuso con la risposta: sotto, «Nuovo» nei suoi casi.')
    motivo_rifiuto = models.TextField(blank=True)
    # Riapertura di un caso firmato (12/12/2026): NON e' uno stato. Il caso
    # resta REFERTATA (prestazione, versioni e PDF non si toccano) e questi
    # due campi dicono che l'esperto ci sta rimettendo mano; si svuotano
    # alla firma della versione successiva (Referto.rettifica).
    riaperta_il = models.DateTimeField(null=True, blank=True)
    motivo_riapertura = models.TextField(blank=True)

    class Meta:
        verbose_name = 'Richiesta di consulto'
        verbose_name_plural = 'Richieste di consulto'
        ordering = ['-creata_il']

    def __str__(self):
        return f'{self.codice} — {self.get_tipo_esame_display()} ({self.get_stato_display()})'

    # Tono della pillola di stato (.pill-stato--<tono> di vetway-ui): la
    # semantica sta qui, accanto agli stati, non sparsa nei template.
    TONO_STATO = {
        'BOZZA': '',                    # neutro
        'INVIATA': 'corso',
        'PRESA_IN_CARICO': 'attesa',
        'REFERTATA': 'ok',
        'ANNULLATA': 'chiusa',
        'DECLINATA': 'errore',
        'NON_REFERTABILE': 'errore',
    }

    @property
    def tono_stato(self):
        if self.riaperta:
            return 'corso'
        return self.TONO_STATO.get(self.stato, '')

    @property
    def riaperta(self):
        """Firmato e poi riaperto dall'esperto: in attesa della versione nuova."""
        return self.stato == StatoRichiesta.REFERTATA and self.riaperta_il is not None

    @property
    def lessico(self):
        """Le parole di questo caso (consulti/lessico.py): «referto» e
        «refertatore» per ECG e Holter, «consulto» e «consulente» per l'eco.
        Le pagine chiedono qui, non scrivono le parole a mano."""
        from . import lessico
        return lessico.per_tipo(self.tipo_esame)

    @property
    def stato_leggibile(self):
        """Lo stato come lo legge una persona: i due stati finali cambiano
        parola col tipo di esame («Refertato» / «Consulto emesso»), gli altri
        sono l'etichetta di sempre. Nel database le etichette dei due stati
        sono neutre («Chiuso con/senza risposta»): servono solo a chi filtra."""
        if self.riaperta:
            return 'Riaperto'
        if self.stato == StatoRichiesta.REFERTATA:
            return self.lessico.emesso
        if self.stato == StatoRichiesta.NON_REFERTABILE:
            return self.lessico.non_possibile
        if self.da_assegnare:
            return 'Da assegnare'
        return self.get_stato_display()

    @property
    def da_assegnare(self):
        """Inviato con «Nessuna preferenza» e non ancora affidato (TC3-10)."""
        return self.stato == StatoRichiesta.INVIATA and not self.refertatore_id and self.senza_preferenza

    @property
    def integrazione_in_attesa(self):
        """Preso in carico con un'integrazione aperta. Usa il prefetch
        `integrazioni_aperte` degli elenchi se c'e'."""
        if self.stato != StatoRichiesta.PRESA_IN_CARICO:
            return False
        aperte = getattr(self, 'integrazioni_aperte', None)
        return bool(aperte) if aperte is not None else self.integrazione_aperta() is not None

    @property
    def stato_consulente(self):
        """(parola, tono) dello stato per il consulente (SPEC v3, TC3-08):
        Nuovo, In lavorazione, Integrazione richiesta, poi l'esito."""
        if self.stato == StatoRichiesta.INVIATA:
            return 'Nuovo', 'corso'
        if self.stato == StatoRichiesta.PRESA_IN_CARICO:
            return ('Integrazione richiesta', 'attesa') if self.integrazione_in_attesa else ('In lavorazione', 'attesa')
        return self.stato_leggibile, self.tono_stato

    @property
    def titolo(self):
        """Come la ricorda un veterinario: «Luna · Ecocardiografia», non
        «TC-2026-0001». Il codice resta accanto, piccolo (fatture, telefono).
        Senza paziente (non dovrebbe capitare) si ripiega sul codice."""
        paziente = getattr(self, 'paziente', None)
        if paziente is None or not paziente.nome:
            return f'{self.codice} · {self.get_tipo_esame_display()}'
        return f'{paziente.nome} · {self.get_tipo_esame_display()}'

    def save(self, *args, **kwargs):
        if not self.codice:
            self.codice = ContatoreAnno.prossimo_codice(timezone.now().year)
        super().save(*args, **kwargs)

    def intestatario(self):
        """Chi va in testa al referto e alla fattura: la clinica, oppure il
        richiedente stesso se e' un libero professionista. Entrambi espongono
        `denominazione` e `dati_fatturazione_predefiniti`."""
        return self.clinica if self.clinica_id else self.richiedente

    # ── Audit ──────────────────────────────────────────────────────────

    def registra(self, azione, utente=None, **dettaglio):
        return EventoAudit.objects.create(
            richiesta=self, utente=utente, azione=azione, dettaglio=dettaglio)

    # ── Transizioni ────────────────────────────────────────────────────

    def _pretendi_stato(self, *ammessi):
        if self.stato not in ammessi:
            raise TransizioneNonValida(
                f'La richiesta {self.codice} e\' «{self.get_stato_display()}»: '
                f'operazione non ammessa.')

    def invia(self, utente=None):
        """Manda il caso all'esperto.

        Cio' che manca e non blocca (per l'eco tutto: proiezioni di base e
        PDF delle misure, SPEC_teleconsulto_v3 del 5/12/2026) non ferma
        l'invio e non chiede nessuna presa d'atto: il caso parte segnato
        `inviata_incompleta` e l'elenco di cosa mancava resta nell'audit.
        """
        from . import regole
        self._pretendi_stato(StatoRichiesta.BOZZA)
        motivo = regole.perche_non_puoi_inviare(self)
        if motivo:
            raise TransizioneNonValida(motivo)
        mancanti = regole.consigliati_mancanti(self)
        self.stato = StatoRichiesta.INVIATA
        self.inviata_il = timezone.now()
        self.inviata_incompleta = bool(mancanti)
        self.save(update_fields=['stato', 'inviata_il', 'inviata_incompleta'])
        self.registra('INVIATA', utente, refertatore=self.refertatore_id,
                      incompleta=bool(mancanti), mancanti=[m.etichetta for m in mancanti])
        # L'archivio pazienti si riempie qui, non da una pagina a parte:
        # cio' che e' stato inviato e' cio' che vale (consulti/anagrafica.py).
        from . import anagrafica
        anagrafica.registra(self)

    def prendi_in_carico(self, refertatore, utente=None, riserva=False, motivo_riserva='',
                         proiezioni=(), altri=()):
        """`riserva=True`: l'esperto accetta un esame che non e' completo e
        dice cosa gli serve (`motivo_riserva`, oppure le proiezioni da
        aggiungere: vedi chiedi_integrazione). Il caso resta suo, segnato
        «con riserva», e nasce un'Integrazione aperta che riapre il
        caricamento al richiedente."""
        self._pretendi_stato(StatoRichiesta.INVIATA)
        if not refertatore.referta(self.tipo_esame):
            raise TransizioneNonValida(
                f'{refertatore} non e\' referente per {self.get_tipo_esame_display()}.')
        if riserva and not (motivo_riserva or '').strip() and not proiezioni and not any(altri):
            raise TransizioneNonValida(
                'Per accettare con riserva scrivi cosa manca o cosa rifare: lo legge chi ha chiesto.')
        self.refertatore = refertatore
        self.stato = StatoRichiesta.PRESA_IN_CARICO
        self.presa_in_carico_il = timezone.now()
        self.con_riserva = bool(riserva)
        self.save(update_fields=['refertatore', 'stato', 'presa_in_carico_il', 'con_riserva'])
        self.registra('PRESA_IN_CARICO', utente or refertatore.user,
                      refertatore=refertatore.id, riserva=bool(riserva))
        if riserva:
            return self.chiedi_integrazione(motivo_riserva, utente or refertatore.user,
                                            proiezioni=proiezioni, altri=altri)
        return None

    # ── Integrazioni: cosa l'esperto chiede in piu' ──────────────────

    def chiedi_integrazione(self, testo, utente=None, proiezioni=(), altri=()):
        """L'esperto chiede altri file o un esame rifatto. Finche' e' aperta,
        il richiedente puo' caricare sul caso gia' inviato (`apre_al_caricamento`).

        Per l'eco puo' chiedere anche delle righe (eco/righe.py: chiedi):
        `proiezioni` id del catalogo, `altri` testi «Altro». Il testo allora
        e' facoltativo: l'integrazione elenca le righe e poi le note."""
        self._pretendi_stato(StatoRichiesta.PRESA_IN_CARICO)
        testo = (testo or '').strip()
        altri = [a.strip() for a in altri if (a or '').strip()]
        chiede_righe = bool(proiezioni or altri) and self.tipo_esame == TipoEsame.ECO
        if not testo and not chiede_righe:
            raise TransizioneNonValida('Scrivi che cosa serve: la frase arriva a chi ha chiesto il consulto.')
        from django.db import transaction
        with transaction.atomic():
            integrazione = Integrazione.objects.create(richiesta=self, testo=testo or '-',
                                                       chiesta_da=self.refertatore)
            if chiede_righe:
                from eco import righe
                try:
                    nomi = righe.chiedi(self, integrazione, utente, proiezioni, altri)
                except righe.RigaNonValida as e:
                    raise TransizioneNonValida(str(e))
                if nomi:
                    elenco = Integrazione.PREFISSO_RIGHE + '; '.join(nomi) + '.'
                    integrazione.testo = f'{elenco}\n{testo}' if testo else elenco
                    integrazione.save(update_fields=['testo'])
                elif not testo:
                    raise TransizioneNonValida('Le proiezioni scelte ci sono gia\' nel caso: scrivi cosa serve.')
        self.registra('INTEGRAZIONE_CHIESTA', utente, integrazione=integrazione.id,
                      testo=integrazione.testo[:300])
        return integrazione

    @property
    def risposta_il(self):
        """Quando e' arrivata l'ultima risposta: la firma (o rettifica) del
        referto, oppure la chiusura senza risposta. None se il caso non e'
        chiuso con una risposta."""
        if self.stato == StatoRichiesta.REFERTATA:
            referto = getattr(self, 'referto', None)
            return getattr(referto, 'firmato_il', None) or self.chiusa_il
        if self.stato == StatoRichiesta.NON_REFERTABILE:
            return self.chiusa_il
        return None

    @property
    def risposta_da_leggere(self):
        """«Nuovo» nei casi di chi ha chiesto (TC3-04): c'e' una risposta e
        non l'ha ancora aperta, o il referto e' stato rettificato dopo."""
        arrivata = self.risposta_il
        return bool(arrivata) and (self.risposta_letta_il is None or self.risposta_letta_il < arrivata)

    def segna_risposta_letta(self):
        if self.risposta_da_leggere:
            self.risposta_letta_il = timezone.now()
            Richiesta.objects.filter(pk=self.pk).update(risposta_letta_il=self.risposta_letta_il)

    def integrazione_aperta(self):
        return self.integrazioni.filter(evasa_il__isnull=True).order_by('-chiesta_il').first()

    def evadi_integrazioni(self, utente=None):
        """Il richiedente dichiara di aver caricato cio' che serviva: le
        richieste aperte si chiudono e il caricamento si richiude."""
        aperte = list(self.integrazioni.filter(evasa_il__isnull=True))
        if not aperte:
            return 0
        adesso = timezone.now()
        for i in aperte:
            i.evasa_il = adesso
            i.save(update_fields=['evasa_il'])
        self.registra('INTEGRAZIONE_EVASA', utente, quante=len(aperte))
        return len(aperte)

    def _chiudi_integrazioni_superate(self, utente=None):
        """Il caso si chiude (firma, o «non refertabile») con una richiesta
        di integrazione ancora aperta: l'esperto ha deciso di fare senza.
        La richiesta si chiude da sola, senno' chi ha chiesto resta con
        «carica quello che serve» su un caso finito (collaudo del 12/12/2026)."""
        aperte = self.integrazioni.filter(evasa_il__isnull=True)
        quante = aperte.count()
        if quante:
            aperte.update(evasa_il=timezone.now())
            self.registra('INTEGRAZIONE_SUPERATA', utente, quante=quante)
        return quante

    @property
    def apre_al_caricamento(self):
        """Il richiedente puo' aggiungere file: in bozza sempre, dopo l'invio
        solo se c'e' un'integrazione aperta. Non rende modificabile il resto
        del caso (paziente, esame, esperto): quello resta `modificabile`."""
        # Anche INVIATA: un caso rilasciato con l'integrazione ancora aperta
        # (succedeva prima del 5/12/2026, TC-2026-0004) aspetta lo stesso i file.
        return self.modificabile or bool(
            (self.stato in (StatoRichiesta.PRESA_IN_CARICO, StatoRichiesta.INVIATA) or self.riaperta)
            and self.integrazione_aperta())

    # ── Riapertura di un caso firmato ────────────────────────────────

    def riapri(self, motivo, utente=None, con_file=False):
        """L'esperto riapre un caso che ha firmato (firmato per sbaglio, o
        il materiale che aveva chiesto e' arrivato dopo). Il caso resta
        REFERTATA: il referto firmato resta leggibile «in revisione» e la
        firma successiva e' la versione n+1 (Referto.rettifica), senza una
        prestazione nuova. Con `con_file` si apre anche un'integrazione,
        cosi' chi ha chiesto puo' caricare. Ritorna l'integrazione o None."""
        self._pretendi_stato(StatoRichiesta.REFERTATA)
        if self.riaperta:
            raise TransizioneNonValida(f'Il caso {self.codice} e\' gia\' riaperto.')
        motivo = (motivo or '').strip()
        if not motivo:
            raise TransizioneNonValida('Scrivi perche\' riapri il caso: lo legge chi l\'ha chiesto.')
        from django.db import transaction
        with transaction.atomic():
            self.riaperta_il = timezone.now()
            self.motivo_riapertura = motivo
            self.save(update_fields=['riaperta_il', 'motivo_riapertura'])
            self.registra('RIAPERTA', utente, motivo=motivo, con_file=bool(con_file))
            integrazione = None
            if con_file:
                integrazione = Integrazione.objects.create(richiesta=self, testo=motivo,
                                                           chiesta_da=self.refertatore)
            referto = getattr(self, 'referto', None)
            if referto is not None and not (referto.motivo_rettifica or '').strip():
                # Il motivo della versione nuova parte da qui: l'esperto lo puo' cambiare.
                referto.motivo_rettifica = f'Caso riaperto: {motivo}'
                referto.save(update_fields=['motivo_rettifica', 'aggiornato_il'])
        return integrazione

    def chiudi_riapertura(self, utente=None):
        """Chiamata da Referto.rettifica(): la versione nuova chiude la
        riapertura e le integrazioni rimaste aperte."""
        if self.riaperta_il is None:
            return False
        self.riaperta_il = None
        self.save(update_fields=['riaperta_il'])
        self._chiudi_integrazioni_superate(utente)
        return True

    def rilascia_presa_in_carico(self, utente=None, motivo=''):
        """Torna INVIATA: il refertatore resta indicato, ma il caso e' di
        nuovo aperto. Lo usa anche sorveglia_consulti per le prese in carico
        dimenticate."""
        self._pretendi_stato(StatoRichiesta.PRESA_IN_CARICO)
        self.stato = StatoRichiesta.INVIATA
        self.presa_in_carico_il = None
        self.save(update_fields=['stato', 'presa_in_carico_il'])
        self.registra('RILASCIATA', utente, motivo=motivo)

    def declina(self, motivo, utente=None):
        self._pretendi_stato(StatoRichiesta.INVIATA, StatoRichiesta.PRESA_IN_CARICO)
        if not (motivo or '').strip():
            raise TransizioneNonValida('Per declinare serve un motivo: lo legge chi ha chiesto.')
        self.stato = StatoRichiesta.DECLINATA
        self.motivo_rifiuto = motivo.strip()
        self.chiusa_il = timezone.now()
        self.save(update_fields=['stato', 'motivo_rifiuto', 'chiusa_il'])
        self.registra('DECLINATA', utente, motivo=self.motivo_rifiuto)

    def riassegna(self, refertatore, utente=None):
        """Un caso declinato torna a chi l'ha chiesto, che lo gira a un altro
        esperto: stesso codice, stessi allegati, di nuovo INVIATA. Il motivo
        del rifiuto resta nell'audit. Una bozza di referto non firmata del
        collega che ha declinato si butta: il nuovo esperto parte da zero."""
        from . import regole
        self._pretendi_stato(StatoRichiesta.DECLINATA)
        motivo = regole.perche_non_puoi_riassegnare(self, refertatore)
        if motivo:
            raise TransizioneNonValida(motivo)
        precedente = self.refertatore_id
        bozza = getattr(self, 'referto', None)
        if bozza is not None and not bozza.firmato:
            bozza.delete()
        self.refertatore = refertatore
        self.stato = StatoRichiesta.INVIATA
        self.inviata_il = timezone.now()
        self.presa_in_carico_il = None
        self.chiusa_il = None
        self.motivo_rifiuto = ''
        self.save(update_fields=['refertatore', 'stato', 'inviata_il', 'presa_in_carico_il', 'chiusa_il',
                                 'motivo_rifiuto'])
        self.registra('RIASSEGNATA', utente, da=precedente, refertatore=refertatore.id)

    def segna_non_refertabile(self, motivo, utente=None):
        self._pretendi_stato(StatoRichiesta.PRESA_IN_CARICO)
        if not (motivo or '').strip():
            raise TransizioneNonValida('Serve il motivo per cui il caso non e\' refertabile.')
        self.stato = StatoRichiesta.NON_REFERTABILE
        self.motivo_rifiuto = motivo.strip()
        self.chiusa_il = timezone.now()
        self.save(update_fields=['stato', 'motivo_rifiuto', 'chiusa_il'])
        self.registra('NON_REFERTABILE', utente, motivo=self.motivo_rifiuto)
        self._chiudi_integrazioni_superate(utente)

    def annulla(self, utente=None):
        """Solo chi ha chiesto annulla, e solo prima che qualcuno ci lavori."""
        self._pretendi_stato(StatoRichiesta.BOZZA, StatoRichiesta.INVIATA)
        self.stato = StatoRichiesta.ANNULLATA
        self.chiusa_il = timezone.now()
        self.save(update_fields=['stato', 'chiusa_il'])
        self.registra('ANNULLATA', utente)

    # ── Emergenze: solo dalla Gestione ────────────────────────────────

    STATI_SPOSTABILI = (StatoRichiesta.INVIATA, StatoRichiesta.PRESA_IN_CARICO, StatoRichiesta.DECLINATA)

    def sposta_da_gestione(self, refertatore, motivo, utente):
        """La gestione affida un caso aperto a un altro esperto: quello
        assegnato si e' ammalato, non risponde, o il caso non era il suo.

        Da INVIATA, PRESA_IN_CARICO o DECLINATA si torna INVIATA al nuovo
        esperto, con il tempo di risposta che riparte da adesso (anche il
        sollecito, che guarda `inviata_il`). Valgono le stesse regole di chi
        sceglie l'esperto: referente per quel tipo. Una bozza di referto non firmata del collega
        precedente si butta, come nella riassegnazione.

        Il motivo e' obbligatorio e resta nell'audit: e' l'unica traccia del
        perche' qualcuno ha tolto un caso a un collega.
        """
        self._pretendi_stato(*self.STATI_SPOSTABILI)
        if not (motivo or '').strip():
            raise TransizioneNonValida('Serve un motivo: resta scritto nella storia del caso.')
        if refertatore is None:
            raise TransizioneNonValida('Scegli l\'esperto a cui affidare il caso.')
        if refertatore.pk == self.refertatore_id and self.stato != StatoRichiesta.DECLINATA:
            raise TransizioneNonValida(f'Il caso e\' gia\' di {refertatore}.')
        if not refertatore.referta(self.tipo_esame):
            raise TransizioneNonValida(
                f'{refertatore} non e\' referente per {self.get_tipo_esame_display()}.')
        precedente = self.refertatore_id
        bozza = getattr(self, 'referto', None)
        if bozza is not None and not bozza.firmato:
            bozza.delete()
        self.refertatore = refertatore
        self.stato = StatoRichiesta.INVIATA
        self.inviata_il = timezone.now()
        self.presa_in_carico_il = None
        self.chiusa_il = None
        self.motivo_rifiuto = ''
        self.save(update_fields=['refertatore', 'stato', 'inviata_il', 'presa_in_carico_il', 'chiusa_il',
                                 'motivo_rifiuto'])
        self.registra('SPOSTATA_DA_GESTIONE', utente, da=precedente, refertatore=refertatore.id,
                      motivo=motivo.strip())
        return precedente

    def annulla_da_gestione(self, motivo, utente):
        """La gestione chiude un caso che non deve andare avanti (inviato per
        sbaglio, paziente morto, richiedente che chiama per ritirarlo quando
        l'esperto ci sta gia' lavorando). Nessuna prestazione: non c'e' un
        referto firmato. Il motivo arriva per email a chi ha chiesto."""
        self._pretendi_stato(*self.STATI_SPOSTABILI)
        if not (motivo or '').strip():
            raise TransizioneNonValida('Serve un motivo: lo legge chi ha chiesto il consulto.')
        self.stato = StatoRichiesta.ANNULLATA
        self.chiusa_il = timezone.now()
        self.save(update_fields=['stato', 'chiusa_il'])
        self.registra('ANNULLATA_DA_GESTIONE', utente, motivo=motivo.strip())

    def segna_refertata(self, utente=None):
        """Chiamata da Referto.firma(): non si referta da fuori."""
        self._pretendi_stato(StatoRichiesta.PRESA_IN_CARICO)
        self.stato = StatoRichiesta.REFERTATA
        self.chiusa_il = timezone.now()
        self.save(update_fields=['stato', 'chiusa_il'])
        self.registra('REFERTATA', utente)
        self._chiudi_integrazioni_superate(utente)

    @property
    def chiusa(self):
        return self.stato in STATI_CHIUSI

    @property
    def modificabile(self):
        return self.stato == StatoRichiesta.BOZZA


class Specie(models.TextChoices):
    """Solo cane e gatto (collaudo dell'11/09/2026): il portale e' di
    cardiologia dei piccoli animali, «Altro» non serviva a nessuno."""
    CANE = 'CANE', 'Cane'
    GATTO = 'GATTO', 'Gatto'


class Sesso(models.TextChoices):
    M = 'M', 'Maschio'
    MC = 'MC', 'Maschio castrato'
    F = 'F', 'Femmina'
    FS = 'FS', 'Femmina sterilizzata'
    ND = 'ND', 'Non noto'


class PazienteArchivio(models.Model):
    """L'anagrafica: lo stesso animale fra una richiesta e l'altra (05/11/2026).

    Serve a non riscrivere Luna da zero ogni volta. NON sostituisce il
    `Paziente` della richiesta, che resta la fotografia di quel giorno (il
    peso, l'eta', il proprietario di allora: e' cio' che va sul referto).
    Qui stanno solo i dati che da un esame all'altro non cambiano, e il
    **peso non c'e' di proposito**: precompilarlo in silenzio vorrebbe dire
    firmare indici normalizzati su un peso vecchio.

    ## Di chi e' l'archivio (deciso con Andre il 05/11/2026)

    Della clinica: Luna inserita da un collega la ritrova chi apre la
    richiesta dopo, come la cartella di carta. Un libero professionista ha
    il suo (`clinica` nulla, `richiedente` lui). Gli elenchi dei casi
    restano per utente: cambia solo l'anagrafica. Lo scope si chiede sempre
    a `consulti.anagrafica.archivio_di`, non filtrando a mano.

    ## Si riempie da solo, all'invio

    Nessuna pagina «aggiungi paziente»: `Richiesta.invia()` chiama
    `anagrafica.registra`, che aggiorna la voce o la crea. Una bozza
    abbandonata non lascia niente in archivio, e l'ultimo caso inviato e'
    quello che vince: se il collega corregge la razza, la correzione resta.
    `chiave` (nome + specie + cognome del proprietario normalizzati,
    `consulti/nomi.py`) e' dove si riconosce lo stesso animale, e l'unicita'
    e' nel database, non nel codice.
    """

    # Clinica e richiedente come sulla Richiesta: clinica nulla = libero
    # professionista. CASCADE e non PROTECT perche' l'archivio e' un dato
    # derivato dai casi: una clinica senza casi (le richieste la PROTECT-ano)
    # si cancella portandosi via la sua anagrafica.
    clinica = models.ForeignKey(Clinica, on_delete=models.CASCADE, null=True, blank=True,
                                related_name='pazienti')
    richiedente = models.ForeignKey(Richiedente, on_delete=models.CASCADE, related_name='pazienti_archivio',
                                    help_text='Chi ha inserito il paziente per primo.')
    nome = models.CharField(max_length=100)
    specie = models.CharField(max_length=10, choices=Specie.choices, default=Specie.CANE)
    razza = models.CharField(max_length=100, blank=True)
    sesso = models.CharField(max_length=2, choices=Sesso.choices, default=Sesso.ND)
    data_nascita = models.DateField(null=True, blank=True)
    eta_testo = models.CharField(max_length=30, blank=True, help_text='Es. «8 anni», se la data non e\' nota.')
    eta_dal = models.DateField(
        null=True, blank=True,
        help_text='Quando l\'eta\' in anni e\' stata scritta: passato un po\' di tempo non si precompila piu\'.')
    cognome_proprietario = models.CharField(max_length=100, blank=True)
    chiave = models.CharField(max_length=220, editable=False, db_index=True)
    creato_il = models.DateTimeField(auto_now_add=True)
    visto_il = models.DateTimeField(null=True, blank=True, help_text='Ultimo caso inviato per questo paziente.')

    class Meta:
        verbose_name = 'Paziente in archivio'
        verbose_name_plural = 'Archivio pazienti'
        ordering = ['nome', 'cognome_proprietario']
        constraints = [
            models.UniqueConstraint(fields=['clinica', 'chiave'], condition=models.Q(clinica__isnull=False),
                                    name='un_paziente_per_clinica'),
            models.UniqueConstraint(fields=['richiedente', 'chiave'], condition=models.Q(clinica__isnull=True),
                                    name='un_paziente_per_richiedente'),
        ]

    def __str__(self):
        return f'{self.nome}{" " + self.cognome_proprietario if self.cognome_proprietario else ""}'

    def save(self, *args, **kwargs):
        from .nomi import chiave_archivio, maiuscole_nome
        self.nome = maiuscole_nome(self.nome)
        self.cognome_proprietario = maiuscole_nome(self.cognome_proprietario)
        self.chiave = chiave_archivio(self.nome, self.specie, self.cognome_proprietario)
        super().save(*args, **kwargs)

    @property
    def descrizione(self):
        """«Cane, Labrador» o «Gatto»: la riga sotto il nome nell'elenco."""
        return f'{self.get_specie_display()}{", " + self.razza if self.razza else ""}'


class Paziente(models.Model):
    """I dati del paziente **su questa richiesta**: la fotografia del giorno
    dell'esame, non una scheda da aggiornare. Lo stesso cane su due richieste
    sono due Paziente, perche' il peso, l'eta' e a volte il proprietario
    cambiano, e sul referto va cio' che era vero allora.

    Dal 05/11/2026 la fotografia punta anche alla voce di
    `PazienteArchivio`, l'anagrafica della clinica da cui il passo 1 si
    precompila (`consulti/anagrafica.py`): `archivio` nullo vuol dire un
    caso vecchio o una bozza mai inviata."""

    richiesta = models.OneToOneField(Richiesta, on_delete=models.CASCADE, related_name='paziente')
    archivio = models.ForeignKey(
        PazienteArchivio, on_delete=models.SET_NULL, null=True, blank=True, related_name='pazienti',
        help_text='La voce dell\'anagrafica da cui arriva (e che l\'invio aggiorna).')
    nome = models.CharField(max_length=100)
    specie = models.CharField(max_length=10, choices=Specie.choices, default=Specie.CANE)
    razza = models.CharField(max_length=100, blank=True)
    sesso = models.CharField(max_length=2, choices=Sesso.choices, default=Sesso.ND)
    data_nascita = models.DateField(null=True, blank=True)
    eta_testo = models.CharField(max_length=30, blank=True, help_text='Es. «8 anni», se la data non e\' nota.')
    peso_kg = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    cognome_proprietario = models.CharField(max_length=100, blank=True)

    class Meta:
        verbose_name = 'Paziente'
        verbose_name_plural = 'Pazienti'

    def __str__(self):
        return f'{self.nome} ({self.get_specie_display()}{", " + self.razza if self.razza else ""})'

    def save(self, *args, **kwargs):
        # «luna» -> «Luna», «de simone» -> «De Simone»; «McDonald» resta com'e' (consulti/nomi.py).
        from .nomi import maiuscole_nome
        self.nome = maiuscole_nome(self.nome)
        self.cognome_proprietario = maiuscole_nome(self.cognome_proprietario)
        super().save(*args, **kwargs)


class CategoriaAllegato(models.TextChoices):
    ECG_PDF = 'ECG_PDF', 'Tracciato ECG (PDF)'
    ECG_IMMAGINE = 'ECG_IMMAGINE', 'Tracciato ECG (immagine)'
    HOLTER_REFERTO = 'HOLTER_REFERTO', 'Referto Holter dell\'apparecchio'
    HOLTER_FILE = 'HOLTER_FILE', 'File grezzo Holter'
    ECO_REFERTO_PDF = 'ECO_REFERTO_PDF', 'Referto ecografo (PDF)'
    ECO_STATICA = 'ECO_STATICA', 'Immagine eco statica'
    ECO_CLIP = 'ECO_CLIP', 'Clip eco'
    ALTRO = 'ALTRO', 'Altro'


class StatoAllegato(models.TextChoices):
    """CARICATO: il file e' quello arrivato (un PDF, un'immagine, o una clip
    che ffmpeg non ha saputo convertire). DA_CONVERTIRE: una clip eco in coda
    per `manage.py converti_clip` (il cron, ogni minuto). TRANSCODIFICATO:
    convertita in MP4 leggero, con la fascia oscurata."""
    CARICATO = 'CARICATO', 'Caricato'
    DA_CONVERTIRE = 'DA_CONVERTIRE', 'Da convertire'
    TRANSCODIFICATO = 'TRANSCODIFICATO', 'Transcodificato'
    SCARTATO = 'SCARTATO', 'Scartato'


def percorso_allegato(allegato, nome):
    """allegati/2026/TC-2026-0042/<nome>: si ritrova a mano e non collide
    fra richieste. Il nome originale sta nel campo, non nel percorso."""
    base, ext = os.path.splitext(nome)
    ext = ext.lower()[:10]
    codice = allegato.richiesta.codice
    anno = codice.split('-')[1]
    return f'allegati/{anno}/{codice}/{allegato.categoria.lower()}_{timezone.now():%H%M%S%f}{ext}'


def percorso_anteprima(allegato, nome):
    """Accanto agli allegati della richiesta, in anteprime/: sempre JPEG."""
    codice = allegato.richiesta.codice
    anno = codice.split('-')[1]
    return f'allegati/{anno}/{codice}/anteprime/{timezone.now():%H%M%S%f}.jpg'


class Allegato(models.Model):
    richiesta = models.ForeignKey(Richiesta, on_delete=models.CASCADE, related_name='allegati')
    categoria = models.CharField(max_length=20, choices=CategoriaAllegato.choices, db_index=True)
    file = models.FileField(upload_to=percorso_allegato, max_length=300)
    nome_originale = models.CharField(max_length=255, blank=True)
    dimensione = models.PositiveBigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True, db_index=True)
    mime = models.CharField(max_length=100, blank=True)
    stato = models.CharField(max_length=20, choices=StatoAllegato.choices, default=StatoAllegato.CARICATO)
    caricato_da = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    caricato_il = models.DateTimeField(auto_now_add=True)
    # Miniatura JPEG (lato lungo al massimo 800 px): per un filmato il
    # fotogramma a meta' durata, per un'immagine l'immagine ridotta. La fa il
    # browser mentre carica; se non c'e' la fa il server (consulti/anteprime.py:
    # Pillow per le immagini, ffmpeg per i filmati se installato). Serve allo
    # smistamento automatico dell'eco e agli elenchi dei file: `url_anteprima`.
    anteprima = models.ImageField(upload_to=percorso_anteprima, blank=True, max_length=300)
    # Com'era il filmato quando e' arrivato, misurato con ffprobe prima della
    # transcodifica (eco/transcodifica.py: misura). Restano vuoti dove ffprobe
    # non c'e' (il Mac di sviluppo) o per cio' che filmato non e'.
    durata_s = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True,
        help_text='Durata del filmato in secondi, com\'e\' arrivato.')
    # Le pagine del PDF di un ECG o del referto Holter (consulti/pdf_esame.py),
    # contate con pdfinfo al caricamento. Vuoto per tutto il resto.
    pagine = models.PositiveSmallIntegerField(null=True, blank=True)
    codec = models.CharField(
        max_length=30, blank=True,
        help_text='Codec del filmato originale (mp4v e msmpeg4v3 dal Mindray, '
                  'ancora da scoprire per gli altri ecografi).')

    class Meta:
        verbose_name = 'Allegato'
        verbose_name_plural = 'Allegati'
        ordering = ['caricato_il']

    def __str__(self):
        return f'{self.richiesta.codice} — {self.get_categoria_display()} — {self.nome_originale or self.file.name}'

    @property
    def url_anteprima(self):
        """L'indirizzo della miniatura (view protetta, stessi permessi del
        file: core.views_media.anteprima_allegato), o None se non c'e'."""
        if not self.anteprima:
            return None
        from django.urls import reverse
        return reverse('anteprima_allegato', args=[self.pk])

    @property
    def avviso_durata(self):
        """La frase dell'avviso per una clip eco fuori da ECO_CLIP_SECONDI_MIN-
        MAX, o '' se va bene, se non e' una clip o se ffprobe non l'ha
        misurata. Non blocca niente: la pagina lo dice e basta (5/12/2026)."""
        if self.categoria != CategoriaAllegato.ECO_CLIP or not self.durata_s:
            return ''
        durata = float(self.durata_s)
        minimo, massimo = settings.ECO_CLIP_SECONDI_MIN, settings.ECO_CLIP_SECONDI_MAX
        if durata < minimo:
            return (f"Piu' corta di {minimo} secondi: al collega potrebbero mancare dei battiti. "
                    f"Se puoi, allunga la clip sull'ecografo. Si invia lo stesso.")
        if durata > massimo:
            return f"Piu' lunga di {massimo} secondi: pesa di piu', ma si invia lo stesso."
        return ''

    @property
    def genere(self):
        """Come lo mostra il visore: 'pdf', 'immagine', 'video' o 'altro'
        (quest'ultimo solo da scaricare). Prima il MIME dichiarato, poi
        l'estensione del file salvato (la transcodifica cambia in .mp4)."""
        mime = (self.mime or '').lower()
        if not mime or mime == 'application/octet-stream':
            mime = (mimetypes.guess_type(self.file.name or self.nome_originale or '')[0] or '').lower()
        if mime == 'application/pdf':
            return 'pdf'
        if mime.startswith('image/') and mime not in ('image/tiff', 'image/x-tiff'):
            return 'immagine'
        if mime in ('video/mp4', 'video/webm', 'video/ogg', 'video/quicktime'):
            return 'video'
        return 'altro'

    @classmethod
    def da_upload(cls, richiesta, file_caricato, categoria, utente=None, *, nome=None, mime=None,
                  impronta=None, **dettaglio_audit):
        """Crea un allegato da un UploadedFile (o da un File gia' su disco,
        come alla fine del caricamento a pezzi) calcolando impronta e
        dimensione in un solo passaggio, prima che il file finisca nello
        storage. `impronta` si passa quando e' gia' stata verificata;
        `dettaglio_audit` finisce nell'evento ALLEGATO_CARICATO."""
        if impronta is None:
            digest = hashlib.sha256()
            for blocco in file_caricato.chunks():
                digest.update(blocco)
            file_caricato.seek(0)
            impronta = digest.hexdigest()
        nome = nome or getattr(file_caricato, 'name', '') or ''
        mime = (mime or getattr(file_caricato, 'content_type', '') or mimetypes.guess_type(nome)[0] or '')
        if mime == 'application/octet-stream':
            mime = mimetypes.guess_type(nome)[0] or mime
        allegato = cls(richiesta=richiesta, categoria=categoria, nome_originale=os.path.basename(nome)[:255],
                       dimensione=file_caricato.size, sha256=impronta, mime=mime[:100],
                       caricato_da=utente)
        allegato.file.save(os.path.basename(nome) or 'allegato', file_caricato, save=True)
        richiesta.registra('ALLEGATO_CARICATO', utente, allegato=allegato.id, categoria=categoria,
                           nome=allegato.nome_originale, **dettaglio_audit)
        return allegato


class Integrazione(models.Model):
    """Cosa l'esperto chiede in piu' su un caso gia' inviato.

    Nasce con l'accettazione con riserva (esame incompleto o mal eseguito) e
    si puo' ripetere durante la presa in carico. Finche' e' aperta
    (`evasa_il` vuoto) il richiedente puo' caricare file sul caso: e' l'unico
    caso in cui gli allegati di una richiesta partita cambiano ancora.

    Non e' uno stato della Richiesta: il caso resta PRESA_IN_CARICO e i tempi
    di risposta continuano a correre. Il flag `con_riserva` serve solo a far
    vedere a colpo d'occhio, negli elenchi, che l'esame non era completo.
    """

    richiesta = models.ForeignKey(Richiesta, on_delete=models.CASCADE, related_name='integrazioni')
    testo = models.TextField(help_text='Cosa manca o cosa va rifatto. Lo legge chi ha chiesto il consulto.')
    chiesta_da = models.ForeignKey('accounts.Refertatore', on_delete=models.SET_NULL, null=True,
                                   related_name='integrazioni_chieste')
    chiesta_il = models.DateTimeField(auto_now_add=True)
    evasa_il = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Richiesta di integrazione'
        verbose_name_plural = 'Richieste di integrazione'
        ordering = ['-chiesta_il']

    def __str__(self):
        stato = 'aperta' if self.evasa_il is None else 'evasa'
        return f'{self.richiesta.codice} — integrazione {stato} del {self.chiesta_il:%d/%m/%Y}'

    PREFISSO_RIGHE = 'Proiezioni da aggiungere: '

    @property
    def note(self):
        """Il testo senza la riga che elenca le proiezioni chieste (quelle si
        mostrano dalle righe, eco.models.RigaAggiunta.integrazione)."""
        righe = self.testo.split('\n', 1)
        if righe[0].startswith(self.PREFISSO_RIGHE):
            return righe[1].strip() if len(righe) > 1 else ''
        return '' if self.testo == '-' else self.testo

    @property
    def aperta(self):
        return self.evasa_il is None


class Commento(models.Model):
    """Un messaggio nel filo del caso (TC3-06, consulti/filo.py): tra chi ha
    chiesto e il consulente assegnato. Il nome resta «Commento» perche' la
    tabella c'era gia' (mai usata prima del 7/12/2026); nelle pagine e'
    «messaggio». Le richieste di integrazione stanno in `Integrazione` e
    compaiono nello stesso filo."""
    richiesta = models.ForeignKey(Richiesta, on_delete=models.CASCADE, related_name='commenti')
    autore = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    testo = models.TextField()
    allegato = models.ForeignKey(Allegato, on_delete=models.SET_NULL, null=True, blank=True)
    quando = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Commento'
        verbose_name_plural = 'Commenti'
        ordering = ['quando']

    def __str__(self):
        return f'{self.richiesta.codice} — {self.autore} — {self.quando:%d/%m/%Y %H:%M}'


class LetturaFilo(models.Model):
    """Fin dove una persona ha letto il filo di un caso: i messaggi degli
    altri arrivati dopo `letto_il` sono «nuovi» (pagina del caso, I miei casi,
    Casi ricevuti)."""
    richiesta = models.ForeignKey(Richiesta, on_delete=models.CASCADE, related_name='letture_filo')
    utente = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='letture_filo')
    letto_il = models.DateTimeField()

    class Meta:
        verbose_name = 'Lettura del filo'
        verbose_name_plural = 'Letture del filo'
        constraints = [models.UniqueConstraint(fields=['richiesta', 'utente'], name='lettura_filo_unica')]


class AuditNonModificabile(Exception):
    pass


class EventoAuditQuerySet(models.QuerySet):
    def delete(self):
        raise AuditNonModificabile('L\'audit non si cancella.')

    def update(self, **kwargs):
        raise AuditNonModificabile('L\'audit non si modifica.')


class EventoAudit(models.Model):
    richiesta = models.ForeignKey(Richiesta, on_delete=models.CASCADE, related_name='audit')
    utente = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    azione = models.CharField(max_length=40, db_index=True)
    dettaglio = models.JSONField(default=dict, blank=True)
    quando = models.DateTimeField(auto_now_add=True)

    objects = EventoAuditQuerySet.as_manager()

    class Meta:
        verbose_name = 'Evento di audit'
        verbose_name_plural = 'Eventi di audit'
        ordering = ['quando']

    def __str__(self):
        return f'{self.richiesta.codice} — {self.azione} — {self.quando:%d/%m/%Y %H:%M}'

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise AuditNonModificabile('Un evento di audit non si modifica: se ne scrive un altro.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AuditNonModificabile('L\'audit non si cancella.')
