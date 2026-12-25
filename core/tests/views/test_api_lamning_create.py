import json

from django.contrib.auth.models import User
from django.http import HttpRequest
from django.test import TestCase, Client
from django.urls import reverse
from django.middleware.csrf import get_token

from ...models import AccessToken, Lamning

class LamningCreateViewTestCase(TestCase):
    '''Tests for the view responsible for creating annotation links'''
    @classmethod
    def setUpTestData(cls):
        # Create a user
        cls.user = User.objects.create_user(
            username='testuser',
            password='12345',
        )
        cls.user.save()

        # create an access token for the user with read rights
        access_token = AccessToken.objects.create(
            user=cls.user,
            rights='w',
        )
        access_token.save()
        cls.user_access_token_write = access_token.token

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.url = reverse('api_lamning_create')

    def test_bad_access_token(self):
        # Test with an invalid access token
        response = self.client.post(
            self.url,
            data=json.dumps({'lamning': 'test'}), # we don't care about the content of the request
            content_type='application/geo+json',
            HTTP_AUTHORIZATION='Token invalid_token'
        )
        self.assertEqual(response.status_code, 403)

    def test_no_access_token_but_authenticated_user_no_csrf(self):
        # Test with no access token but authenticated user and no CSRF token
        self.client.login(username='testuser', password='12345')
        response = self.client.post(
            self.url,
            data=json.dumps({'lamning': 'test'}), # we don't care about the content of the request
            content_type='application/geo+json',
        )
        self.assertEqual(response.status_code, 403)

    def test_no_access_token_but_authenticated_user_with_bad_csrf(self):
        # Test with no access token but authenticated user and bad CSRF token
        self.client.login(username='testuser', password='12345')
        response = self.client.post(
            self.url,
            data=json.dumps({'lamning': 'test'}), # we don't care about the content of the request
            content_type='application/geo+json',
            HTTP_X_CSRFTOKEN='invalid_token'
        )
        self.assertEqual(response.status_code, 403)

    def test_no_access_token_but_authenticated_user_with_valid_csrf(self):
        # Test with no access token but authenticated user and valid CSRF token
        self.client.login(username='testuser', password='12345')

        # GET request to set the CSRF cookie
        self.client.get('/lamning/skapa-flera')

        csrf_token = self.client.cookies['csrftoken'].value

        response = self.client.post(
            self.url,
            data=json.dumps({'lamning': 'test'}), # we don't care about the content of the request
            content_type='application/geo+json',
            HTTP_X_CSRFTOKEN=csrf_token
        )
        self.assertEqual(response.status_code, 400)

    def post_with_token(self, body):
        return self.client.post(
            self.url,
            data=body if isinstance(body, (str, bytes)) else json.dumps(body),
            content_type='application/geo+json',
            HTTP_AUTHORIZATION=f'Token {self.user_access_token_write}'
        )

    def feature_collection(self, **properties):
        return {
            'type': 'FeatureCollection',
            'features': [{
                'type': 'Feature',
                'properties': {
                    'title': 'Stensättning',
                    'description': 'Rund stensättning.',
                    'tags': 'stensättning, grav',
                    'observation_type': 'MO',
                    **properties,
                },
                'geometry': {'type': 'Point', 'coordinates': [18.29, 57.64]},
            }],
        }

    def test_response_describes_the_created_lamning(self):
        response = self.post_with_token(self.feature_collection())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response['Content-Type'], 'application/geo+json')

        lamning = Lamning.objects.get()
        feature = json.loads(response.content)
        self.assertEqual(feature['type'], 'Feature')
        self.assertEqual(feature['geometry'], {'type': 'Point', 'coordinates': [18.29, 57.64]})
        self.assertCountEqual(feature['properties'].pop('tags'), ['stensättning', 'grav'])
        self.assertEqual(feature['properties'], {
            'title': 'Stensättning',
            'description': 'Rund stensättning.',
            'lamning_id': lamning.hashid,
            'uri': f'https://fornpunkt.se/lamning/{lamning.hashid}',
            'creator': 'testuser',
            'observation_type': 'maskin',
        })

    def test_malformed_body(self):
        bodies = [
            '{',
            '',
            b'\xff',
            [],
            {'features': None},
            {'features': {'a': 1}},
            {'features': [None]},
            {'features': [{}]},
            {'features': [{'properties': None}]},
        ]
        for body in bodies:
            with self.subTest(body=body):
                self.assertEqual(self.post_with_token(body).status_code, 400)
        self.assertFalse(Lamning.objects.exists())

    def test_invalid_tags(self):
        for tags in (['stensättning', 'grav'], [], 1, None, '', ' '):
            with self.subTest(tags=tags):
                self.assertEqual(self.post_with_token(self.feature_collection(tags=tags)).status_code, 400)
        self.assertFalse(Lamning.objects.exists())
