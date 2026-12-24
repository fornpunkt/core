from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings

from ...email_limits import MAX_PER_IP, MAX_RESETS_PER_ADDRESS


class PasswordResetTest(TestCase):
    '''Test for the limits on password reset emails'''

    @classmethod
    def setUpTestData(cls):
        User.objects.create_user('person', 'person@example.com', '31(21)2HJHJ')
        User.objects.create_user('inactive', 'inactive@example.com', '31(21)2HJHJ', is_active=False)

    def post(self, email, **kwargs):
        return self.client.post('/auth/password_reset/', {'email': email}, **kwargs)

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

    @override_settings(CLIENT_IP_HEADER='do-connecting-ip')
    def test_limit_per_ip(self):
        '''Test that one IP address can not request resets for many accounts'''
        headers = {'do-connecting-ip': '192.0.2.1'}
        for number in range(MAX_PER_IP):
            self.post(f'person{number}@example.com', headers=headers)
        self.assertEqual(self.post('person@example.com', headers=headers).status_code, 429)
        self.assertEqual(mail.outbox, [])
