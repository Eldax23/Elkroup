from django.test import TransactionTestCase
from rest_framework.test import APIClient , APITestCase

from apps.pets.models import Pet
from apps.users.models import User
from config.testing import run_together
from .models import SitterProfile

DATA = {'governorate': 'cairo' , 'home_type': 'apartment' , 'accepts': ['cat']}


def create_user(name , **kwargs):
    return User.objects.create_user(username=name , email=f'{name}@example.com' , password='StrongPass123!'
                                    , **{'email_verified': True , **kwargs})


class SitterTests(APITestCase):
    def setUp(self):
        self.alice = create_user('alice')
        self.client.force_authenticate(self.alice)

    def save(self , **data):
        return self.client.put('/api/sitters/me/' , {**DATA , **data} , format='json')

    def test_anonymous_users_get_401(self):
        self.client.force_authenticate(None)
        for url in ('/api/sitters/me/' , '/api/users/alice/sitter/'):
            self.assertEqual(self.client.get(url).status_code , 401 , url)

    def test_create_and_edit(self):
        self.assertEqual(self.client.get('/api/sitters/me/').status_code , 404)
        self.assertEqual(self.client.patch('/api/sitters/me/' , {'max_pets': 2}).status_code , 404)

        Pet.objects.create(owner=self.alice , name='Mishmish' , species='cat')
        res = self.save(accepts=['dog' , 'cat' , 'dog'] , has_kids=False)
        self.assertEqual(res.status_code , 201)
        self.assertEqual(res.data['accepts'] , ['cat' , 'dog'])
        # false , and null for what the sitter didn't say
        self.assertEqual((res.data['has_kids'] , res.data['has_smokers']) , (False , None))
        self.assertEqual([pet['name'] for pet in res.data['pets']] , ['Mishmish'])
        self.assertNotIn('email' , res.data['user'])

        self.assertEqual(self.save(governorate='giza').status_code , 200)
        self.assertEqual(self.client.patch('/api/sitters/me/' , {'max_pets': 3}).data['max_pets'] , 3)
        self.assertEqual(self.client.get('/api/sitters/me/').data['governorate'] , 'giza')
        self.assertEqual(SitterProfile.objects.count() , 1)

        self.assertEqual(self.client.delete('/api/sitters/me/').status_code , 204)
        self.assertTrue(User.objects.filter(pk=self.alice.pk).exists())

    def test_needs_a_verified_email(self):
        self.client.force_authenticate(create_user('bob' , email_verified=False))
        self.assertEqual(self.save().status_code , 403)
        self.assertFalse(SitterProfile.objects.exists())

    def test_invalid_data(self):
        for data in ({'accepts': []} , {'accepts': ['dragon']} , {'accepts': 'cat'} , {'governorate': 'paris'} , {'home_type': 'tent'}
                     , {'max_pets': 0} , {'max_pets': 21} , {'experience_years': -1} , {'experience_years': 81}):
            self.assertEqual(self.save(**data).status_code , 400 , data)
        self.assertEqual(self.client.put('/api/sitters/me/' , {}).status_code , 400)

    def test_cannot_create_a_profile_for_someone_else(self):
        bob = create_user('bob')
        self.save(user=bob.pk)
        self.assertEqual(SitterProfile.objects.get().user , self.alice)


class DuplicateRequestTests(TransactionTestCase):
    def test_creating_the_profile_many_times_at_the_same_time(self):
        alice = create_user('alice')

        def save():
            client = APIClient()
            client.force_authenticate(alice)
            return client.put('/api/sitters/me/' , DATA , format='json').status_code

        self.assertEqual(sorted(run_together(save)) , [200] * 7 + [201])
