import io
import uuid

from django.core.files.base import ContentFile
from PIL import Image , ImageOps
from rest_framework.serializers import ValidationError

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000
# the longest side of a saved photo
MAX_SIDE = 2048

# some phones save their photos as MPO , which is a jpeg with extra data
FORMATS = {'JPEG': 'JPEG' , 'MPO': 'JPEG' , 'PNG': 'PNG' , 'WEBP': 'WEBP'}


# returns a smaller copy of the photo without its hidden info
# phones save the location where the photo was taken , which is usually the home of the owner
def clean_photo(file):
    if file.size > MAX_FILE_SIZE:
        raise ValidationError("the photo can't be larger than 10 MB")

    file.seek(0)
    try:
        image = Image.open(file)
        file_format = FORMATS.get(image.format)
        if file_format is None:
            raise ValidationError('the photo must be a JPEG , PNG or WebP')
        if image.width * image.height > MAX_PIXELS:
            raise ValidationError('the photo has too many pixels')

        # the rotation is part of the hidden info , so apply it before removing it
        image = ImageOps.exif_transpose(image)
        image.thumbnail((MAX_SIDE , MAX_SIDE))
        # only keep what is needed to show the colors correctly
        image.info = {key: image.info[key] for key in ('transparency' , 'icc_profile') if key in image.info}

        result = io.BytesIO()
        image.save(result , file_format , quality=85)
    except ValidationError:
        raise
    except Exception:
        # a broken file can fail in many different ways while reading it
        raise ValidationError('the photo is broken')

    return ContentFile(result.getvalue() , name=f'{uuid.uuid4().hex}.{file_format.lower()}')
