from datetime import date, timedelta

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Infoscreen, InfoscreenContent


class ContentApiTest(TestCase):
    def setUp(self):
        self.k1 = Infoscreen.objects.create(name='k1')
        self.k2 = Infoscreen.objects.create(name='k2')
        self.group = Group.objects.create(name='group')
        self.user = User.objects.create(username='user')

    def create_content(self, title: str, screens: list[Infoscreen],
                       **kwargs) -> InfoscreenContent:
        content = InfoscreenContent.objects.create(
            file_url=f'http://127.0.0.1/{title}.png', title=title,
            group=self.group, submitter=self.user,
            submission_time=timezone.now(), **kwargs)
        content.screens.set(screens)
        return content

    def get_content(self, **params) -> list[dict]:
        response = self.client.get(reverse('infoscreen_content_api'), params)
        return response.json()['content']

    def test_fields(self):
        today = date.today()
        content = self.create_content('a', [self.k1, self.k2],
                                      valid_until=today)
        self.assertEqual(self.get_content(), [{
            'id': content.id,
            'title': 'a',
            'file_url': 'http://127.0.0.1/a.png',
            'valid_from': None,
            'valid_until': today.isoformat(),
            'screens': ['k1', 'k2'],
        }])

    def test_filter_by_screen(self):
        self.create_content('a', [self.k1])
        self.create_content('b', [self.k1, self.k2])
        self.create_content('c', [self.k2])

        content = self.get_content(screen='k2')
        self.assertEqual([c['title'] for c in content], ['b', 'c'])
        self.assertEqual(content[0]['screens'], ['k1', 'k2'])
        self.assertEqual(self.get_content(screen='unknown'), [])

    def test_only_current_content(self):
        day = timedelta(days=1)
        self.create_content('old', [self.k1], valid_until=date.today() - day)
        self.create_content('new', [self.k1], valid_from=date.today() + day)
        self.assertEqual(self.get_content(), [])
