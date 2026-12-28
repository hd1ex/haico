import subprocess
import tempfile
from datetime import date, timedelta
from pathlib import Path
from unittest import mock, skipUnless
from shutil import which

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from haico import settings

from .models import Infoscreen, InfoscreenContent
from .video import needs_conversion


def create_video(file: Path, codec: str):
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi',
                    '-i', 'testsrc=size=1920x1080:rate=50:duration=0.2',
                    '-c:v', codec, '-pix_fmt', 'yuv420p', file], check=True)


@skipUnless(which('ffmpeg'), 'ffmpeg is not installed')
class ConvertVideosTest(TestCase):
    def setUp(self):
        self.group = Group.objects.create(name='group')
        self.user = User.objects.create(username='user')
        self.user.groups.add(self.group)

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        patch = mock.patch.object(settings, 'INFOSCREEN_FILES_FOLDER',
                                  folder.name)
        patch.start()
        self.addCleanup(patch.stop)

    def create_content(self, file: Path, **kwargs) -> InfoscreenContent:
        return InfoscreenContent.objects.create(
            file_url=f'{settings.BASE_URL}/{file}', title='title',
            group=self.group, submitter=self.user,
            submission_time=timezone.now(), **kwargs)

    def convert(self, content: InfoscreenContent) -> str:
        with open('/dev/null', 'w') as null:
            call_command('convert_videos', stdout=null, stderr=null)
        content.refresh_from_db()
        return content.file_url

    def test_convert(self):
        file = self.folder / 'a.mov'
        create_video(file, 'mpeg4')
        content = self.create_content(file)

        url = self.convert(content)
        self.assertEqual(url, f'{settings.BASE_URL}/{file}.mp4')
        self.assertFalse(needs_conversion(Path(f'{file}.mp4')))
        self.assertTrue(file.exists())
        self.assertEqual(self.convert(content), url)

    def test_keep_other_files(self):
        h264 = self.folder / 'h264.mov'
        create_video(h264, 'libx264')
        broken = self.folder / 'broken.mov'
        broken.write_bytes(b'')
        expired = self.folder / 'expired.mov'
        create_video(expired, 'mpeg4')

        for file, valid_until in (
                (h264, None), (broken, None), (self.folder / 'a.png', None),
                (expired, date.today() - timedelta(days=1))):
            with self.subTest(file=file):
                content = self.create_content(file, valid_until=valid_until)
                url = content.file_url
                self.assertEqual(self.convert(content), url)

    @mock.patch('infoscreen.forms.start_video_conversion')
    def test_upload_starts_conversion(self, start_video_conversion):
        file = self.folder / 'upload.mov'
        create_video(file, 'mpeg4')
        screen = Infoscreen.objects.create(name='k1')

        self.client.force_login(self.user)
        self.client.post(
            reverse('infoscreen_new_content'),
            {'file': SimpleUploadedFile('a.mov', file.read_bytes()),
             'title': 'title', 'group': self.group.id,
             'screens': [screen.id]})
        self.assertTrue(InfoscreenContent.objects.exists())
        start_video_conversion.assert_called_once_with()
