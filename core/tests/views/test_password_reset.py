from datetime import timedelta

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.utils import timezone

from ...email_limits import MAX_RESETS_PER_ADDRESS
from ...models import EmailAttempt


class PasswordResetTest(TestCase):
    '''Test for the limits on password reset emails'''

    @classmethod
    def setUpTestData(cls):
        User.objects.create_user('person', 'person@example.com', '31(21)2HJHJ')
        User.objects.create_user('inactive', 'inactive@example.com', '31(21)2HJHJ', is_active=False)

    def post(self, email):
        return self.client.post('/auth/password_reset/', {'email': email})

    def test_limit_per_address(self):
        '''Test that one address can not be flooded, regardless of case'''
        for _ in range(MAX_RESETS_PER_ADDRESS):
            self.assertRedirects(self.post('person@example.com'), '/auth/password_reset/done/')
        self.assertContains(self.post('Person@example.com'), 'För många återställningar', status_code=429)
        self.assertEqual(len(mail.outbox), MAX_RESETS_PER_ADDRESS)

    def test_unknown_address_behaves_the_same(self):
        '''Test that the limit does not reveal whether an address has an account'''
        for _ in range(MAX_RESETS_PER_ADDRESS):
            self.assertRedirects(self.post('unknown@example.com'), '/auth/password_reset/done/')
        self.assertContains(self.post('unknown@example.com'), 'För många återställningar', status_code=429)
        self.assertEqual(mail.outbox, [])

    def test_inactive_account_gets_no_email(self):
        '''Test that accounts created by bots and never activated can not be used to send more email'''
        self.post('inactive@example.com')
        self.assertEqual(mail.outbox, [])

    def test_limit_expires(self):
        '''Test that resets can be requested again after a while'''
        for _ in range(MAX_RESETS_PER_ADDRESS):
            self.post('person@example.com')
        EmailAttempt.objects.update(created_time=timezone.now() - timedelta(hours=2))
        self.assertRedirects(self.post('person@example.com'), '/auth/password_reset/done/')
        self.assertEqual(len(mail.outbox), MAX_RESETS_PER_ADDRESS + 1)
