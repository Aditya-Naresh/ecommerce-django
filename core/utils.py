from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.utils.http import url_has_allowed_host_and_scheme


def send_templated_email(subject, template_name, context, to):
    """Render a plain-text e-mail template and send it."""
    body = render_to_string(template_name, {"site_url": settings.SITE_URL, **context})
    EmailMessage(subject, body, to=[to] if isinstance(to, str) else list(to)).send()


def safe_next_url(request, candidate, fallback):
    """Return ``candidate`` only if it points at this site; else ``fallback``."""
    if candidate and url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidate
    return fallback
