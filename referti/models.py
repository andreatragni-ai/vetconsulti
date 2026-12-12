"""
Il referto del consulto.

## Due cose diverse: la copia di lavoro e le versioni firmate

`Referto` e' la copia di lavoro del refertatore: una per richiesta, la si
salva quante volte si vuole (a mano o in automatico ogni 30 secondi) e non
la vede nessun altro. Salvare NON firma mai.

`VersioneReferto` e' un'istantanea firmata: i testi di quel momento, chi
ha firmato, quando, il PDF. Nasce solo da due rotte esplicite:

- `Referto.firma()` — la prima firma. Qui succede tutto: la richiesta passa
  a REFERTATA, si scrive l'audit, si registra la prestazione nel registro
  (con i prezzi di quel giorno) e nasce la versione 1.
- `Referto.rettifica()` — dopo la firma il refertatore corregge la copia di
  lavoro, scrive il motivo e emette la versione n+1. La prestazione NON si
  duplica (e' la stessa consulenza), le versioni precedenti restano con il
  loro PDF, consultabili e scaricabili.

Chi ha chiesto vede SOLO le versioni firmate: una bozza di rettifica
salvata ma non emessa non esce dal portale.

## Il PDF dell'esame (solo Holter, 12/12/2026)

Chi referta un Holter riapre la registrazione con il suo software, che
stampa un PDF (conteggi, strisce, grafici): lo puo' allegare al referto
(`Referto.allega_pdf_esame`), facoltativo. Finche' e' sulla copia di
lavoro si sostituisce e si toglie; alla firma la versione ne prende il
riferimento (`VersioneReferto.pdf_esame`, lo stesso file, non una copia) e
da li' non cambia piu': per sostituirlo serve una rettifica, e ogni
versione tiene il suo. Un file a cui punta una versione firmata non si
cancella mai dal disco. Il testo del PDF non si legge (consulti/pdf_esame.py).

`classificazione` e' un JSON perche' cambia per esame: per l'ECG contiene
`rischio_anestesia`, per l'eco un domani lo stadio ACVIM. Le voci di ogni
tipo stanno in `referti/blocchi.py`, non in colonne: una colonna per esame
vorrebbe dire una migrazione a ogni esame nuovo.
"""

import logging
import os
import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from consulti.models import Richiesta
from core.tipi import TipoEsame

logger = logging.getLogger('referti')

CAMPI_TESTO = ('descrizione', 'conclusioni', 'raccomandazioni', 'classificazione')


class RefertoGiaFirmato(Exception):
    pass


class RefertoNonFirmabile(ValueError):
    """Il messaggio e' pensato per l'utente."""


class PdfEsameNonValido(ValueError):
    """Il PDF dell'esame non si puo' allegare; il messaggio e' per l'utente."""


def _dimensione(campo_file):
    """I byte di un file allegato, None se il file non c'e' (piu')."""
    if not campo_file:
        return None
    try:
        return campo_file.size
    except (OSError, ValueError):
        return None


def _campi_pdf_esame():
    """I tre campi del PDF dell'esame, uguali su Referto e VersioneReferto."""
    return {
        'pdf_esame': models.FileField(upload_to='referti/esame/%Y/', blank=True, null=True, max_length=300),
        'pdf_esame_nome': models.CharField(max_length=255, blank=True),
        'pdf_esame_pagine': models.PositiveSmallIntegerField(null=True, blank=True),
    }


