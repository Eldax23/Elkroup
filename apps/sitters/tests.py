from unittest import mock

from django.test import TransactionTestCase
from rest_framework.test import APIClient , APITestCase

from apps.pets.models import Pet
from apps.users.models import User
from config.testing import run_together
from .models import SitterProfile

DATA = {'governorate': 'cairo' , 'home_type': 'apartment' , 'accepts': ['cat'] , 'nightly_price': 150}


def create_user(name , **kwargs):
    return User.objects.create_user(username=name , email=f'{name}@example.com' , password='StrongPass123!'
                                    , **{'email_verified': True , **kwargs})


def create_sitter(name , **kwargs):
    return SitterProfile.objects.create(user=create_user(name) , **{**DATA , **kwargs})


class SitterTests(APITestCase):
    def setUp(self):
        self.alice = create_user('alice')
        self.client.force_authenticate(self.alice)

    def save(self , **data):
        return self.client.put('/api/sitters/me/' , {**DATA , **data} , format='json')

    def test_anonymous_users_get_401(self):
        self.client.force_authenticate(None)
        for url in ('/api/sitters/' , '/api/sitters/me/' , '/api/users/alice/sitter/'):
            self.assertEqual(self.client.get(url).status_code , 401 , url)

    def test_create_and_edit(self):
        self.assertEqual(self.client.get('/api/sitters/me/').status_code , 404)
        self.assertEqual(self.client.patch('/api/sitters/me/' , {'max_pets': 2} , format='json').status_code , 404)

        Pet.objects.create(owner=self.alice , name='Mishmish' , species='cat')
        res = self.save(accepts=['dog' , 'cat' , 'dog'] , has_kids=False)
        self.assertEqual(res.status_code , 201)
        self.assertEqual(res.data['accepts'] , ['cat' , 'dog'])
        # false , and null for what the sitter didn't say
        self.assertEqual((res.data['has_kids'] , res.data['has_smokers']) , (False , None))
        self.assertEqual([pet['name'] for pet in res.data['pets']] , ['Mishmish'])
        self.assertNotIn('email' , res.data['user'])

        self.assertEqual(self.save(governorate='giza').status_code , 200)
        self.assertEqual(self.client.patch('/api/sitters/me/' , {'max_pets': 3} , format='json').data['max_pets'] , 3)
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
                     , {'max_pets': 0} , {'max_pets': 21} , {'experience_years': -1} , {'experience_years': 81}
                     , {'nightly_price': 0} , {'nightly_price': 100_001} , {'nightly_price': None} , {'nightly_price': 'free'}):
            self.assertEqual(self.save(**data).status_code , 400 , data)
        self.assertEqual(self.client.put('/api/sitters/me/' , {} , format='json').status_code , 400)

    # a form without the available field would save it as false
    def test_only_json_is_accepted(self):
        self.assertEqual(self.client.put('/api/sitters/me/' , DATA , format='multipart').status_code , 415)
        self.assertTrue(self.save().data['available'])

    # another request finishes while this one is waiting for the lock
    def test_editing_does_not_undo_another_request(self):
        self.save()
        profiles = SitterProfile.objects.filter(user=self.alice)

        with mock.patch.object(User , 'lock' , side_effect=lambda user: profiles.update(available=False)):
            res = self.client.patch('/api/sitters/me/' , {'area': 'Maadi'} , format='json')
        self.assertEqual((res.data['area'] , res.data['available']) , ('Maadi' , False))

        with mock.patch.object(User , 'lock' , side_effect=lambda user: profiles.delete()):
            res = self.client.patch('/api/sitters/me/' , {'area': 'Dokki'} , format='json')
        self.assertEqual(res.status_code , 404)

    def test_deleting_waits_for_other_requests(self):
        self.save()
        with mock.patch.object(User , 'lock') as lock:
            self.assertEqual(self.client.delete('/api/sitters/me/').status_code , 204)
        lock.assert_called_once_with(self.alice)

    def test_cannot_create_a_profile_for_someone_else(self):
        bob = create_user('bob')
        self.save(user=bob.pk)
        self.assertEqual(SitterProfile.objects.get().user , self.alice)

    def test_list(self):
        self.save()
        create_sitter('bob')
        create_sitter('carol' , governorate='giza' , accepts=['cat' , 'dog'])
        create_sitter('away' , available=False)
        unverified = create_sitter('unverified').user
        User.objects.filter(pk=unverified.pk).update(email_verified=False)
        banned = create_sitter('banned').user
        User.objects.filter(pk=banned.pk).update(is_active=False)

        def names(query=''):
            return [sitter['user']['username'] for sitter in self.client.get('/api/sitters/' + query).data['results']]

        self.assertEqual(names() , ['carol' , 'bob'])
        self.assertEqual(names('?governorate=giza') , ['carol'])
        self.assertEqual(names('?species=dog') , ['carol'])
        self.assertEqual(names('?governorate=cairo&species=dog') , [])
        self.assertEqual(self.client.get('/api/sitters/?governorate=paris').status_code , 400)

        # still visible from his profile
        self.assertFalse(self.client.get('/api/users/away/sitter/').data['available'])
        self.assertEqual(self.client.get('/api/users/ghost/sitter/').status_code , 404)
        self.assertEqual(self.client.get('/api/users/banned/sitter/').status_code , 404)

    def test_max_price(self):
        create_sitter('cheap' , nightly_price=100)
        create_sitter('expensive' , nightly_price=300)

        def names(price):
            res = self.client.get(f'/api/sitters/?max_price={price}')
            return [(sitter['user']['username'] , sitter['nightly_price']) for sitter in res.data['results']]

        self.assertEqual(names(99) , [])
        self.assertEqual(names(100) , [('cheap' , 100)])
        self.assertEqual(names(300) , [('expensive' , 300) , ('cheap' , 100)])
        for price in ('0' , '-5' , 'abc' , '99999999999'):
            self.assertEqual(self.client.get(f'/api/sitters/?max_price={price}').status_code , 400 , price)

    def test_price_is_required(self):
        data = {key: value for key , value in DATA.items() if key != 'nightly_price'}
        self.assertEqual(self.client.put('/api/sitters/me/' , data , format='json').status_code , 400)

    # the profiles created before the prices were added
    def test_sitters_without_a_price_are_hidden_until_they_set_one(self):
        SitterProfile.objects.create(user=self.alice , **{**DATA , 'nightly_price': None})
        self.client.force_authenticate(create_user('bob'))
        self.assertEqual(self.client.get('/api/sitters/').data['results'] , [])
        self.assertIsNone(self.client.get('/api/users/alice/sitter/').data['nightly_price'])

        self.client.force_authenticate(self.alice)
        res = self.client.patch('/api/sitters/me/' , {'nightly_price': 200} , format='json')
        self.assertEqual(res.data['nightly_price'] , 200)
        self.client.force_authenticate(User.objects.get(username='bob'))
        self.assertEqual(len(self.client.get('/api/sitters/').data['results']) , 1)

    # the admin shouldn't have to make up a price to edit an old profile
    def test_admin_can_edit_a_sitter_without_a_price(self):
        profile = create_sitter('bob' , nightly_price=None)
        self.client.force_authenticate(None)
        self.client.force_login(User.objects.create_superuser(username='admin' , email='admin@example.com' , password='StrongPass123!'))
        data = {'user': profile.user.pk , 'governorate': 'giza' , 'home_type': 'apartment' , 'accepts': 'cat' , 'nightly_price': ''
                , 'experience_years': 0 , 'max_pets': 1}
        res = self.client.post(f'/admin/sitters/sitterprofile/{profile.pk}/change/' , data)
        self.assertEqual(res.status_code , 302)
        profile.refresh_from_db()
        self.assertEqual((profile.governorate , profile.available , profile.nightly_price) , ('giza' , False , None))

    def test_sitters_are_fetched_without_extra_queries(self):
        for i in range(5):
            Pet.objects.create(owner=create_sitter(f'sitter{i}').user , name='x' , species='cat')
        # the sitters with their users , and their pets
        with self.assertNumQueries(2):
            self.assertEqual(len(self.client.get('/api/sitters/').data['results']) , 5)


class DuplicateRequestTests(TransactionTestCase):
    def test_creating_the_profile_many_times_at_the_same_time(self):
        alice = create_user('alice')

        def save():
            client = APIClient()
            client.force_authenticate(alice)
            return client.put('/api/sitters/me/' , DATA , format='json').status_code

        self.assertEqual(sorted(run_together(save)) , [200] * 7 + [201])
