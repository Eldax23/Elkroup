from datetime import timedelta

from django.db import IntegrityError , transaction
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.users.models import User
from .models import Pet


def create_users():
    return [
        User.objects.create_user(username=name , email=f'{name}@example.com' , password='StrongPass123!')
        for name in ('alice' , 'bob')
    ]


class PetTests(APITestCase):
    def setUp(self):
        self.alice , self.bob = create_users()
        self.pet = Pet.objects.create(owner=self.alice , name='Mishmish' , species='cat')
        self.url = f'/api/pets/{self.pet.pk}/'
        self.client.force_authenticate(self.alice)

    def test_anonymous_users_get_401(self):
        self.client.force_authenticate(None)
        for url in ('/api/pets/' , self.url , '/api/users/alice/pets/'):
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
        tomorrow = timezone.localdate() + timedelta(days=1)
        for data in ({'species': 'dragon'} , {'name': ''} , {'birth_date': tomorrow.isoformat()} , {'about': 'x' * 2001}):
            self.assertEqual(self.client.patch(self.url , data , format='json').status_code , 400 , data)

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
