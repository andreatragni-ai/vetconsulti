"""
Sorveglianza dei casi aperti (cron, ogni ora). Due compiti:

1. **Rilascio.** Un refertatore prende in carico un caso e poi non lo
   referta: e' malato, ha dimenticato, non era il suo. Il caso resta
   bloccato. Cio' che e' PRESA_IN_CARICO da oltre CONSULTI_ORE_PRESA_IN_CARICO
   ore torna INVIATA, con traccia nell'audit, e il refertatore riceve
   l'avviso del rilascio. Non e' fermo il caso che aspetta il collega
   (integrazione aperta), e quando i file arrivano le ore ripartono da li':
   rilasciarlo chiuderebbe il caricamento a integrazione ancora aperta.

2. **Sollecito a meta' tempo.** Per ogni caso INVIATA o PRESA_IN_CARICO,
   passata la meta' del tempo di risposta (`regole.ore_risposta`: 48 ore
   per tutti, TC3-09; l'urgenza non le cambia)
   parte UN promemoria. Idempotente:
   il promemoria lascia un evento SOLLECITO nell'audit e non si ripete
   finche' il caso non viene rinviato (una riassegnazione riparte da zero,
   con il nuovo esperto).

3. **Avviso al gestore (TC3-09).** Un caso INVIATA che nessuno prende in
   carico entro CONSULTI_ORE_AVVISO_GESTORE ore fa partire UNA email a
   EMAIL_GESTORE, che lo affida a un altro consulente dalla Gestione.
   Idempotente con l'evento AVVISO_GESTORE nell'audit (una riassegnazione
   azzera `inviata_il` e il conto riparte).

4. **Promemoria di rientro (TC3-09).** Un consulente la cui assenza
   programmata e' finita (il giorno dopo `assente_al`) ma che non ha
   riacceso «Disponibile» riceve UN promemoria (`promemoria_rientro_il`).
   Lo stato non lo cambia il cron: si riattiva solo a mano.

`--prova` mostra cosa farebbe senza toccare nulla e senza inviare email.
"""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from consulti import regole
from consulti.models import EventoAudit, Integrazione, Richiesta, StatoRichiesta


def sollecito_gia_partito(richiesta):
    return richiesta.audit.filter(azione='SOLLECITO', quando__gte=richiesta.inviata_il).exists()


