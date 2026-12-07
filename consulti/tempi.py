"""
Il tempo di risposta di un consulente, calcolato dai casi veri (TC3-09,
Andre 7/12/2026: «solo calcolato, ovunque»; le ore dichiarate a mano non si
mostrano e non contano piu').

- Da quando il caso e' stato inviato (o riassegnato, che azzera `inviata_il`)
  a quando e' stato chiuso con una risposta: firmato o «non refertabile».
  I declinati non contano: li ha girati, non ha risposto.
- La mediana, non la media: un caso rimasto aperto una settimana per
  un'integrazione non deve far sembrare lento chi di solito risponde in
  giornata.
- Ultimi CONSULTI_TEMPO_GIORNI giorni, e solo da CONSULTI_TEMPO_MINIMO_CASI
  casi in su: con due casi il numero e' un caso, non un'abitudine. Sotto la
  soglia la scheda dice «Nuovo sul portale».
"""

from datetime import timedelta
from statistics import median

from django.conf import settings
from django.utils import timezone

from .models import Richiesta, StatoRichiesta

STATI_CON_RISPOSTA = (StatoRichiesta.REFERTATA, StatoRichiesta.NON_REFERTABILE)


def tempi_tipici(refertatori):
    """{refertatore_id: {'ore': mediana in ore, 'casi': quanti}} per chi ha
    abbastanza casi; chi non c'e' e' «nuovo»."""
    ids = [r.pk for r in refertatori]
    if not ids:
        return {}
    dal = timezone.now() - timedelta(days=settings.CONSULTI_TEMPO_GIORNI)
    righe = (Richiesta.objects.filter(refertatore_id__in=ids, stato__in=STATI_CON_RISPOSTA,
                                      chiusa_il__gte=dal, inviata_il__isnull=False)
             .values_list('refertatore_id', 'inviata_il', 'chiusa_il'))
    durate = {}
    for ref_id, inviata, chiusa in righe:
        if chiusa >= inviata:
            durate.setdefault(ref_id, []).append((chiusa - inviata).total_seconds() / 3600)
    minimo = settings.CONSULTI_TEMPO_MINIMO_CASI
    return {k: {'ore': median(v), 'casi': len(v)} for k, v in durate.items() if len(v) >= minimo}


def a_parole(ore):
    """«meno di un'ora», «9 ore», «1 giorno e mezzo», «3 giorni»."""
    if ore < 1:
        return 'meno di un\'ora'
    if ore < 36:
        n = round(ore)
        return '1 ora' if n == 1 else f'{n} ore'
    mezzi = round(ore / 12)              # mezze giornate
    giorni, mezzo = divmod(mezzi, 2)
    if giorni == 1:
        return '1 giorno e mezzo' if mezzo else '1 giorno'
    return f'{giorni} giorni e mezzo' if mezzo else f'{giorni} giorni'
