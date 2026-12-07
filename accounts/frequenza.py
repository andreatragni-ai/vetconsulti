"""Un freno per le pagine aperte a tutti (iscrizione): tante richieste dallo
stesso indirizzo in poco tempo = qualcuno che prova a caso, non un collega
che si iscrive."""

from django.core.cache import cache


class Troppe(Exception):
    pass


def indirizzo(request):
    # Dietro nginx (proxy_params) l'indirizzo vero arriva in X-Real-IP, che
    # nginx scrive sempre lui sovrascrivendo quello del client.
    return request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR') or '?'


def frena(request, cosa, quante, secondi):
    chiave = f'freno:{cosa}:{indirizzo(request)}'
    cache.add(chiave, 0, secondi)
    try:
        n = cache.incr(chiave)
    except ValueError:          # scaduta fra l'add e l'incr
        cache.set(chiave, 1, secondi)
        n = 1
    if n > quante:
        raise Troppe()
