"""Gli aiuti dell'iscrizione (TC3-05): la partita IVA chiesta a VIES e
«Detta i tuoi dati». Aperti a chi non ha ancora un account, quindi con il
freno per indirizzo (accounts/frequenza.py) e il CSRF della pagina."""

from django.conf import settings
from django.http import Http404, JsonResponse
from django.views.decorators.http import require_POST

from . import detta, vies
from .frequenza import Troppe, frena

TROPPE = 'Troppe richieste di seguito: aspetta qualche minuto e riprova.'


@require_POST
def partita_iva(request):
    if not settings.CONSULTI_VIES:
        raise Http404
    try:
        frena(request, 'vies', quante=20, secondi=600)
        esito = vies.cerca(request.POST.get('partita_iva', ''))
    except Troppe:
        return JsonResponse({'errore': TROPPE}, status=429)
    except ValueError as e:
        return JsonResponse({'errore': str(e)}, status=400)
    if esito is None:
        return JsonResponse({'errore': 'Il servizio europeo VIES non risponde: compila a mano.'}, status=503)
    return JsonResponse(esito)


@require_POST
def detta_dati(request):
    if not detta.attiva():
        raise Http404
    audio = request.FILES.get('audio')
    if audio is None or audio.size == 0:
        return JsonResponse({'errore': 'Non ho ricevuto l\'audio: riprova.'}, status=400)
    if audio.size > detta.MAX_BYTE_AUDIO:
        return JsonResponse({'errore': 'Registrazione troppo lunga: detta in meno di qualche minuto.'}, status=400)
    try:
        frena(request, 'detta', quante=6, secondi=600)
        testo = detta.trascrivi(audio.read())
        campi = detta.estrai(testo)
    except Troppe:
        return JsonResponse({'errore': TROPPE}, status=429)
    except detta.DettaNonDisponibile as e:
        return JsonResponse({'errore': str(e)}, status=503)
    return JsonResponse({'campi': campi})
