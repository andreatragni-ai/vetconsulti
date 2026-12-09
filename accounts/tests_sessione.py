"""Chi e' entrato resta se stesso (Andre, 9/12/2026: «se sono loggato e entro
su un'altra pagina con dati differenti non si cambia il loggato»).

L'unica pagina che fa entrare qualcuno senza password e' la conferma
dell'email: aperta da chi e' gia' dentro con un altro account, conferma
l'email ma non cambia l'utente."""

import pytest
from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode


def _link_conferma(utente):
    return reverse('accounts:conferma_email', args=[urlsafe_base64_encode(force_bytes(utente.pk)),
                                                    default_token_generator.make_token(utente)])


@pytest.mark.django_db
def test_il_link_di_conferma_di_un_altro_non_cambia_chi_e_entrato(client, mondo):
    nuovo = User.objects.create_user('nuovo', 'nuovo@x.it', 'pw', is_active=False, first_name='Nino')
    client.force_login(mondo.staff)
    risposta = client.get(_link_conferma(nuovo), follow=True)
    assert risposta.wsgi_request.user == mondo.staff               # ancora lo staff
    assert 'Sei ancora entrato come' in risposta.content.decode()
    nuovo.refresh_from_db()
    assert nuovo.is_active                                         # l'email e' confermata lo stesso


@pytest.mark.django_db
def test_il_link_di_conferma_fa_entrare_chi_non_e_dentro(client):
    nuovo = User.objects.create_user('nuovo', 'nuovo@x.it', 'pw', is_active=False)
    risposta = client.get(_link_conferma(nuovo))
    assert risposta.status_code == 302 and risposta.url == reverse('accounts:profilo_richiedente')
    assert int(client.session['_auth_user_id']) == nuovo.pk


@pytest.mark.django_db
def test_la_pagina_di_accesso_non_fa_cambiare_utente_a_chi_e_dentro(client, mondo):
    client.force_login(mondo.richiedente.user)
    assert client.get(reverse('accounts:accedi')).status_code == 302


@pytest.mark.django_db
def test_il_caso_di_un_altro_non_si_apre_e_l_utente_resta_lo_stesso(client, mondo, caso_inviato):
    from accounts.models import Clinica, Richiedente
    altra = Clinica.objects.create(denominazione='Altra clinica', approvata=True)
    estraneo = Richiedente.objects.create(
        user=User.objects.create_user('altro', 'altro@x.it', 'pw'), clinica=altra)
    client.force_login(estraneo.user)
    for url in (reverse('consulti:dettaglio', args=[caso_inviato.pk]),
                reverse('referti:refertazione', args=[caso_inviato.pk])):
        risposta = client.get(url)
        assert risposta.status_code == 404 and risposta.wsgi_request.user == estraneo.user
