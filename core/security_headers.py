class SecurityHeadersMiddleware:
    """
    Adds security headers not covered by Django's built-in SecurityMiddleware:
    Content-Security-Policy and Permissions-Policy. X-Frame-Options,
    X-Content-Type-Options, and Referrer-Policy are set via Django settings
    (SECURE_* in settings.py) and SecurityMiddleware itself.

    The CSP whitelist matches exactly what this project's templates load —
    Bootstrap/Bootstrap Icons/Chart.js from cdnjs.cloudflare.com — plus
    'self' for everything served by this app. No inline scripts beyond the
    ones already in seat_map.html are used; if you add new inline <script>
    blocks, they'll still work under 'unsafe-inline' here, but consider
    moving to external files with a nonce for stronger protection later.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        response["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
            "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
            "font-src 'self' https://cdnjs.cloudflare.com; "
            "img-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self';"
        )
        response["Permissions-Policy"] = (
            "geolocation=(), microphone=(), camera=(), payment=(), usb=()"
        )
        return response
