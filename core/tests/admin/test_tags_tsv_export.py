import csv
import io

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ...models import CustomTag


class TagsTsvExportTest(TestCase):
    """Tests related to the TSV export of tags in the admin UI"""

    def test_export_selected_tags(self):
        """Tests that only the selected tags are exported, with their text intact"""
        self.client.force_login(
            User.objects.create_superuser(username="admin", password="12345")
        )
        CustomTag.objects.create(name="Kolbotten")
        tag = CustomTag.objects.create(
            name="Resmila",
            description='En "mila"\tmed\nflera rader',
            wikipedia="https://sv.wikipedia.org/wiki/Kolmila",
        )

        response = self.client.post(
            reverse("admin:core_customtag_changelist"),
            {"action": "export_as_tsv", "_selected_action": [tag.pk]},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("tags.tsv", response["Content-Disposition"])
        content = io.StringIO(response.content.decode("utf-8"), newline="")
        self.assertEqual(
            list(csv.DictReader(content, delimiter="\t")),
            [
                {
                    "id": str(tag.pk),
                    "name": "Resmila",
                    "slug": "resmila",
                    "description": 'En "mila"\tmed\nflera rader',
                    "wikipedia": "https://sv.wikipedia.org/wiki/Kolmila",
                    "created_time": tag.created_time.isoformat(),
                    "changed_time": tag.changed_time.isoformat(),
                }
            ],
        )
