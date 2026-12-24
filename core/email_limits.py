"""Limits how many emails anonymous visitors can make the site send."""

import ipaddress
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import EmailAttempt

WINDOW = timedelta(hours=1)
# generous enough for a class or a workshop behind one shared address
MAX_PER_IP = 10
MAX_RESETS_PER_ADDRESS = 3


def get_client_network(request):
    """Returns the client's IP address (the /64 network for IPv6), or None if it isn't known.

    The address is only read from the header named by FP_CLIENT_IP_HEADER. REMOTE_ADDR is deliberately not used as
    a fallback: behind a proxy it's the same for everyone and one bot would block all visitors.
    """
    if not settings.CLIENT_IP_HEADER:
        return None

    try:
        ip = ipaddress.ip_address(request.headers.get(settings.CLIENT_IP_HEADER, "").strip())
    except ValueError:
        return None

    if ip.version == 6:
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((int(ip), 64), strict=False))
    return str(ip)


def _register_attempt(limits):
    """Registers an attempt and returns True, or returns False if any of the (kind, value, maximum) limits is reached."""
    EmailAttempt.objects.filter(created_time__lt=timezone.now() - WINDOW).delete()

    # only keyed hashes are stored, never the IP or email address itself
    keys = [(salted_hmac(f"core.email_limits.{kind}", value).hexdigest(), maximum) for kind, value, maximum in limits]
    if any(EmailAttempt.objects.filter(key=key).count() >= maximum for key, maximum in keys):
        return False

    EmailAttempt.objects.bulk_create([EmailAttempt(key=key) for key, _ in keys])
    return True


def allow_signup_email(request):
    """Whether an activation email may be sent for this request."""
    network = get_client_network(request)
    return _register_attempt([("signup-ip", network, MAX_PER_IP)] if network else [])


def allow_password_reset_email(request, email):
    """Whether a password reset email may be sent to the given address for this request."""
    limits = [("reset-address", email.lower(), MAX_RESETS_PER_ADDRESS)]
    network = get_client_network(request)
    if network:
        limits.append(("reset-ip", network, MAX_PER_IP))
    return _register_attempt(limits)
