from datetime import datetime , timedelta , timezone
from unittest import mock

from django.test import TransactionTestCase
from rest_framework.test import APIClient , APITestCase

from apps.pets.models import CareSheet , Pet
from apps.sitters.models import SitterProfile
from apps.users.models import User
from config.testing import run_together
from .models import SittingRequest , today

URL = '/api/sitting-requests/'


def day(number):
    return today() + timedelta(days=number)


def create_user(name , **kwargs):
    return User.objects.create_user(username=name , email=f'{name}@example.com' , password='StrongPass123!'
                                    , **{'email_verified': True , **kwargs})


def create_sitter(name , **kwargs):
    data = {'governorate': 'cairo' , 'home_type': 'apartment' , 'accepts': ['cat'] , 'nightly_price': 100 , 'max_pets': 2}
    return SitterProfile.objects.create(user=create_user(name) , **{**data , **kwargs}).user


def create_pet(owner , **kwargs):
    return Pet.objects.create(owner=owner , **{'name': 'Mishmish' , 'species': 'cat' , **kwargs})


def create_request(owner , sitter , pets , start=1 , end=3 , **kwargs):
    sitting_request = SittingRequest.objects.create(owner=owner , sitter=sitter , start_date=day(start) , end_date=day(end)
                                                    , nightly_price=100 , total_price=200 , **kwargs)
    sitting_request.pets.set(pets)
    return sitting_request


class SittingRequestTestCase(APITestCase):
    def setUp(self):
        self.alice = create_user('alice')
        self.sara = create_sitter('sara')
        self.cat = create_pet(self.alice)
        self.client.force_authenticate(self.alice)

    def send(self , **data):
        data = {'sitter': 'sara' , 'pets': [self.cat.pk] , 'start_date': day(1) , 'end_date': day(3) , **data}
        return self.client.post(URL , data , format='json')

    def act(self , user , sitting_request , action):
        self.client.force_authenticate(user)
        return self.client.post(f'{URL}{sitting_request.pk}/{action}/')


class SendRequestTests(SittingRequestTestCase):
    def test_anonymous_users_get_401(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(URL).status_code , 401)
        self.assertEqual(self.send().status_code , 401)
        for action in ('accept' , 'decline' , 'cancel' , 'end'):
            self.assertEqual(self.client.post(f'{URL}1/{action}/').status_code , 401)

    def test_send(self):
        second = create_pet(self.alice , name='Lulu')
        res = self.send(pets=[second.pk , self.cat.pk , self.cat.pk] , end_date=day(4) , message='she is shy')
        self.assertEqual(res.status_code , 201)
        self.assertEqual((res.data['owner']['username'] , res.data['sitter']['username']) , ('alice' , 'sara'))
        self.assertEqual([pet['name'] for pet in res.data['pets']] , ['Mishmish' , 'Lulu'])
        # 3 nights for 2 pets
        self.assertEqual((res.data['nights'] , res.data['nightly_price'] , res.data['total_price']) , (3 , 100 , 600))
        self.assertEqual((res.data['status'] , res.data['cancelled_by'] , res.data['message']) , ('pending' , None , 'she is shy'))
        self.assertNotIn('email' , res.data['owner'])

    def test_price_stays_the_same_after_the_sitter_edits_it(self):
        pk = self.send().data['id']
        SitterProfile.objects.update(nightly_price=900)
        self.assertEqual(self.client.get(f'{URL}{pk}/').data['total_price'] , 200)

    def test_needs_a_verified_email(self):
        User.objects.filter(pk=self.alice.pk).update(email_verified=False)
        self.client.force_authenticate(User.objects.get(pk=self.alice.pk))
        self.assertEqual(self.send().status_code , 403)

    def test_invalid_dates(self):
        for start , end in ((-1 , 2) , (2 , 2) , (3 , 1) , (1 , 92) , (366 , 368)):
            self.assertEqual(self.send(start_date=day(start) , end_date=day(end)).status_code , 400 , (start , end))
        self.assertEqual(self.send(start_date='tomorrow').status_code , 400)
        self.assertEqual(self.send(start_date=day(0) , end_date=day(90)).status_code , 201)

    def test_invalid_pets(self):
        other = create_pet(create_user('bob'))
        dog = create_pet(self.alice , species='dog')
        many = [create_pet(self.alice).pk for _ in range(3)]
        for pets in ([] , [other.pk] , [self.cat.pk , other.pk] , [dog.pk] , many , [999999] , [2 ** 70] , ['x'] , 'x'):
            self.assertEqual(self.send(pets=pets).status_code , 400 , pets)
        self.assertFalse(SittingRequest.objects.exists())

    def test_invalid_sitters(self):
        create_sitter('away' , available=False)
        create_sitter('old' , nightly_price=None)
        create_user('bob')
        for name in ('away' , 'old' , 'bob' , 'ghost' , ''):
            self.assertEqual(self.send(sitter=name).status_code , 400 , name)

        self.client.force_authenticate(self.sara)
        res = self.send(pets=[create_pet(self.sara).pk])
        self.assertIn('sitter' , res.data)

    def test_cannot_send_the_same_sitter_twice(self):
        self.assertEqual(self.send().status_code , 201)
        self.assertEqual(self.send(start_date=day(2) , end_date=day(5)).status_code , 400)
        # starts when the first one ends
        self.assertEqual(self.send(start_date=day(3) , end_date=day(5)).status_code , 201)
        # another sitter can be asked for the same dates
        create_sitter('omar')
        self.assertEqual(self.send(sitter='omar').status_code , 201)

    def test_can_ask_again_after_it_was_declined(self):
        create_request(self.alice , self.sara , [self.cat] , status='declined')
        self.assertEqual(self.send().status_code , 201)

    def test_pet_or_sitter_already_booked(self):
        create_sitter('omar')
        create_request(self.alice , self.sara , [self.cat] , status='accepted')
        self.assertEqual(self.send(sitter='omar').status_code , 400)
        self.assertEqual(self.send(pets=[create_pet(self.alice).pk , create_pet(self.alice).pk]).status_code , 400)
        self.assertEqual(self.send(pets=[create_pet(self.alice).pk]).status_code , 201)


