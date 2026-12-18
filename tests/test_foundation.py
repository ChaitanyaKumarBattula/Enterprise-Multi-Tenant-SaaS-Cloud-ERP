import pytest
from django.core.exceptions import PermissionDenied
from django.contrib.auth.models import AnonymousUser
from apps.core.services import tenant_context, require_permission
from django.urls import reverse

def test_anonymous_denied():
    with pytest.raises(PermissionDenied):
        with tenant_context(AnonymousUser(),1): pass

def test_permissions_fail_closed():
    with pytest.raises(PermissionDenied): require_permission(AnonymousUser(),'anything')

def test_shell(client):
    response=client.get(reverse('foundation'))
    assert response.status_code == 200
    for marker in (b'Enterprise Multi-Tenant', b'SaaS Cloud ERP', b'Client Company Sign In', b'SaaS Owner Sign In', b'New Company Sign Up', b'Sign Out', b'Industries We Serve', b'Key Business Use Cases'):
        assert marker in response.content
    for route in ('companies', 'owner_directory', 'company_signup'):
        assert ('href="' + reverse(route) + '"').encode() in response.content
    assert b'Database health check' not in response.content
    assert ('href="' + reverse('health') + '"').encode() not in response.content

def test_signup_information(client):
    response=client.get(reverse('company_signup'))
    assert response.status_code == 200
    assert reverse('owner_onboard').encode() in response.content
    assert client.post(reverse('company_signup'), {}).status_code == 405

def test_owner_health_requires_login(client):
    response=client.get(reverse('owner_health'))
    assert response.status_code == 302
    assert reverse('login') in response['Location']
