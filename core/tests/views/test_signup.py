import re

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase


class SignupTest(TestCase):
    '''Test for the signup view and its protection against bots'''

    data = {
        'username': 'person',
        'email': 'person@example.com',
        'password1': '31(21)2HJHJ',
        'password2': '31(21)2HJHJ',
        'accepted_terms': 'on',
        'homepage': '',
    }

    def test_signup_and_activation(self):
        '''Test that a person can sign up and activate the account'''
        self.assertRedirects(self.client.post('/auth/signup', self.data), '/auth/login')
        self.assertFalse(User.objects.get().is_active)
        self.assertEqual(len(mail.outbox), 1)

        path = re.search(r'/auth/activate/\S+', mail.outbox[0].body).group()
        self.client.get(path)
        self.assertTrue(User.objects.get().is_active)

    def test_hidden_field(self):
        '''Test that filling in the hidden field blocks the signup, and that the field is emptied for a retry'''
        self.assertContains(self.client.get('/auth/signup'), 'name="homepage"', count=1)

        response = self.client.post('/auth/signup', {**self.data, 'homepage': 'https://spam.example'})
        self.assertContains(response, 'Registreringen kunde inte skickas')
        self.assertNotContains(response, 'spam.example')
        self.assertFalse(User.objects.exists())
        self.assertEqual(mail.outbox, [])
