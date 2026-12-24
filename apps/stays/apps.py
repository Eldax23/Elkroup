from django.apps import AppConfig


class StaysConfig(AppConfig):
    name = 'apps.stays'

    def ready(self):
        from . import signals  # noqa: F401