class Referto(models.Model):
    richiesta = models.OneToOneField(Richiesta, on_delete=models.PROTECT, related_name='referto')
    descrizione = models.TextField(blank=True)
    conclusioni = models.TextField(blank=True)
    raccomandazioni = models.TextField(blank=True)
    classificazione = models.JSONField(default=dict, blank=True,
                                       help_text='Per esame. ECG: {"rischio_anestesia": "BASSO"} ecc.')
    motivo_rettifica = models.TextField(
        blank=True, help_text='Bozza del motivo della prossima rettifica; passa alla versione quando la si emette.')
    # Dati dell'ULTIMA versione firmata (None finche' non si firma).
    firmato_il = models.DateTimeField(null=True, blank=True)
    firmato_da = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   null=True, blank=True, related_name='referti_firmati')
    pdf = models.FileField(upload_to='referti/%Y/', blank=True, null=True, max_length=300,
                           help_text='PDF dell\'ultima versione firmata (lo stesso file della versione).')
    versione = models.PositiveIntegerField(default=1, help_text='Numero dell\'ultima versione firmata.')
    # Il PDF dell'esame dal software di chi referta (solo Holter), sulla copia di lavoro.
    pdf_esame = _campi_pdf_esame()['pdf_esame']
    pdf_esame_nome = _campi_pdf_esame()['pdf_esame_nome']
    pdf_esame_pagine = _campi_pdf_esame()['pdf_esame_pagine']
    creato_il = models.DateTimeField(auto_now_add=True)
    aggiornato_il = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Referto'
        verbose_name_plural = 'Referti'
        ordering = ['-creato_il']

    def __str__(self):
        stato = f'firmato il {self.firmato_il:%d/%m/%Y}' if self.firmato_il else 'bozza'
        return f'Referto {self.richiesta.codice} v{self.versione} ({stato})'

    @property
    def firmato(self):
        return self.firmato_il is not None

    @property
    def ultima_versione(self):
        return self.versioni.order_by('-numero').first()

    def modificato_dopo_la_firma(self):
        """True se la copia di lavoro differisce dall'ultima versione firmata:
        c'e' una rettifica in preparazione."""
        ultima = self.ultima_versione
        if ultima is None:
            return False
        return (any(getattr(self, c) != getattr(ultima, c) for c in CAMPI_TESTO)
                or (self.pdf_esame.name or '') != (ultima.pdf_esame.name or ''))

    # ── Il PDF dell'esame (solo Holter) ──

    @property
    def ammette_pdf_esame(self):
        return self.richiesta.tipo_esame == TipoEsame.HOLTER

    @property
    def pdf_esame_dimensione(self):
        return _dimensione(self.pdf_esame)

    @property
    def pdf_esame_max_mb(self):
        return settings.PDF_ESAME_MAX_BYTE // (1024 * 1024)

    def _libera_pdf_esame(self):
        """Toglie il PDF dalla copia di lavoro. Il file si cancella dal disco
        solo se nessuna versione firmata lo usa."""
        vecchio = self.pdf_esame.name
        self.pdf_esame = None
        self.pdf_esame_nome = ''
        self.pdf_esame_pagine = None
        if vecchio and not self.versioni.filter(pdf_esame=vecchio).exists():
            self._meta.get_field('pdf_esame').storage.delete(vecchio)

    def allega_pdf_esame(self, file_obj, utente):
        """Allega (o sostituisce) il PDF dell'esame sulla copia di lavoro.
        Non firma e non cambia stato. PdfEsameNonValido dice perche' no."""
        from consulti import pdf_esame as controllo

        self._pretendi_refertatore(utente)
        if not self.ammette_pdf_esame:
            raise PdfEsameNonValido('Il PDF dell\'esame si allega solo al referto di un Holter.')
        nome = os.path.basename(getattr(file_obj, 'name', '') or '') or 'esame.pdf'
        if not nome.lower().endswith('.pdf'):
            raise PdfEsameNonValido(f'«{nome}» non e\' un PDF: esporta l\'esame in PDF dal tuo software Holter.')
        limite = settings.PDF_ESAME_MAX_BYTE
        if file_obj.size > limite:
            raise PdfEsameNonValido(
                f'Il PDF pesa {file_obj.size / 1024 / 1024:.0f} MB: il limite e\' {limite // (1024 * 1024)} MB. '
                f'Esportalo di nuovo con meno pagine o senza immagini ad alta risoluzione.')
        try:
            pagine, _ = controllo.esamina(file_obj)
        except controllo.PdfNonLeggibile:
            raise PdfEsameNonValido(f'«{nome}» non si apre come PDF: esportalo di nuovo dal tuo software Holter.')
        file_obj.seek(0)
        self._libera_pdf_esame()
        self.pdf_esame.save(f'{self.richiesta.codice}_esame_{uuid.uuid4().hex[:8]}.pdf', file_obj, save=False)
        self.pdf_esame_nome = nome[:255]
        self.pdf_esame_pagine = pagine
        self.save(update_fields=['pdf_esame', 'pdf_esame_nome', 'pdf_esame_pagine', 'aggiornato_il'])

    def togli_pdf_esame(self, utente):
        self._pretendi_refertatore(utente)
        self._libera_pdf_esame()
        self.save(update_fields=['pdf_esame', 'pdf_esame_nome', 'pdf_esame_pagine', 'aggiornato_il'])

    def _pretendi_refertatore(self, utente):
        refertatore = getattr(utente, 'refertatore', None)
        if refertatore is None or self.richiesta.refertatore_id != refertatore.id:
            raise PermissionError('Solo il refertatore assegnato firma il referto.')

    def _istantanea(self, utente, numero, motivo=''):
        return VersioneReferto.objects.create(
            referto=self, numero=numero, descrizione=self.descrizione, conclusioni=self.conclusioni,
            raccomandazioni=self.raccomandazioni, classificazione=self.classificazione,
            firmato_il=self.firmato_il, firmato_da=utente, motivo_rettifica=motivo,
            # Lo stesso file della copia di lavoro: da qui non cambia piu'.
            pdf_esame=self.pdf_esame.name or None, pdf_esame_nome=self.pdf_esame_nome,
            pdf_esame_pagine=self.pdf_esame_pagine)

    def _genera_pdf(self, versione):
        # Il PDF fuori dalla transazione: se WeasyPrint fallisce il referto
        # e' comunque firmato e il PDF si rigenera dalla view di stampa.
        # Dove il documento non ha PDF (lessico.con_pdf falso: oggi nessuno) si salta.
        if not self.richiesta.lessico.con_pdf:
            return
        from . import pdf
        try:
            pdf.genera_e_salva(versione)
        except Exception:
            logger.exception('PDF del referto %s v%s non generato.', self.richiesta.codice, versione.numero)

    def firma(self, utente):
        """Prima firma: stato, audit, registro, versione 1, PDF (non per l'eco). Ritorna la versione."""
        from registro.servizi import registra_prestazione

        if self.firmato:
            raise RefertoGiaFirmato(f'Il referto {self.richiesta.codice} e\' gia\' firmato.')
        self._pretendi_refertatore(utente)
        if not (self.conclusioni or '').strip():
            raise RefertoNonFirmabile('Un referto senza conclusioni non si firma.')

        with transaction.atomic():
            self.firmato_il = timezone.now()
            self.firmato_da = utente
            self.versione = 1
            self.save(update_fields=['firmato_il', 'firmato_da', 'versione', 'aggiornato_il'])
            versione = self._istantanea(utente, 1)
            self.richiesta.segna_refertata(utente)
            self.richiesta.registra('REFERTO_FIRMATO', utente, referto=self.id, versione=1,
                                    **({'pdf_esame': self.pdf_esame_nome} if self.pdf_esame else {}))
            registra_prestazione(self.richiesta)
        self._genera_pdf(versione)
        return versione

    def rettifica(self, utente):
        """Emette la versione n+1 dalla copia di lavoro salvata, con il motivo
        salvato in `motivo_rettifica`. Nessuna prestazione nuova."""
        if not self.firmato:
            raise RefertoNonFirmabile('Un referto mai firmato non si rettifica: si firma.')
        self._pretendi_refertatore(utente)
        motivo = (self.motivo_rettifica or '').strip()
        if not motivo:
            raise RefertoNonFirmabile('Per una rettifica serve il motivo: lo legge chi ha chiesto.')
        if not (self.conclusioni or '').strip():
            raise RefertoNonFirmabile('Un referto senza conclusioni non si firma.')
        # Un caso riaperto si puo' richiudere anche con lo stesso testo:
        # l'esperto ha riguardato il materiale e conferma.
        if not self.modificato_dopo_la_firma() and not self.richiesta.riaperta:
            raise RefertoNonFirmabile('Il referto e\' identico all\'ultima versione firmata (testo e PDF '
                                      'dell\'esame): niente da rettificare.')

        with transaction.atomic():
            numero = self.versione + 1
            self.firmato_il = timezone.now()
            self.firmato_da = utente
            self.versione = numero
            self.motivo_rettifica = ''
            self.save(update_fields=['firmato_il', 'firmato_da', 'versione', 'motivo_rettifica', 'aggiornato_il'])
            versione = self._istantanea(utente, numero, motivo)
            self.richiesta.registra('REFERTO_RETTIFICATO', utente, referto=self.id, versione=numero,
                                    motivo=motivo,
                                    **({'pdf_esame': self.pdf_esame_nome} if self.pdf_esame else {}))
            self.richiesta.chiudi_riapertura(utente)
        self._genera_pdf(versione)
        return versione


