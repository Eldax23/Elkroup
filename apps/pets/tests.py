import io
import os
import tempfile
from datetime import datetime , timedelta , timezone as dt_timezone
from unittest import mock

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError , transaction
from django.test import Client , TransactionTestCase , override_settings
from django.utils import timezone
from rest_framework.test import APIClient , APITestCase

from apps.users.models import User
from config.testing import run_together
from .models import CareSheet , Pet , PetPhoto


def create_users():
    return [
        User.objects.create_user(username=name , email=f'{name}@example.com' , password='StrongPass123!')
        for name in ('alice' , 'bob')
    ]


def photo(file_format='PNG' , size=(4 , 2) , exif=None):
    file = io.BytesIO()
    Image.new('RGB' , size).save(file , file_format , **({'exif': exif} if exif else {}))
    return SimpleUploadedFile(f'home.{file_format.lower()}' , file.getvalue() , f'image/{file_format.lower()}')


class PetTests(APITestCase):
    def setUp(self):
        self.alice , self.bob = create_users()
        self.pet = Pet.objects.create(owner=self.alice , name='Mishmish' , species='cat')
        self.url = f'/api/pets/{self.pet.pk}/'
        self.client.force_authenticate(self.alice)

    def test_anonymous_users_get_401(self):
        self.client.force_authenticate(None)
        for url in ('/api/pets/' , self.url , self.url + 'care-sheet/' , '/api/users/alice/pets/'):
            self.assertEqual(self.client.get(url).status_code , 401 , url)

    def test_add_a_pet(self):
        self.client.force_authenticate(self.bob)
        # the owner is always the current user
        data = {'name': 'Rex' , 'species': 'dog' , 'vaccinated': True , 'owner': self.alice.pk}
        res = self.client.post('/api/pets/' , data , format='json')
        self.assertEqual(res.status_code , 201)
        self.assertEqual(res.data['owner']['username'] , 'bob')
        self.assertNotIn('email' , res.data['owner'])
        # true , and null for what the owner didn't say
        self.assertEqual((res.data['vaccinated'] , res.data['neutered']) , (True , None))
        self.assertEqual([pet['name'] for pet in self.client.get('/api/pets/').data] , ['Rex'])
        self.assertEqual([pet['name'] for pet in self.client.get('/api/users/alice/pets/').data] , ['Mishmish'])

    def test_not_answered_in_a_form_upload(self):
        # sent as a form instead of json
        res = self.client.post('/api/pets/' , {'name': 'Rex' , 'species': 'dog'})
        self.assertIsNone(res.data['vaccinated'])

    def test_invalid_pets(self):
        future = timezone.localdate() + timedelta(days=2)
        for data in ({'species': 'dragon'} , {'name': ''} , {'birth_date': future.isoformat()} , {'about': 'x' * 2001}):
            self.assertEqual(self.client.patch(self.url , data , format='json').status_code , 400 , data)

    def test_born_today_in_another_timezone(self):
        # it's 1 am in cairo , but still the day before in utc
        now = datetime(2026 , 1 , 1 , 23 , tzinfo=dt_timezone.utc)
        with mock.patch('django.utils.timezone.now' , return_value=now):
            res = self.client.patch(self.url , {'birth_date': '2026-01-02'})
        self.assertEqual(res.status_code , 200)

    def test_only_the_owner_can_change_a_pet(self):
        self.assertEqual(self.client.patch(self.url , {'name': 'Simba'}).data['name'] , 'Simba')
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(self.url).status_code , 200)
        self.assertEqual(self.client.patch(self.url , {'name': 'x'}).status_code , 403)
        self.assertEqual(self.client.delete(self.url).status_code , 403)
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.delete(self.url).status_code , 204)

    def test_owner_history(self):
        # changing the pet doesn't add another owner
        self.client.patch(self.url , {'name': 'Simba'})
        owners = self.client.get(self.url).data['owners']
        self.assertEqual([(row['owner']['username'] , row['ended_at']) for row in owners] , [('alice' , None)])

        with self.assertRaises(IntegrityError) , transaction.atomic():
            self.pet.ownerships.create(owner=self.bob)

        # the history stays after a previous owner deletes his account
        self.pet.ownerships.create(owner=self.bob , ended_at=timezone.now())
        self.bob.delete()
        self.assertEqual([row['owner'] is None for row in self.client.get(self.url).data['owners']] , [False , True])

    def test_pets_are_fetched_without_extra_queries(self):
        for i in range(5):
            Pet.objects.create(owner=self.alice , name=str(i) , species='cat')
        # the pets , their photos , their ownerships and the previous owners
        with self.assertNumQueries(4):
            self.client.get('/api/pets/')

    def test_admin_cannot_skip_the_rules(self):
        admin = User.objects.create_superuser(username='admin' , email='admin@example.com' , password='StrongPass123!')
        # the admin pages use sessions instead of tokens
        client = Client()
        client.force_login(admin)
        self.assertEqual(client.get('/admin/pets/petphoto/').status_code , 200)
        self.assertEqual(client.get('/admin/pets/petphoto/add/').status_code , 403)

        url = f'/admin/pets/pet/{self.pet.pk}/change/'
        data = {'name': 'Simba' , 'species': 'cat' , 'sex': 'male' , 'owner': self.bob.pk}
        self.assertEqual(client.post(url , data).status_code , 302)
        self.pet.refresh_from_db()
        self.assertEqual((self.pet.name , self.pet.owner) , ('Simba' , self.alice))


