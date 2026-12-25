import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from ...models import AccessToken, CustomTag, KMRLamningType


class RaaTypeJsonLdTest(TestCase):
    """Tests for the JSON-LD representations of KMR lamning types"""

    @classmethod
    def setUpTestData(cls):
        cls.tag = CustomTag.objects.create(name="kolbotten", slug="kolbotten")
        cls.kolning = KMRLamningType.objects.create(
            name="Kolningsanläggning",
            raa_id=1080,
            slug="kolningsanlaggning",
            description="Plats för framställning av träkol.",
            other_comments="Jfr Kolarkoja.",
            protection_description="Bedöms som fornlämning om den tillkommit före 1850.",
        )
        cls.kolning.related_tags.add(cls.tag)
        cls.bengomma = KMRLamningType.objects.create(name="Bengömma", raa_id=1005, slug="bengomma")

    def assert_jsonld_response(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/ld+json")
        self.assertEqual(response["Access-Control-Allow-Origin"], "*")

    def test_type_jsonld(self):
        response = self.client.get("/raa/typer/kolningsanlaggning.jsonld")
        self.assert_jsonld_response(response)

        self.assertEqual(
            json.loads(response.content)["@graph"],
            {
                "@type": "schema:DefinedTerm",
                "@id": "https://fornpunkt.se/raa/typer/kolningsanlaggning",
                "schema:name": "Kolningsanläggning",
                "schema:url": {"@id": "https://fornpunkt.se/raa/typer/kolningsanlaggning"},
                "schema:sameAs": {"@id": "https://app.raa.se/open/fornsok/lamningstyp/definition?id=1080"},
                "schema:description": "Plats för framställning av träkol.",
                "skos:note": "Jfr Kolarkoja.",
                "schema:additionalProperty": {
                    "@type": "schema:PropertyValue",
                    "schema:name": "Skyddsbedömning",
                    "schema:value": "Bedöms som fornlämning om den tillkommit före 1850.",
                },
                "schema:isRelatedTo": [{"@id": "https://fornpunkt.se/tagg/kolbotten"}],
            },
        )

    def test_optional_properties_are_omitted(self):
        self.assertNotIn("schema:description", self.bengomma.json_ld)
        self.assertNotIn("skos:note", self.bengomma.json_ld)
        self.assertNotIn("schema:additionalProperty", self.bengomma.json_ld)
        self.assertNotIn("schema:isRelatedTo", self.bengomma.json_ld)

    def test_unknown_type(self):
        response = self.client.get(reverse("raa_type_jsonld", args=("finns-inte",)))
        self.assertEqual(response.status_code, 404)

    def test_content_negotiation(self):
        url = reverse("raa_type", args=("bengomma",))
        for accept in ("application/ld+json", "application/json"):
            with self.subTest(accept=accept):
                self.assert_jsonld_response(self.client.get(url, headers={"accept": accept}))

    @patch("core.views.get_soch_search_result", return_value={"total": 0, "results": []})
    def test_html_is_default_and_links_to_jsonld(self, _):
        url = reverse("raa_type", args=("bengomma",))
        for headers in ({}, {"accept": "text/html,application/xml;q=0.9,*/*;q=0.8"}):
            with self.subTest(headers=headers):
                response = self.client.get(url, headers=headers)
                self.assertTemplateUsed(response, "core/raa_type.html")
                self.assertContains(response, 'href="/raa/typer/bengomma.jsonld" rel="alternate"')

    def test_export(self):
        admin = User.objects.create_user(username="admin", password="12345", is_superuser=True)
        self.client.force_login(admin)

        # session, user, types, and one query for all of the types' tags
        with self.assertNumQueries(4):
            response = self.client.get("/apis/export/kmr-lamning-types")
        self.assert_jsonld_response(response)

        graph = json.loads(response.content)["@graph"]
        self.assertEqual(graph, [self.bengomma.json_ld, self.kolning.json_ld])

    def test_export_with_access_token(self):
        admin = User.objects.create_user(username="admin", password="12345", is_superuser=True)
        token = AccessToken.objects.create(user=admin)
        response = self.client.get(
            reverse("api_kmr_lamning_types_export"), headers={"authorization": f"Token {token.token}"}
        )
        self.assert_jsonld_response(response)

    def test_export_requires_admin(self):
        url = reverse("api_kmr_lamning_types_export")
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(User.objects.create_user(username="test", password="12345"))
        self.assertEqual(self.client.get(url).status_code, 403)