class ReadRequestTests(SittingRequestTestCase):
    def test_only_the_owner_and_the_sitter_can_see_it(self):
        sitting_request = create_request(self.alice , self.sara , [self.cat])
        bob = create_user('bob')
        for user , status in ((self.alice , 200) , (self.sara , 200) , (bob , 404)):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(f'{URL}{sitting_request.pk}/').status_code , status)
        self.assertEqual(self.client.get(URL).data['results'] , [])
        for action in ('accept' , 'decline' , 'cancel' , 'end'):
            self.assertEqual(self.act(bob , sitting_request , action).status_code , 404)

    def test_filters(self):
        sent = create_request(self.alice , self.sara , [self.cat])
        expired = create_request(self.alice , self.sara , [self.cat] , start=-1)
        declined = create_request(self.alice , self.sara , [self.cat] , status='declined')
        received = create_request(self.sara , self.alice , [create_pet(self.sara)])

        def ids(query=''):
            return [item['id'] for item in self.client.get(URL + query).data['results']]

        self.assertEqual(ids() , [received.pk , declined.pk , expired.pk , sent.pk])
        self.assertEqual(ids('?role=sitter') , [received.pk])
        self.assertEqual(ids('?role=owner&status=pending') , [sent.pk])
        self.assertEqual(ids('?status=expired') , [expired.pk])
        self.assertEqual(ids('?status=declined') , [declined.pk])
        self.assertEqual(self.client.get(f'{URL}{expired.pk}/').data['status'] , 'expired')
        for query in ('?role=x' , '?status=x'):
            self.assertEqual(self.client.get(URL + query).status_code , 400)

    def test_requests_are_fetched_without_extra_queries(self):
        for _ in range(5):
            create_request(self.alice , self.sara , [self.cat])
        # the requests with their users , and their pets
        with self.assertNumQueries(2):
            self.assertEqual(len(self.client.get(URL).data['results']) , 5)

    # 23:00 in utc is already the next day in egypt
    def test_days_follow_the_time_in_egypt(self):
        with mock.patch('django.utils.timezone.now' , return_value=datetime(2027 , 1 , 1 , 23 , tzinfo=timezone.utc)):
            self.assertEqual(str(today()) , '2027-01-02')


