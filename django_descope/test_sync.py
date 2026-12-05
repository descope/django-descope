from unittest import mock

from django.contrib.sessions.backends.db import SessionStore
from django.core.cache import cache
from django.test import RequestFactory, TestCase

from descope import REFRESH_SESSION_COOKIE_NAME, SESSION_COOKIE_NAME, SESSION_TOKEN_NAME

from django_descope import descope_client
from django_descope.authentication import DescopeAuthentication
from django_descope.models import DescopeUser


class SyncTokenOwnerTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.request = RequestFactory().get("/")
        self.request.session = SessionStore()
        self.request.session[SESSION_COOKIE_NAME] = "victim-ds"
        self.request.session[REFRESH_SESSION_COOKIE_NAME] = "other-dsr"
        session = {SESSION_TOKEN_NAME: {"sub": "victim", "jwt": "victim-ds"}}
        patches = [
            mock.patch.object(descope_client, "validate_and_refresh_session", return_value=session),
            mock.patch.object(descope_client, "validate_roles", return_value=False),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_refresh_token_of_another_user_is_rejected(self):
        victim = DescopeUser.objects.create(username="victim")
        with mock.patch.object(descope_client, "me", return_value={"userId": "attacker", "email": "a@x.test"}):
            self.assertIsNone(DescopeAuthentication().authenticate(self.request))
        victim.refresh_from_db()
        self.assertEqual(victim.username, "victim")
        self.assertIsNone(cache.get("descope_me:victim"))

    def test_poisoned_cache_entry_is_rejected(self):
        victim = DescopeUser.objects.create(username="victim")
        cache.set("descope_me:victim", {"userId": "attacker", "email": "a@x.test"})
        self.assertIsNone(DescopeAuthentication().authenticate(self.request))
        victim.refresh_from_db()
        self.assertEqual(victim.username, "victim")
        self.assertIsNone(cache.get("descope_me:victim"))

    def test_matching_tokens_sync(self):
        with mock.patch.object(descope_client, "me", return_value={"userId": "victim", "email": "v@x.test"}):
            user = DescopeAuthentication().authenticate(self.request)
        self.assertEqual(user.username, "victim")
        self.assertEqual(user.email, "v@x.test")
