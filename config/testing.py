import io
from threading import Barrier , Thread

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection


# runs the function in many threads at the same moment , and returns all the results
# only works inside a TransactionTestCase , because each thread has its own database connection
def run_together(function , times=8):
    barrier = Barrier(times)
    results = []

    def run():
        try:
            barrier.wait(timeout=10)
            results.append(function())
        except Exception as error:
            results.append(error)
        finally:
            connection.close()

    threads = [Thread(target=run) for _ in range(times)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


# an image file that can be uploaded
def photo(file_format='PNG' , size=(4 , 2) , exif=None):
    file = io.BytesIO()
    Image.new('RGB' , size).save(file , file_format , **({'exif': exif} if exif else {}))
    return SimpleUploadedFile(f'home.{file_format.lower()}' , file.getvalue() , f'image/{file_format.lower()}')


# the hidden info of a rotated photo that was taken at some location
def location_exif():
    exif = Image.Exif()
    exif[0x0112] = 6
    exif.get_ifd(0x8825).update({1: 'N' , 2: (30.0 , 2.0 , 0.0)})
    return exif


# an email backend that always fails , like a mail server that is down
class BrokenEmailBackend:
    def __init__(self , *args , **kwargs):
        pass

    def send_messages(self , messages):
        raise ConnectionRefusedError('the mail server is down')
