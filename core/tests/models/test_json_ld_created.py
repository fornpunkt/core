from datetime import datetime, timedelta, timezone

from django.contrib.auth.models import User
from django.test import SimpleTestCase

from ...models import Annotation, Comment, LamningWikipediaLink


class JsonLdCreatedTest(SimpleTestCase):
    '''Tests that annotations are timestamped with valid xsd:dateTime values'''

    def test_created(self):
        uuid = 'ca8d4036-5a16-4da6-80c9-8c0925b5b222'
        created_time = datetime(2026, 12, 25, 15, 12, 5, 123456, tzinfo=timezone(timedelta(hours=1)))

        for annotation in (
            Annotation(id=1, subject=uuid),
            LamningWikipediaLink(id=1, kmr_lamning=uuid),
            Comment(id=1, raa_lamning=uuid, user=User(username='test')),
        ):
            with self.subTest(model=type(annotation).__name__):
                annotation.created_time = created_time
                self.assertEqual(annotation.json_ld['created'], '2026-12-25T14:12:05Z')