class AnswerRequestTests(SittingRequestTestCase):
    def test_accept_and_decline(self):
        for action , status in (('accept' , 'accepted') , ('decline' , 'declined')):
            sitting_request = create_request(self.alice , self.sara , [create_pet(self.alice)])
            self.assertEqual(self.act(self.alice , sitting_request , action).status_code , 403)
            res = self.act(self.sara , sitting_request , action)
            self.assertEqual((res.status_code , res.data['status']) , (200 , status))
            # can't be answered twice
            self.assertEqual(self.act(self.sara , sitting_request , 'accept').status_code , 400)
            self.assertEqual(self.act(self.sara , sitting_request , 'decline').status_code , 400)

    def test_expired_requests_cannot_change(self):
        sitting_request = create_request(self.alice , self.sara , [self.cat] , start=-1)
        self.assertEqual(self.act(self.sara , sitting_request , 'accept').status_code , 400)
        self.assertEqual(self.act(self.alice , sitting_request , 'cancel').status_code , 400)

    def test_cannot_accept_more_than_the_limit_on_any_night(self):
        # one pet on each of these nights , except day 3 which has two
        create_request(self.alice , self.sara , [create_pet(self.alice)] , 1 , 4 , status='accepted')
        create_request(self.alice , self.sara , [create_pet(self.alice)] , 3 , 6 , status='accepted')
        full = create_request(self.alice , self.sara , [self.cat] , 2 , 4)
        self.assertEqual(self.act(self.sara , full , 'accept').status_code , 400)
        for start , end in ((1 , 3) , (4 , 8)):
            free = create_request(self.alice , self.sara , [self.cat] , start , end)
            self.assertEqual(self.act(self.sara , free , 'accept').status_code , 200 , (start , end))

    def test_a_pet_cannot_be_with_two_sitters(self):
        omar = create_sitter('omar')
        first = create_request(self.alice , self.sara , [self.cat])
        second = create_request(self.alice , omar , [self.cat] , 2 , 5)
        self.assertEqual(self.act(self.sara , first , 'accept').status_code , 200)
        self.assertEqual(self.act(omar , second , 'accept').status_code , 400)
        self.act(self.alice , first , 'cancel')
        self.assertEqual(self.act(omar , second , 'accept').status_code , 200)

    def test_cannot_accept_without_a_profile_or_from_a_banned_owner(self):
        sitting_request = create_request(self.alice , self.sara , [self.cat])
        User.objects.filter(pk=self.alice.pk).update(is_active=False)
        self.assertEqual(self.act(self.sara , sitting_request , 'accept').status_code , 400)
        User.objects.filter(pk=self.alice.pk).update(is_active=True)
        SitterProfile.objects.all().delete()
        self.assertEqual(self.act(self.sara , sitting_request , 'accept').status_code , 400)

    def test_cancel(self):
        pending = create_request(self.alice , self.sara , [self.cat])
        self.assertEqual(self.act(self.sara , pending , 'cancel').status_code , 400)
        for user , status , side in ((self.alice , 'pending' , 'owner') , (self.alice , 'accepted' , 'owner')
                                     , (self.sara , 'accepted' , 'sitter')):
            res = self.act(user , create_request(self.alice , self.sara , [self.cat] , 0 , 2 , status=status) , 'cancel')
            self.assertEqual((res.data['status'] , res.data['cancelled_by']) , ('cancelled' , side))

        started = create_request(self.alice , self.sara , [self.cat] , -1 , 2 , status='accepted')
        self.assertEqual(self.act(self.alice , started , 'cancel').status_code , 400)

    def test_end_early(self):
        omar = create_sitter('omar')
        CareSheet.objects.create(pet=self.cat)
        stay = create_request(self.alice , self.sara , [self.cat] , -1 , 58 , status='accepted')
        later = create_request(self.alice , omar , [self.cat] , 0 , 5)
        care_sheet = f'/api/pets/{self.cat.pk}/care-sheet/'
        self.assertEqual(self.act(omar , later , 'accept').status_code , 400)
        self.assertEqual(self.act(self.sara , stay , 'end').status_code , 403)
        self.assertEqual(self.client.get(care_sheet).status_code , 200)

        res = self.act(self.alice , stay , 'end')
        self.assertEqual((res.status_code , res.data['status'] , res.data['ended_on']) , (200 , 'ended' , str(today())))
        self.assertEqual((res.data['end_date'] , res.data['total_price']) , (str(day(58)) , 200))
        self.assertEqual(self.act(self.alice , stay , 'end').status_code , 400)

        # the care sheet is private again , and the nights are free for the pet and the sitter
        self.client.force_authenticate(self.sara)
        self.assertEqual(self.client.get(care_sheet).status_code , 403)
        self.assertEqual(SittingRequest.busiest_night(self.sara , day(0) , day(58)) , 0)
        self.assertEqual(self.act(omar , later , 'accept').status_code , 200)

    def test_only_a_running_stay_can_be_ended(self):
        for status , start , end , code in (('accepted' , 1 , 3 , 400) , ('accepted' , 0 , 3 , 400) , ('accepted' , -3 , -1 , 400)
                                            , ('pending' , -1 , 3 , 400) , ('declined' , -1 , 3 , 400) , ('cancelled' , -1 , 3 , 400)
                                            , ('accepted' , -3 , 0 , 200) , ('accepted' , -1 , 3 , 200)):
            stay = create_request(self.alice , self.sara , [self.cat] , start , end , status=status)
            self.assertEqual(self.act(self.alice , stay , 'end').status_code , code , (status , start , end))


