import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


# for the files that only some users can see , they are outside MEDIA_ROOT so they don't have a public link
# each one needs a view that checks who is asking for it
class PrivateStorage(FileSystemStorage):
    @property
    def base_location(self):
        return settings.PRIVATE_MEDIA_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self , name):
        raise ValueError("private files don't have a public url")
