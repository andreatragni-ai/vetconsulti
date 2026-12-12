"""Registro di ogni email che l'app prova a mandare. L'invio e' best-effort:
se l'SMTP e' giu' il consulto va avanti, ma qui resta scritto che l'avviso
non e' partito, cosi' qualcuno puo' chiamare."""

from django.db import models

from consulti.models import Richiesta


class TipoInvio(models.TextChoices):
    CASO_ARRIVATO = 'CASO_ARRIVATO', 'Nuovo caso per l\'esperto'
    REFERTO_PRONTO = 'REFERTO_PRONTO', 'Risposta pronta per il richiedente'
    REFERTO_RETTIFICATO = 'REFERTO_RETTIFICATO', 'Risposta rettificata per il richiedente'
    CASO_DECLINATO = 'CASO_DECLINATO', 'Caso declinato: il richiedente deve sceglierne un altro'
    NON_REFERTABILE = 'NON_REFERTABILE', 'Chiuso senza risposta (al richiedente)'
    SOLLECITO = 'SOLLECITO', 'Sollecito all\'esperto a meta\' tempo'
    RILASCIO = 'RILASCIO', 'Presa in carico rilasciata per inattivita\''
    CASO_TOLTO = 'CASO_TOLTO', 'Caso affidato a un altro esperto (al precedente)'
    CASO_SPOSTATO = 'CASO_SPOSTATO', 'Caso affidato a un altro esperto (al richiedente)'
    CASO_ANNULLATO = 'CASO_ANNULLATO', 'Caso annullato dalla gestione'
    INTEGRAZIONE = 'INTEGRAZIONE', 'Integrazioni chieste (al richiedente)'
    INTEGRAZIONE_OK = 'INTEGRAZIONE_OK', 'Integrazioni arrivate (all\'esperto)'
    CASO_RIAPERTO = 'CASO_RIAPERTO', 'Caso firmato riaperto dall\'esperto (al richiedente)'
    MESSAGGIO = 'MESSAGGIO', 'Nuovo messaggio nel filo del caso'
    ISCRIZIONE = 'ISCRIZIONE', 'Nuova iscrizione, da approvare (al gestore)'
    APPROVAZIONE = 'APPROVAZIONE', 'Profilo approvato (al richiedente)'
    CASO_FERMO = 'CASO_FERMO', 'Caso mai preso in carico (al gestore)'
    DA_ASSEGNARE = 'DA_ASSEGNARE', 'Caso senza preferenza, da affidare (al gestore)'
    CASO_AFFIDATO = 'CASO_AFFIDATO', 'Caso senza preferenza affidato (al richiedente)'
    RIENTRO = 'RIENTRO', 'Assenza finita, da riattivare (al consulente)'
    ALTRO = 'ALTRO', 'Altro'


class EsitoInvio(models.TextChoices):
    OK = 'OK', 'Inviata'
    ERRORE = 'ERRORE', 'Errore'


class InvioEmail(models.Model):
    destinatario = models.EmailField()
    oggetto = models.CharField(max_length=200)
    tipo = models.CharField(max_length=20, choices=TipoInvio.choices, default=TipoInvio.ALTRO)
    richiesta = models.ForeignKey(Richiesta, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='invii_email')
    inviata_il = models.DateTimeField(auto_now_add=True)
    esito = models.CharField(max_length=10, choices=EsitoInvio.choices)
    errore = models.TextField(blank=True)
    allegati = models.CharField(max_length=300, blank=True, help_text='Nomi dei file allegati, separati da virgola.')

    class Meta:
        verbose_name = 'Invio email'
        verbose_name_plural = 'Invii email'
        ordering = ['-inviata_il']

    def __str__(self):
        return f'{self.inviata_il:%d/%m/%Y %H:%M} {self.get_tipo_display()} → {self.destinatario} [{self.esito}]'
