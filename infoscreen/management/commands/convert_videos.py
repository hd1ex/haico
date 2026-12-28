import fcntl
import os
from datetime import date
from pathlib import Path
from subprocess import CalledProcessError

from django.core.management.base import BaseCommand
from django.db.models import Q

from haico import settings
from infoscreen.models import InfoscreenContent
from infoscreen.video import convert_video, is_video, needs_conversion


class Command(BaseCommand):
    help = 'Converts all videos which are not expired to H.264 if needed.'

    def handle(self, *args, **options):
        # Wait for other running conversions. The lock is released on exit.
        lock = os.open(settings.INFOSCREEN_FILES_FOLDER, os.O_RDONLY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.convert_all()
        finally:
            os.close(lock)

    def convert_all(self):
        base_url = f'{settings.BASE_URL}/'

        for content in InfoscreenContent.objects.filter(
                Q(valid_until__gte=date.today()) | Q(valid_until=None),
                file_url__startswith=base_url
                + f'{settings.INFOSCREEN_FILES_FOLDER}/'):
            file = Path(content.file_url.removeprefix(base_url))
            if not is_video(file):
                continue

            try:
                if not needs_conversion(file):
                    continue
                self.stdout.write(f'Converting {file}')
                target = convert_video(file)
            except CalledProcessError as err:
                self.stderr.write(f'Unable to convert {file}: {err}')
                continue

            content.file_url = f'{base_url}{target}'
            content.save(update_fields=['file_url'])
