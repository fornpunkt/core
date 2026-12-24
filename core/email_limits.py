"""Limits how many emails anonymous visitors can make the site send."""

from datetime import timedelta

from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import EmailAttempt

WINDOW = timedelta(hours=1)
MAX_RESETS_PER_ADDRESS = 3


def allow_password_reset_email(email):
    """Registers a password reset request and returns whether an email may be sent to the given address."""
    EmailAttempt.objects.filter(created_time__lt=timezone.now() - WINDOW).delete()

    # only a keyed hash is stored, never the email address itself
    key = salted_hmac("core.email_limits.reset-address", email.lower()).hexdigest()
    if EmailAttempt.objects.filter(key=key).count() >= MAX_RESETS_PER_ADDRESS:
        return False

    EmailAttempt.objects.create(key=key)
    return True