class Command(BaseCommand):
    help = ('Rilascia le prese in carico ferme, sollecita i refertatori a meta\' tempo, avvisa il gestore '
            'dei casi mai presi in carico e ricorda il rientro a chi ha finito l\'assenza.')

    def add_arguments(self, parser):
        parser.add_argument('--ore', type=int, default=None,
                            help='Scavalca CONSULTI_ORE_PRESA_IN_CARICO per questa esecuzione.')
        parser.add_argument('--prova', action='store_true', help='Mostra senza fare nulla e senza inviare.')

    def handle(self, *args, **opzioni):
        prova = opzioni['prova']
        rilasciate = self._rilascia(opzioni['ore'] or getattr(settings, 'CONSULTI_ORE_PRESA_IN_CARICO', 24), prova)
        self._sollecita(escludi=rilasciate, prova=prova)
        self._avvisa_gestore(settings.CONSULTI_ORE_AVVISO_GESTORE, prova)
        self._ricorda_rientro(prova)

    def _avvisa_gestore(self, ore, prova):
        from notifiche.servizi import avvisa_gestore_caso_fermo
        soglia = timezone.now() - timedelta(hours=ore)
        gia = Exists(EventoAudit.objects.filter(richiesta=OuterRef('pk'), azione='AVVISO_GESTORE',
                                                quando__gte=OuterRef('inviata_il')))
        fermi = (Richiesta.objects.filter(stato=StatoRichiesta.INVIATA, inviata_il__lt=soglia)
                 .exclude(gia).select_related('refertatore__user'))
        quanti = 0
        for r in fermi:
            quanti += 1
            if prova:
                self.stdout.write(f'[prova] {r.codice}: mai preso in carico da {ore} ore, verrebbe avvisato il gestore.')
                continue
            ok = avvisa_gestore_caso_fermo(r, ore)
            r.registra('AVVISO_GESTORE', None, ore=ore, email_inviata=ok)
            self.stdout.write(self.style.WARNING(
                f'{r.codice}: mai preso in carico da {ore} ore, gestore {"avvisato" if ok else "NON avvisato"}.'))
        if not quanti:
            self.stdout.write('Nessun caso fermo da segnalare al gestore.')

    def _ricorda_rientro(self, prova):
        from accounts.models import Refertatore
        from notifiche.servizi import ricorda_rientro
        oggi = timezone.localdate()
        quanti = 0
        for ref in Refertatore.objects.filter(attivo=True, assente_al__lt=oggi, promemoria_rientro_il__isnull=True
                                              ).select_related('user'):
            if not ref.rientro_mancato:
                continue
            quanti += 1
            if prova:
                self.stdout.write(f'[prova] {ref}: assenza finita il {ref.assente_al:%d/%m}, riceverebbe il promemoria.')
                continue
            ok = ricorda_rientro(ref)
            ref.promemoria_rientro_il = timezone.now()
            ref.save(update_fields=['promemoria_rientro_il'])
            self.stdout.write(f'{ref}: promemoria di rientro {"inviato" if ok else "NON inviato"}.')
        if not quanti:
            self.stdout.write('Nessun promemoria di rientro.')

    def _rilascia(self, ore, prova):
        from notifiche.servizi import avvisa_presa_rilasciata
        soglia = timezone.now() - timedelta(hours=ore)
        # Aspetta il collega (aperta) o ha appena ricevuto i suoi file (evasa dopo la soglia).
        in_attesa = Integrazione.objects.filter(richiesta=OuterRef('pk')).filter(
            Q(evasa_il__isnull=True) | Q(evasa_il__gte=soglia))
        ferme = (Richiesta.objects
                 .filter(stato=StatoRichiesta.PRESA_IN_CARICO, presa_in_carico_il__lt=soglia)
                 .exclude(Exists(in_attesa)))
        fatte = set()
        if not ferme.exists():
            self.stdout.write(f'Nessuna presa in carico ferma da oltre {ore} ore.')
            return fatte
        for r in ferme:
            da_quanto = timezone.now() - r.presa_in_carico_il
            if prova:
                self.stdout.write(f'[prova] {r.codice}: presa in carico da {r.refertatore} da {da_quanto}: '
                                  f'verrebbe rilasciata.')
                continue
            r.rilascia_presa_in_carico(motivo=f'Rilascio automatico dopo {ore} ore senza referto.')
            avvisa_presa_rilasciata(r, ore)
            fatte.add(r.pk)
            self.stdout.write(self.style.WARNING(
                f'{r.codice}: rilasciata (era di {r.refertatore} da {da_quanto}), refertatore avvisato.'))
        return fatte

    def _sollecita(self, escludi, prova):
        from notifiche.servizi import sollecita_refertatore
        adesso = timezone.now()
        aperte = (Richiesta.objects.filter(stato__in=[StatoRichiesta.INVIATA, StatoRichiesta.PRESA_IN_CARICO],
                                           refertatore__isnull=False, inviata_il__isnull=False)
                  .exclude(pk__in=escludi).select_related('refertatore__user'))
        quanti = 0
        for r in aperte:
            ore = regole.ore_risposta(r)
            meta = r.inviata_il + timedelta(hours=ore / 2)
            if adesso < meta or sollecito_gia_partito(r):
                continue
            quanti += 1
            if prova:
                self.stdout.write(f'[prova] {r.codice}: {r.refertatore} verrebbe sollecitato '
                                  f'(inviato {r.inviata_il:%d/%m %H:%M}, risposta in {ore} h).')
                continue
            ok = sollecita_refertatore(r, ore)
            r.registra('SOLLECITO', None, ore_dichiarate=ore, email_inviata=ok)
            self.stdout.write(f'{r.codice}: sollecito a {r.refertatore} ({"inviato" if ok else "email NON partita"}).')
        if not quanti:
            self.stdout.write('Nessun caso da sollecitare.')
