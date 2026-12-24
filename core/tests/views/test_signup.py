import re
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from ...email_limits import MAX_PER_IP
from ...forms import SIGNUP_MAX_SECONDS, make_signup_token
from ...models import EmailAttempt


def token_opened(seconds_ago):
    '''Returns a form token from a form opened the given number of seconds ago'''
    opened = timezone.now().timestamp() - seconds_ago
    with mock.patch('django.core.signing.time.time', return_value=opened):
        return make_signup_token()


class SignupTest(TestCase):
    '''Test for the signup view and its protection against bots'''

    def post(self, number=1, headers=None, **changes):
        data = {
            'username': f'person{number}',
            'email': f'person{number}@example.com',
            'password1': '31(21)2HJHJ',
            'password2': '31(21)2HJHJ',
            'accepted_terms': 'on',
            'homepage': '',
            'form_token': token_opened(20),
            **changes,
        }
        return self.client.post('/auth/signup', data, headers=headers)

    def assertBlocked(self, response, message, status_code=200):
        self.assertContains(response, message, status_code=status_code)
        self.assertFalse(User.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_signup_and_activation(self):
        '''Test that a person can sign up and activate the account'''
        self.assertRedirects(self.post(), '/auth/login')
        self.assertFalse(User.objects.get().is_active)
        self.assertEqual(len(mail.outbox), 1)

        path = re.search(r'/auth/activate/\S+', mail.outbox[0].body).group()
        self.client.get(path)
        self.assertTrue(User.objects.get().is_active)

    def test_rendered_token_works(self):
        '''Test that the token in the rendered form is accepted once enough time has passed'''
        opened = timezone.now().timestamp() - 20
        with mock.patch('django.core.signing.time.time', return_value=opened):
            html = self.client.get('/auth/signup').content.decode()
        token = re.search(r'name="form_token" value="([^"]+)"', html).group(1)
        self.assertRedirects(self.post(form_token=token), '/auth/login')

    def test_hidden_field(self):
        '''Test that filling in the hidden field blocks the signup, and that the field is emptied for a retry'''
        response = self.post(homepage='https://spam.example')
        self.assertBlocked(response, 'Registreringen kunde inte skickas')
        self.assertNotContains(response, 'spam.example')

    def test_too_fast(self):
        '''Test that a form submitted right away is blocked'''
        response = self.post(form_token=token_opened(1))
        self.assertBlocked(response, 'för snabbt')

    def test_missing_forged_or_expired_token(self):
        '''Test that signups without a valid token are blocked and get a new token'''
        for token in ('', 'signup:forged:token', token_opened(SIGNUP_MAX_SECONDS + 60)):
            with self.subTest(token=token):
                response = self.post(form_token=token)
                self.assertBlocked(response, 'för gammalt')
                self.assertNotEqual(response.context['form']['form_token'].value(), token)

    @override_settings(CLIENT_IP_HEADER='do-connecting-ip')
    def test_limit_per_ip(self):
        '''Test that one address is limited without affecting others, and only for a while'''
        bot = {'do-connecting-ip': '192.0.2.1'}
        for number in range(MAX_PER_IP):
            self.assertEqual(self.post(number, headers=bot).status_code, 302)

        self.assertContains(self.post(100, headers=bot), 'För många konton', status_code=429)
        self.assertEqual(len(mail.outbox), MAX_PER_IP)
        self.assertFalse(User.objects.filter(username='person100').exists())

        self.assertEqual(self.post(101, headers={'do-connecting-ip': '192.0.2.2'}).status_code, 302)

        EmailAttempt.objects.update(created_time=timezone.now() - timedelta(hours=2))
        self.assertEqual(self.post(100, headers=bot).status_code, 302)

    @override_settings(CLIENT_IP_HEADER='do-connecting-ip')
    def test_limit_per_ipv6_network(self):
        '''Test that changing address within an IPv6 network does not avoid the limit'''
        for number in range(MAX_PER_IP):
            self.post(number, headers={'do-connecting-ip': f'2001:db8::{number + 1}'})
        response = self.post(100, headers={'do-connecting-ip': '2001:db8::ffff'})
        self.assertEqual(response.status_code, 429)

    @override_settings(CLIENT_IP_HEADER='do-connecting-ip')
    def test_invalid_signups_are_not_counted(self):
        '''Test that mistakes in the form do not count towards the limit'''
        for _ in range(MAX_PER_IP + 1):
            self.post(password2='fel', headers={'do-connecting-ip': '192.0.2.1'})
        self.assertRedirects(self.post(headers={'do-connecting-ip': '192.0.2.1'}), '/auth/login')

    def test_no_ip_limit_without_configured_header(self):
        '''Test that visitors sharing a proxy are not limited together when the header is not configured'''
        for number in range(MAX_PER_IP + 1):
            self.assertEqual(self.post(number).status_code, 302)
