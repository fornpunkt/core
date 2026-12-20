import json
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from core import kmr
from core.models import KMRLamning, KMRLamningType
from core.tests.kmr.test_kmr import fornsok

UUID = "30000000-0000-4000-8000-000000000001"


class KMRViewsTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        record = fornsok(UUID, lamningsnummer="L1950:8166")
        record["legacy"] = {"raa_nummer": "Årsunda 670"}
        record["publicerad_av_organisation"] = "Riksantikvarieämbetet"
        kmr.ingest(record)

    def setUp(self):
        patcher = mock.patch.object(kmr, "fetch_fornsok", side_effect=kmr.RecordNotFound)
        self.fetch = patcher.start()
        self.addCleanup(patcher.stop)

    def test_lamning_page_uses_local_copy(self):
        response = self.client.get(reverse("raa_lamning", kwargs={"record_id": UUID}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "L1950:8166")
        self.assertContains(response, "dataProjection: 'EPSG:4326'")
        self.fetch.assert_not_called()

    def test_lamning_page_fetches_and_stores_unknown_lamningar(self):
        uuid = "30000000-0000-4000-8000-000000000002"
        self.fetch.side_effect = None
        self.fetch.return_value = fornsok(uuid, lamningsnummer="L2026:1")
        response = self.client.get(reverse("raa_lamning", kwargs={"record_id": uuid}))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(KMRLamning.objects.filter(uuid=uuid, lamningsnummer="L2026:1").exists())

    def test_lamning_page_404(self):
        response = self.client.get(reverse("raa_lamning", kwargs={"record_id": "30000000-0000-4000-8000-000000000009"}))
        self.assertEqual(response.status_code, 404)

    def test_removed_lamning_404(self):
        KMRLamning.objects.filter(uuid=UUID).update(status="removed")
        response = self.client.get(reverse("raa_lamning", kwargs={"record_id": UUID}))
        self.assertEqual(response.status_code, 404)

    def test_lamning_page_upstream_error(self):
        self.fetch.side_effect = ConnectionError
        response = self.client.get(reverse("raa_lamning", kwargs={"record_id": "30000000-0000-4000-8000-000000000009"}))
        self.assertEqual(response.status_code, 504)

    def test_comment_feed(self):
        response = self.client.get(reverse("raa_lamning_comment_rss", kwargs={"record_id": UUID}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "L1950:8166")

    def test_l_number_redirection(self):
        for number in ["L1950:8166", "Årsunda 670"]:
            response = self.client.get(reverse("l_number_redirection", kwargs={"l_number": number}))
            self.assertEqual(response.url, reverse("raa_lamning", kwargs={"record_id": UUID}))
        response = self.client.get(reverse("l_number_redirection", kwargs={"l_number": "L1950:8166"}) + "?target=kulturarvsdata")
        self.assertEqual(response.url, f"https://kulturarvsdata.se/raa/lamning/{UUID}")
        response = self.client.get(reverse("l_number_redirection", kwargs={"l_number": "L1950:1"}))
        self.assertEqual(response.status_code, 404)

    def test_type_list(self):
        KMRLamningType.objects.create(name="Område med skogsbrukslämningar", raa_id=121, slug="omrade", description="Test")
        response = self.client.get(reverse("raa_type", kwargs={"slug": "omrade"}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("raa_lamning", kwargs={"record_id": UUID}))
        self.assertEqual(response.context["paginator"].count, 1)