class CareSheetTests(APITestCase):
    def setUp(self):
        self.alice , self.bob = create_users()
        self.pet = Pet.objects.create(owner=self.alice , name='Mishmish' , species='cat')
        self.url = f'/api/pets/{self.pet.pk}/care-sheet/'
        self.client.force_authenticate(self.alice)

    def test_owner_can_fill_it(self):
        self.assertEqual(self.client.get(self.url).data['food'] , '')
        res = self.client.patch(self.url , {'food': 'twice a day' , 'vet_phone': '+20 100 123 4567'})
        self.assertEqual((res.status_code , res.data['food']) , (200 , 'twice a day'))
        self.assertEqual(CareSheet.objects.count() , 1)
        self.assertEqual(self.client.patch(self.url , {'vet_phone': 'call me'}).status_code , 400)

    def test_nobody_else_can_see_it(self):
        CareSheet.objects.create(pet=self.pet , emergency_phone='01001234567')
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(self.url).status_code , 403)
        self.assertEqual(self.client.patch(self.url , {'food': 'x'}).status_code , 403)
        for url in (f'/api/pets/{self.pet.pk}/' , '/api/users/alice/pets/'):
            self.assertNotContains(self.client.get(url) , '01001234567')


# the files are only deleted after the transaction ends , which doesn't happen in a normal TestCase
class PetPhotoTests(TransactionTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = os.path.join(folder.name , 'pets')
        settings = override_settings(MEDIA_ROOT=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)

        self.alice , self.bob = create_users()
        self.pet = Pet.objects.create(owner=self.alice , name='Mishmish' , species='cat')
        self.url = f'/api/pets/{self.pet.pk}/photos/'
        self.client = APIClient()
        self.client.force_authenticate(self.alice)

    def upload(self , image):
        return self.client.post(self.url , {'image': image} , format='multipart')

    def test_add_and_delete_photos(self):
        first , second = [self.upload(photo(file_format)) for file_format in ('PNG' , 'WEBP')]
        self.assertEqual((first.status_code , second.status_code) , (201 , 201))
        photos = self.client.get(f'/api/pets/{self.pet.pk}/').data['photos']
        self.assertEqual([p['id'] for p in photos] , [first.data['id'] , second.data['id']])
        self.assertEqual(len(os.listdir(self.folder)) , 2)

        # the file is deleted with the photo , and when the pet is deleted
        self.assertEqual(self.client.delete(f"{self.url}{first.data['id']}/").status_code , 204)
        self.assertEqual(len(os.listdir(self.folder)) , 1)
        self.client.delete(f'/api/pets/{self.pet.pk}/')
        self.assertEqual(os.listdir(self.folder) , [])

    def test_only_the_owner_can_change_photos(self):
        pk = self.upload(photo()).data['id']
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.upload(photo()).status_code , 403)
        self.assertEqual(self.client.delete(f'{self.url}{pk}/').status_code , 404)
        self.assertEqual(PetPhoto.objects.count() , 1)

    def test_location_is_removed(self):
        exif = Image.Exif()
        # the photo is rotated , and it has a gps location
        exif[0x0112] = 6
        exif.get_ifd(0x8825).update({1: 'N' , 2: (30.0 , 2.0 , 0.0)})
        image = photo('JPEG' , exif=exif)
        self.assertTrue(Image.open(image).getexif().get_ifd(0x8825))
        image.seek(0)

        self.assertEqual(self.upload(image).status_code , 201)
        with Image.open(PetPhoto.objects.get().image.path) as saved:
            self.assertEqual(dict(saved.getexif()) , {})
            self.assertEqual(saved.size , (2 , 4))
        self.assertNotIn('home' , PetPhoto.objects.get().image.name)

    def test_large_photos_are_resized(self):
        self.upload(photo(size=(4096 , 1024)))
        with Image.open(PetPhoto.objects.get().image.path) as saved:
            self.assertEqual(saved.size , (2048 , 512))

    def test_invalid_photos(self):
        noise = Image.effect_noise((200 , 200) , 50)
        file = io.BytesIO()
        noise.save(file , 'JPEG')
        files = {
            'not an image': b'hello',
            'cut in half': file.getvalue()[:len(file.getvalue()) // 2],
            'gif': photo('GIF').read(),
            'too many pixels': photo(size=(10000 , 5001)).read(),
            'too large': photo().read() + b'0' * 10 * 1024 * 1024,
        }
        for name , content in files.items():
            res = self.upload(SimpleUploadedFile('pic.jpg' , content , 'image/jpeg'))
            self.assertEqual((res.status_code , set(res.data)) , (400 , {'image'}) , name)

    def test_broken_hidden_info(self):
        # pillow can raise any error while reading it , not just the expected ones
        with mock.patch('apps.pets.images.ImageOps.exif_transpose' , side_effect=TypeError):
            self.assertEqual(self.upload(photo()).status_code , 400)

    def test_photos_limit(self):
        for _ in range(PetPhoto.LIMIT - 1):
            PetPhoto.objects.create(pet=self.pet , image='pets/x.png')

        def upload():
            client = APIClient()
            client.force_authenticate(self.alice)
            return client.post(self.url , {'image': photo()} , format='multipart').status_code

        # only one place is left
        self.assertEqual(sorted(run_together(upload , times=4)) , [201 , 400 , 400 , 400])

    def test_deleting_the_pet_while_uploading_photos(self):
        def send(method , url , data=None):
            client = APIClient()
            client.force_authenticate(self.alice)
            return getattr(client , method)(url , data , format='multipart').status_code

        requests = [('post' , self.url , {'image': photo()}) for _ in range(6)]
        requests += [('delete' , f'/api/pets/{self.pet.pk}/')] * 2
        statuses = run_together(lambda: send(*requests.pop()))
        self.assertEqual(statuses.count(204) , 1 , statuses)
        self.assertLessEqual(set(statuses) , {201 , 204 , 404})
        self.assertFalse(PetPhoto.objects.exists())
        self.assertEqual(os.listdir(self.folder) if os.path.exists(self.folder) else [] , [])
