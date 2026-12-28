import struct
import tempfile
import zlib
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from haico import settings

from .models import Infoscreen, InfoscreenContent


def png(width: int, height: int) -> bytes:
    """Return a black png image with the given dimensions."""

    def chunk(name: bytes, data: bytes) -> bytes:
        return struct.pack('>I', len(data)) + name + data \
            + struct.pack('>I', zlib.crc32(name + data))

    header = struct.pack('>IIBBBBB', width, height, 8, 0, 0, 0, 0)
    pixels = zlib.compress(bytes((width + 1) * height))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) \
        + chunk(b'IDAT', pixels) + chunk(b'IEND', b'')


class InfoscreenTest(TestCase):
    def setUp(self):
        self.group = Group.objects.create(name='test group')
        self.user = User.objects.create(username='user',
                                        email='user@example.com')
        self.user.groups.add(self.group)
        self.screen = Infoscreen.objects.create(name='k1')

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.object(settings, 'INFOSCREEN_FILES_FOLDER',
                                  folder.name)
        patch.start()
        self.addCleanup(patch.stop)

    def upload(self, data: bytes):
        return self.client.post(
            reverse('infoscreen_new_content'),
            {'file': SimpleUploadedFile('test.png', data),
             'title': 'Test title',
             'group': self.group.id,
             'screens': [self.screen.id]},
            headers={'user-agent': 'test'})

    def test_export_only_contains_current_content(self):
        today = date.today()
        for title, valid_until in (('current', today + timedelta(days=1)),
                                   ('expired', today - timedelta(days=1))):
            InfoscreenContent.objects.create(
                file_url=f'http://127.0.0.1/{title}.png', title=title,
                group=self.group, valid_until=valid_until,
                submitter=self.user, submission_time=timezone.now())

        response = self.client.get(reverse('infoscreen_index'))
        self.assertContains(response, 'current.png')
        self.assertNotContains(response, 'expired.png')

        response = self.client.get(reverse('infoscreen_index'),
                                   {'_export': 'json'})
        self.assertEqual([c['Title'] for c in response.json()], ['current'])

    def test_new_content_requires_login(self):
        response = self.client.get(reverse('infoscreen_new_content'))
        self.assertRedirects(response, '/accounts/login/?next='
                             + reverse('infoscreen_new_content'),
                             fetch_redirect_response=False)

    def test_upload(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('infoscreen_new_content'),
                                   headers={'user-agent': 'test'})
        self.assertContains(response, 'test group')

        data = png(1920, 1080)
        self.assertRedirects(self.upload(data), reverse('infoscreen_index'))

        content = InfoscreenContent.objects.get()
        path = content.file_url.removeprefix(f'{settings.BASE_URL}/')
        self.assertEqual(Path(path).read_bytes(), data)
        self.assertEqual(list(content.screens.all()), [self.screen])
        self.assertIn(content.file_url, mail.outbox[0].body)

    def test_upload_with_wrong_dimensions(self):
        self.client.force_login(self.user)
        self.assertContains(self.upload(png(100, 100)), '100x100')
        self.assertFalse(InfoscreenContent.objects.exists())
