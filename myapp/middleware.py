"""Security headers for every page.

The Content-Security-Policy is sent as *Report-Only* for now: browsers log anything it
would block (the browser tests in e2e/run.py fail on those logs) without breaking the
site. Google sign-in (Firebase) can't be exercised by the tests, so the policy should
only be switched to enforcing after a manual sign-in check: set CSP_ENFORCE=1.
"""
import os

CSP = "; ".join([
    "default-src 'self'",
    # inline: the tiny theme/text-size script in <head> and Django's json_script data blocks
    "script-src 'self' 'unsafe-inline' https://www.gstatic.com https://apis.google.com",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: blob: https://tile.openstreetmap.org https://*.tile.openstreetmap.org https://*.googleusercontent.com",
    "connect-src 'self' https://*.googleapis.com https://www.gstatic.com https://apis.google.com",
    "frame-src https://*.firebaseapp.com https://accounts.google.com https://apis.google.com",
    "worker-src 'self'",
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])
PERMISSIONS = "geolocation=(self), camera=(), microphone=(), payment=(), usb=()"


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.enforce = os.environ.get("CSP_ENFORCE") == "1"

    def __call__(self, request):
        response = self.get_response(request)
        if response.get("Content-Type", "").startswith("text/html"):
            header = "Content-Security-Policy" if self.enforce else "Content-Security-Policy-Report-Only"
            response.setdefault(header, CSP)
        response.setdefault("Permissions-Policy", PERMISSIONS)
        return response