class VersioneReferto(models.Model):
    """Istantanea firmata di un referto. I testi non si modificano: una
    correzione e' una versione nuova."""

    referto = models.ForeignKey(Referto, on_delete=models.PROTECT, related_name='versioni')
    numero = models.PositiveIntegerField()
    descrizione = models.TextField(blank=True)
    conclusioni = models.TextField()
    raccomandazioni = models.TextField(blank=True)
    classificazione = models.JSONField(default=dict, blank=True)
    firmato_il = models.DateTimeField()
    firmato_da = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name='versioni_firmate')
    motivo_rettifica = models.TextField(blank=True, help_text='Vuoto per la versione 1.')
    pdf = models.FileField(upload_to='referti/%Y/', blank=True, null=True, max_length=300)
    # Il PDF dell'esame allegato a QUESTA versione (solo Holter): fa parte del firmato.
    pdf_esame = _campi_pdf_esame()['pdf_esame']
    pdf_esame_nome = _campi_pdf_esame()['pdf_esame_nome']
    pdf_esame_pagine = _campi_pdf_esame()['pdf_esame_pagine']

    CAMPI_FIRMATI = ('numero', 'descrizione', 'conclusioni', 'raccomandazioni', 'classificazione',
                     'firmato_il', 'firmato_da_id', 'motivo_rettifica')

    class Meta:
        verbose_name = 'Versione del referto'
        verbose_name_plural = 'Versioni del referto'
        ordering = ['referto', '-numero']
        constraints = [
            models.UniqueConstraint(fields=['referto', 'numero'], name='versione_unica_per_referto'),
        ]

    def __str__(self):
        return f'{self.referto.richiesta.codice} v{self.numero} ({self.firmato_il:%d/%m/%Y})'

    @property
    def richiesta(self):
        return self.referto.richiesta

    @property
    def e_rettifica(self):
        return self.numero > 1

    @property
    def pdf_esame_dimensione(self):
        return _dimensione(self.pdf_esame)

    def save(self, *args, **kwargs):
        # I testi di una versione firmata non cambiano; solo il PDF puo'
        # arrivare dopo (generazione fallita alla firma e rifatta). Il PDF
        # dell'esame invece e' parte del firmato: non si tocca.
        if self.pk is not None:
            originale = VersioneReferto.objects.filter(pk=self.pk).values(*self.CAMPI_FIRMATI, 'pdf_esame').first()
            if originale and (any(originale[k] != getattr(self, k) for k in self.CAMPI_FIRMATI)
                              or (originale['pdf_esame'] or '') != (self.pdf_esame.name or '')):
                raise ValueError('Una versione firmata non si riscrive: si emette una rettifica.')
        super().save(*args, **kwargs)
