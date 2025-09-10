from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model
from core.models import Tenant
from django.db.models import Q

User = get_user_model()

class UsernamePasswordWithKeyBackend(ModelBackend):
    """
    Authenticate with username/password and a tenant system key.
    views.login will pass 'system_key' via authenticate().
    """
    def authenticate(self, request, username=None, password=None, system_key=None, **kwargs):
        if username is None or password is None or system_key is None:
            return None
        try:
            tenant = Tenant.objects.get(system_key=system_key)
        except Tenant.DoesNotExist:
            return None

        try:
            user = User.objects.get(Q(username=username) | Q(email=username), tenant=tenant)
        except User.DoesNotExist:
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
