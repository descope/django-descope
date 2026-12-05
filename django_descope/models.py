import logging

from django.contrib import auth
from django.core.cache import cache

from descope import SESSION_TOKEN_NAME
from descope.exceptions import ERROR_TYPE_INVALID_TOKEN, AuthException

from django_descope import descope_client
from django_descope.conf import settings

logger = logging.getLogger(__name__)


class DescopeUser(auth.get_user_model()):  # type: ignore
    class Meta:
        proxy = True

    is_active = True
    """ User is always active since Descope will never issue a token for an inactive user. """

    def sync(self, session, refresh):
        self.session_token = session[SESSION_TOKEN_NAME]  # this should always exist
        self.refresh_token = refresh
        sub = self.session_token.get("sub")
        key = f"descope_me:{sub}"  # noqa: E231
        me = cache.get(key)
        cached = me is not None
        if not cached:
            me = descope_client.me(refresh)
        # the refresh token comes from the client and may belong to another user than the session token;
        # cached entries are checked too, since older versions cached me() without this check
        if not sub or me.get("userId") != sub:
            cache.delete(key)
            raise AuthException(401, ERROR_TYPE_INVALID_TOKEN, "Session and refresh tokens belong to different users")
        if not cached:
            cache.set(key, me)
        self.username = me.get("userId")
        self.user = self.username
        self.email = me.get("email")
        self.is_staff = descope_client.validate_roles(self.session_token, [settings.DESCOPE_IS_STAFF_ROLE])
        self.is_superuser = descope_client.validate_roles(self.session_token, [settings.DESCOPE_IS_SUPERUSER_ROLE])
        self.save()

    def __str__(self):
        return f"DescopeUser {self.username}"

    def get_username(self):
        return self.username
