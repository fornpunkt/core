import re
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.utils import timezone

from ...forms import SIGNUP_MAX_SECONDS, make_signup_token


def token_opened(seconds_ago):
    '''Returns a form token from a form opened the given number of seconds ago'''
    opened = timezone.now().timestamp() - seconds_ago
    with mock.patch('django.core.signing.time.time', return_value=opened):
        return make_signup_token()


class SignupTest(TestCase):
    '''Test for the signup view and its protection against bots'''

    def post(self, **changes):
        data = {
            'username': 'person',
            'email': 'person@example.com',
            'password1': '31(21)2HJHJ',
            'password2': '31(21)2HJHJ',
            'accepted_terms': 'on',
            'homepage': '',
            'form_token': token_opened(20),
            **changes,
        }
        return self.client.post('/auth/signup', data)

    def assertBlocked(self, response, message):
        self.assertContains(response, message)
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
