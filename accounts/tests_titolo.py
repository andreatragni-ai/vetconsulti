"""Il titolo del consulente non ripete nome e cognome (9/12/2026: «Dott.
Andrea Tragni Andrea Tragni» nella scheda di Gestione)."""
import pytest
from django.contrib.auth.models import User

from accounts.models import Refertatore

pytestmark = pytest.mark.django_db


def test_nome_e_cognome_nel_titolo_non_si_ripetono():
    u = User.objects.create_user('atragni', first_name='Andrea', last_name='Tragni')
    r = Refertatore(user=u, titolo='Dott. Andrea Tragni')
    assert r.nome_completo == 'Dott. Andrea Tragni'
    r.save()
    r.refresh_from_db()
    assert r.titolo == 'Dott.'
    assert str(r) == 'Dott. Andrea Tragni'


def test_un_titolo_normale_resta_com_e():
    u = User.objects.create_user('lmonti2', first_name='Laura', last_name='Monti')
    r = Refertatore.objects.create(user=u, titolo='Dott.ssa')
    assert r.titolo == 'Dott.ssa' and r.nome_completo == 'Dott.ssa Laura Monti'