class PetAccessTests(SittingRequestTestCase):
    def test_care_sheet_is_only_visible_during_an_accepted_request(self):
        CareSheet.objects.create(pet=self.cat , food='twice a day')
        url = f'/api/pets/{self.cat.pk}/care-sheet/'
        for status , start , end , code in (('pending' , 1 , 3 , 403) , ('declined' , 1 , 3 , 403) , ('cancelled' , 1 , 3 , 403)
                                            , ('accepted' , -3 , -1 , 403) , ('accepted' , -3 , 0 , 200) , ('accepted' , 1 , 3 , 200)):
            SittingRequest.objects.all().delete()
            create_request(self.alice , self.sara , [self.cat] , start , end , status=status)
            self.client.force_authenticate(self.sara)
            self.assertEqual(self.client.get(url).status_code , code , (status , start , end))

        # he can read it , but not change it , and nobody else can see it
        self.assertEqual(self.client.get(url).data['food'] , 'twice a day')
        self.assertEqual(self.client.patch(url , {'food': 'x'}).status_code , 403)
        self.assertEqual(self.client.put(url , {'food': 'x'}).status_code , 403)
        self.assertEqual(self.client.get(f'/api/pets/{create_pet(self.alice).pk}/care-sheet/').status_code , 403)
        self.client.force_authenticate(create_user('bob'))
        self.assertEqual(self.client.get(url).status_code , 403)

    def test_cannot_delete_a_pet_with_an_active_request(self):
        url = f'/api/pets/{self.cat.pk}/'
        for status in ('pending' , 'accepted'):
            sitting_request = create_request(self.alice , self.sara , [self.cat] , status=status)
            self.client.force_authenticate(self.alice)
            self.assertEqual(self.client.delete(url).status_code , 400)
            self.act(self.alice , sitting_request , 'cancel')
        self.assertEqual(self.client.delete(url).status_code , 204)
        self.assertEqual(SittingRequest.objects.count() , 2)


class SimultaneousRequestTests(TransactionTestCase):
    def setUp(self):
        self.alice = create_user('alice')
        self.sara = create_sitter('sara')

    def accept(self , sitting_requests):
        waiting = list(sitting_requests)

        def run():
            sitting_request = waiting.pop()
            client = APIClient()
            client.force_authenticate(sitting_request.sitter)
            return client.post(f'{URL}{sitting_request.pk}/accept/').status_code

        return sorted(run_together(run , times=len(sitting_requests)))

    def test_accepting_many_requests_cannot_pass_the_limit(self):
        sitting_requests = [create_request(self.alice , self.sara , [create_pet(self.alice)]) for _ in range(6)]
        self.assertEqual(self.accept(sitting_requests) , [200] * 2 + [400] * 4)

    def test_many_sitters_cannot_accept_the_same_pet(self):
        cat = create_pet(self.alice)
        sitting_requests = [create_request(self.alice , create_sitter(f'sitter{i}') , [cat]) for i in range(6)]
        self.assertEqual(self.accept(sitting_requests) , [200] + [400] * 5)

    def test_sending_the_same_request_many_times(self):
        data = {'sitter': 'sara' , 'pets': [create_pet(self.alice).pk] , 'start_date': day(1) , 'end_date': day(3)}

        def send():
            client = APIClient()
            client.force_authenticate(self.alice)
            return client.post(URL , data , format='json').status_code

        self.assertEqual(sorted(run_together(send)) , [201] + [400] * 7)

    def test_accepting_and_cancelling_at_the_same_time(self):
        sitting_request = create_request(self.alice , self.sara , [create_pet(self.alice)])
        actions = [(self.alice , 'cancel') , (self.sara , 'decline')]

        def run():
            user , action = actions.pop()
            client = APIClient()
            client.force_authenticate(user)
            return client.post(f'{URL}{sitting_request.pk}/{action}/').status_code

        self.assertEqual(sorted(run_together(run , times=2)) , [200 , 400])
