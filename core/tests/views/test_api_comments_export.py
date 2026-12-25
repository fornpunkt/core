import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ...models import Comment


class CommentsExportTest(TestCase):
    """Tests for the comments export"""

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="test", password="12345")
        other_user = User.objects.create_user(username="other", password="12345")
        raa_lamning = "401055fc-e795-4e2c-8e34-c45dfde18e61"
        cls.comment = Comment.objects.create(user=cls.user, content="Min kommentar", raa_lamning=raa_lamning)
        Comment.objects.create(user=other_user, content="Annan kommentar", raa_lamning=raa_lamning)

    def test_requires_login(self):
        for query in ("", "?scope=all"):
            with self.subTest(query=query):
                response = self.client.get(reverse("api_comments_export") + query)
                self.assertEqual(response.status_code, 403)

    def test_user_only_gets_own_comments(self):
        self.client.force_login(self.user)
        for query in ("", "?scope=all"):
            with self.subTest(query=query):
                response = self.client.get(reverse("api_comments_export") + query)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(json.loads(response.content)["@graph"], [self.comment.json_ld])
