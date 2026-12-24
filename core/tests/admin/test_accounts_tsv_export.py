import csv
import io

from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse


class AccountsTsvExportTest(TestCase):
    """Tests related to the TSV export of accounts in the admin UI"""

    def setUp(self):
        self.admin = User.objects.create_superuser(username="admin", password="12345")
        self.user = User.objects.create_user(
            username="testuser",
            email="test@example.com",
            password="12345",
            first_name="Åsa",
        )
        self.url = reverse("admin:auth_user_changelist")

    def export(self, *users):
        return self.client.post(
            self.url,
            {"action": "export_as_tsv", "_selected_action": [u.pk for u in users]},
        )

    def rows(self, response):
        content = io.StringIO(response.content.decode("utf-8"), newline="")
        return list(csv.DictReader(content, delimiter="\t"))

    def test_export_selected_accounts(self):
        """Tests that only the selected accounts are exported"""
        self.client.force_login(self.admin)
        response = self.export(self.user)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"], "text/tab-separated-values; charset=utf-8"
        )
        self.assertIn("accounts.tsv", response["Content-Disposition"])
        self.assertEqual(
            self.rows(response),
            [
                {
                    "id": str(self.user.pk),
                    "username": "testuser",
                    "display_name": "Åsa",
                    "email": "test@example.com",
                    "is_active": "True",
                    "is_staff": "False",
                    "date_joined": self.user.date_joined.isoformat(),
                    "last_login": "",
                }
            ],
        )

    def test_export_requires_permission(self):
        """Tests that staff need permission to view users in order to export"""
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)
        self.assertEqual(self.export(self.admin).status_code, 403)

        self.user.user_permissions.add(Permission.objects.get(codename="view_user"))
        self.assertEqual(len(self.rows(self.export(self.admin))), 1)
