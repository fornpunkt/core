from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class MultiCreateLamningViewTest(TestCase):
    '''Tests for the view for registering multiple lamnings at once'''
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='testuser', password='12345')
        cls.url = reverse('create_multiple_lamning')

    def test_signed_out_user_is_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f'{settings.LOGIN_URL}?next={self.url}')

    def test_signed_in_user_without_groups_has_access(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'core/lamnings/lamning_create_multiple.html')

    def test_signed_in_user_is_shown_links(self):
        self.client.force_login(self.user)
        for page in ('dashboard', 'create_lamning'):
            with self.subTest(page=page):
                self.assertContains(self.client.get(reverse(page)), f'href="{self.url}"')

    def test_signed_out_user_is_not_shown_link(self):
        response = self.client.get(reverse('tag_list'))
        self.assertNotContains(response, f'href="{self.url}"')
