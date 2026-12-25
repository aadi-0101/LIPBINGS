import hashlib
import secrets

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse

# path prefix: (POSTs allowed, window in seconds)
LIMITS = {
    "/accounts/login/": (10, 300),
    "/admin/login/": (5, 300),
    "/accounts/signup/": (10, 3600),
    "/accounts/password-reset/": (5, 3600),
    "/contact/": (5, 600),
    "/subscribe/": (5, 600),
    "/track/": (10, 600),
    "/checkout/payment/": (15, 600),
}


# Read endpoints, matched by path prefix: (GETs allowed, window in seconds)
GET_LIMITS = {"/search/": (60, 60), "/api/pincode/": (30, 60)}


class RateLimitMiddleware:
    """Counts POSTs per IP and per account, so changing IP does not help a password guesser."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path, rule = request.path, None
        if request.method == "POST":
            rule = LIMITS.get(path)
        elif request.method == "GET":
            path = next((p for p in GET_LIMITS if request.path.startswith(p)), path)
            rule = GET_LIMITS.get(path)
        if rule:
            limit, window = rule
            forwarded = request.META.get(settings.CLIENT_IP_HEADER, "") if settings.CLIENT_IP_HEADER else ""
            # The last entry is the one added by our own proxy.
            who = [forwarded.split(",")[-1].strip() or request.META.get("REMOTE_ADDR", "")]
            account = (request.POST.get("username") or request.POST.get("email") or "").strip().lower()
            if account:
                who.append(account)
            for value in who:
                key = "rl:" + hashlib.sha256(f"{path}|{value}".encode()).hexdigest()
                cache.add(key, 0, window)
                if cache.incr(key) > limit:
                    return HttpResponse("Too many attempts. Please try again later.", status=429)
        return self.get_response(request)


class ContentSecurityPolicyMiddleware:
    """Only our own scripts, scripts carrying this request's nonce, and Razorpay may run."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.csp_nonce = secrets.token_urlsafe(16)
        response = self.get_response(request)
        # Django's debug pages use inline code, and they only exist while DEBUG is on.
        if settings.DEBUG and response.status_code >= 400:
            return response
        response["Content-Security-Policy"] = "; ".join([
            "default-src 'self'",
            f"script-src 'self' 'nonce-{request.csp_nonce}' https://checkout.razorpay.com",
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
            "font-src 'self' https://fonts.gstatic.com",
            "img-src 'self' data: https://*.razorpay.com",
            "connect-src 'self' https://*.razorpay.com",
            "frame-src https://api.razorpay.com https://checkout.razorpay.com",
            "object-src 'none'",
            "base-uri 'self'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        ])
        return response
