from django.shortcuts import redirect
from django.urls import reverse

class TenantMiddleware:
    """
    Attaches request.tenant from the logged-in user.
    Ensures staff see only their tenant's data.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.tenant = None
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            request.tenant = user.tenant
        return self.get_response(request)
