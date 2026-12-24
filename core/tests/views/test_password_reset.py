from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase


class PasswordResetTest(TestCase):
    '''Test for the password reset view and its protection against bots'''

    @classmethod
    def setUpTestData(cls):
        User.objects.create_user('person', 'person@example.com', '31(21)2HJHJ')

    def test_password_reset(self):
        '''Test that a person can request a password reset'''
        response = self.client.post('/auth/password_reset/', {'email': 'person@example.com', 'homepage': ''})
        self.assertRedirects(response, '/auth/password_reset/done/')
        self.assertEqual(len(mail.outbox), 1)

    def test_hidden_field(self):
        '''Test that filling in the hidden field stops the email, and that the field is emptied for a retry'''
        self.assertContains(self.client.get('/auth/password_reset/'), 'name="homepage"', count=1)

        data = {'email': 'person@example.com', 'homepage': 'https://spam.example'}
        response = self.client.post('/auth/password_reset/', data)
        self.assertContains(response, 'Formuläret kunde inte skickas')
        self.assertNotContains(response, 'spam.example')
        self.assertEqual(mail.outbox, [])
