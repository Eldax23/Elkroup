import io
import os
import tempfile
from datetime import datetime , timedelta , timezone
from itertools import product
from unittest import mock

from PIL import Image
from django.core.management import call_command
from django.db import connection , transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import Client , TransactionTestCase , override_settings
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient , APITestCase

from apps.pets.models import CareSheet , Pet
from apps.sitters.models import SitterProfile
from apps.users.models import User
from config.testing import location_exif , photo , run_together
from .admin import SittingRequestAdmin
from .models import BookedPet , CheckIn , SittingRequest , today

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
    sitting_request.add_pets(pets)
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
        for action in ('accept' , 'decline' , 'cancel' , 'handover/confirm' , 'handover/reject' , 'return/confirm' , 'dispute'):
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
        for action in ('accept' , 'decline' , 'cancel' , 'handover/confirm' , 'handover/reject' , 'return/confirm' , 'dispute'):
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

        # the day after the start date is the last chance , then it's missed
        for start , code in ((-1 , 200) , (-2 , 400)):
            late = create_request(self.alice , self.sara , [self.cat] , start , 2 , status='accepted')
            self.assertEqual(self.act(self.alice , late , 'cancel').status_code , code)


HOUR = timedelta(hours=1)


class StayTests(SittingRequestTestCase):
    def setUp(self):
        super().setUp()
        self.stay = create_request(self.alice , self.sara , [self.cat] , 0 , 3 , status='accepted')

    def act(self , user , action , data=None):
        self.client.force_authenticate(user)
        return self.client.post(f'{URL}{self.stay.pk}/{action}/' , data , format='json')

    # as if everything until now happened this long ago
    def wait(self , time):
        self.stay.refresh_from_db()
        for field in ('owner_confirmed_handover_at' , 'sitter_confirmed_handover_at' , 'handed_over_at'
                      , 'owner_confirmed_return_at' , 'sitter_confirmed_return_at' , 'returned_at'):
            if getattr(self.stay , field):
                setattr(self.stay , field , getattr(self.stay , field) - time)
        self.stay.save()

    def start(self):
        self.act(self.alice , 'handover/confirm')
        self.assertEqual(self.act(self.sara , 'handover/confirm').data['status'] , 'in_progress')

    def can_see_care_sheet(self):
        self.client.force_authenticate(self.sara)
        return self.client.get(f'/api/pets/{self.cat.pk}/care-sheet/').status_code == 200

    def test_handover_and_return(self):
        for user in (self.alice , self.sara):
            self.assertEqual(self.act(user , 'return/confirm').status_code , 400)
        res = self.act(self.sara , 'handover/confirm')
        self.assertEqual((res.status_code , res.data['status']) , (200 , 'accepted'))
        self.assertIsNone(res.data['owner_confirmed_handover_at'])
        self.assertEqual(self.act(self.sara , 'handover/confirm').status_code , 400)
        self.assertEqual(self.act(self.alice , 'handover/confirm').data['status'] , 'in_progress')
        for action in ('handover/confirm' , 'handover/reject' , 'cancel'):
            self.assertEqual(self.act(self.alice , action).status_code , 400 , action)

        self.assertEqual(self.act(self.sara , 'return/confirm').data['status'] , 'in_progress')
        self.assertEqual(self.act(self.sara , 'return/confirm').status_code , 400)
        self.assertEqual(self.act(self.alice , 'return/confirm').data['status'] , 'returned')
        for action in ('return/confirm' , 'dispute' , 'cancel' , 'handover/confirm'):
            self.assertEqual(self.act(self.alice , action , {'reason': 'x'}).status_code , 400 , action)

    def test_one_side_is_enough_after_some_time(self):
        self.act(self.sara , 'handover/confirm')
        self.wait(23 * HOUR)
        self.assertEqual(self.client.get(f'{URL}{self.stay.pk}/').data['status'] , 'accepted')
        self.wait(1 * HOUR)
        self.assertEqual(self.client.get(f'{URL}{self.stay.pk}/').data['status'] , 'in_progress')
        self.assertEqual(self.act(self.alice , 'handover/reject').status_code , 400)

        self.act(self.sara , 'return/confirm')
        self.wait(47 * HOUR)
        self.assertEqual(self.client.get(f'{URL}{self.stay.pk}/').data['status'] , 'in_progress')
        self.wait(1 * HOUR)
        self.assertEqual(self.client.get(f'{URL}{self.stay.pk}/').data['status'] , 'returned')
        self.assertEqual(self.act(self.alice , 'dispute' , {'reason': 'late'}).status_code , 400)

    def test_handover_starts_on_the_first_day(self):
        SittingRequest.objects.update(start_date=day(1))
        self.assertEqual(self.act(self.sara , 'handover/confirm').status_code , 400)
        pending = create_request(self.alice , self.sara , [create_pet(self.alice)] , 0 , 3)
        self.stay = pending
        self.assertEqual(self.act(self.sara , 'handover/confirm').status_code , 400)

    def test_reject_a_handover(self):
        self.assertEqual(self.act(self.alice , 'handover/reject').status_code , 400)
        for user in (self.alice , self.sara):
            self.act(self.sara , 'handover/confirm')
            # the sitter could have the pets , so it can't be cancelled without rejecting it
            self.assertEqual(self.act(self.alice , 'cancel').status_code , 400)
            res = self.act(user , 'handover/reject')
            self.assertEqual((res.data['status'] , res.data['handed_over_at'] , res.data['sitter_confirmed_handover_at'])
                             , ('accepted' , None , None))
        self.assertEqual(self.act(self.alice , 'cancel').data['status'] , 'cancelled')

    def test_missed(self):
        SittingRequest.objects.update(start_date=day(-1))
        self.assertEqual(self.client.get(f'{URL}{self.stay.pk}/').data['status'] , 'accepted')
        SittingRequest.objects.update(start_date=day(-2))
        self.assertEqual(self.client.get(f'{URL}{self.stay.pk}/').data['status'] , 'missed')
        for action in ('handover/confirm' , 'return/confirm' , 'cancel' , 'dispute'):
            self.assertEqual(self.act(self.alice , action , {'reason': 'x'}).status_code , 400 , action)
        self.assertFalse(self.can_see_care_sheet())
        self.assertFalse(SittingRequest.already_booked([self.cat] , day(0) , day(3)))

    def test_returning_before_the_other_side_confirmed_the_handover(self):
        # confirming the return also confirms the handover
        self.act(self.sara , 'handover/confirm')
        res = self.act(self.alice , 'return/confirm')
        self.assertEqual(res.data['status'] , 'in_progress')
        self.assertIsNotNone(res.data['owner_confirmed_handover_at'])
        self.assertEqual(self.act(self.sara , 'return/confirm').data['status'] , 'returned')

    def test_rejecting_a_handover_after_the_return(self):
        self.act(self.alice , 'handover/confirm')
        self.act(self.alice , 'return/confirm')
        # the nights are free , so it can't become an accepted stay again
        res = self.act(self.sara , 'handover/reject')
        self.assertEqual((res.data['status'] , res.data['cancelled_by'] , res.data['returned_at']) , ('cancelled' , 'sitter' , None))

    def test_nights_and_care_sheet_are_free_when_the_owner_confirms(self):
        omar = create_sitter('omar')
        later = create_request(self.alice , omar , [self.cat] , 1 , 5)
        self.start()

        def accept_later():
            self.client.force_authenticate(omar)
            return self.client.post(f'{URL}{later.pk}/accept/').status_code

        # the sitter isn't enough
        self.act(self.sara , 'return/confirm')
        self.assertEqual((self.can_see_care_sheet() , accept_later()) , (True , 400))
        self.act(self.alice , 'return/confirm')
        self.assertEqual((self.can_see_care_sheet() , accept_later()) , (False , 200))

    def test_owner_doesnt_wait_for_the_sitter(self):
        self.start()
        self.assertEqual(self.act(self.alice , 'return/confirm').data['status'] , 'in_progress')
        self.assertFalse(self.can_see_care_sheet())
        self.assertEqual(SittingRequest.busiest_night(self.sara , day(0) , day(3)) , 0)
        # the same sitter can be asked again
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.send(start_date=day(1)).status_code , 201)

    def test_late_return(self):
        self.start()
        SittingRequest.objects.update(start_date=day(-9) , end_date=day(-5))
        self.assertEqual(self.client.get(f'{URL}{self.stay.pk}/').data['status'] , 'in_progress')
        self.assertTrue(self.can_see_care_sheet())
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.delete(f'/api/pets/{self.cat.pk}/').status_code , 400)

    def test_dispute(self):
        self.assertEqual(self.act(self.alice , 'dispute' , {'reason': 'x'}).status_code , 400)
        self.start()
        self.act(self.sara , 'return/confirm')
        for data in ({} , {'reason': ' '} , {'reason': 'x' * 2001}):
            self.assertEqual(self.act(self.alice , 'dispute' , data).status_code , 400)
        res = self.act(self.alice , 'dispute' , {'reason': 'he is hurt'})
        self.assertEqual((res.data['status'] , res.data['disputed_by'] , res.data['dispute_reason'] , res.data['returned_at'])
                         , ('disputed' , 'owner' , 'he is hurt' , None))
        # time doesn't close it , and it can't be reported twice
        self.wait(100 * HOUR)
        self.assertEqual(self.act(self.sara , 'dispute' , {'reason': 'x'}).status_code , 400)
        self.assertTrue(self.can_see_care_sheet())
        # the owner can still say that the pet is back
        self.assertEqual(self.act(self.alice , 'return/confirm').data['status'] , 'disputed')
        self.assertFalse(self.can_see_care_sheet())

    def test_reporting_before_the_other_side_confirms_the_handover(self):
        self.act(self.alice , 'handover/confirm')
        self.assertEqual(self.act(self.alice , 'dispute' , {'reason': 'she escaped'}).data['status'] , 'disputed')
        # the sitter can't get out of it
        for action in ('handover/reject' , 'cancel'):
            self.assertEqual(self.act(self.sara , action).status_code , 400 , action)

    def test_rejecting_a_late_handover(self):
        # confirmed on the second day , and rejected on the third
        SittingRequest.objects.update(start_date=day(-1))
        self.act(self.alice , 'handover/confirm')
        SittingRequest.objects.update(start_date=day(-2))
        # undoing your own mistake isn't a disagreement
        with transaction.atomic():
            self.assertEqual(self.act(self.alice , 'handover/reject').data['status'] , 'missed')
            transaction.set_rollback(True)

        res = self.act(self.sara , 'handover/reject')
        self.assertEqual((res.data['status'] , res.data['disputed_by']) , ('disputed' , 'sitter'))
        self.assertIsNotNone(res.data['owner_confirmed_handover_at'])
        self.assertEqual(self.act(self.alice , 'return/confirm').status_code , 200)

    def test_a_late_pet_is_still_with_the_sitter(self):
        SittingRequest.objects.update(start_date=day(-9) , end_date=day(-5) , handed_over_at=django_timezone.now() - HOUR)
        omar = create_sitter('omar')
        today_request = create_request(self.alice , omar , [self.cat] , 0 , 3)
        other_cat = create_request(self.alice , self.sara , [create_pet(self.alice)] , 0 , 3)
        SitterProfile.objects.update(max_pets=1)
        for status in ('accepted' , 'disputed'):
            SittingRequest.objects.filter(pk=self.stay.pk).update(status=status)
            for user , sitting_request in ((omar , today_request) , (self.sara , other_cat)):
                self.client.force_authenticate(user)
                self.assertEqual(self.client.post(f'{URL}{sitting_request.pk}/accept/').status_code , 400 , status)
            self.client.force_authenticate(self.alice)
            self.assertEqual(self.send(sitter='omar' , start_date=day(0)).status_code , 400)
        # it only takes tonight , so the next days can be booked
        self.assertFalse(SittingRequest.already_booked([self.cat] , day(1) , day(3)))
        self.assertEqual(SittingRequest.busiest_night(self.sara , day(1) , day(3)) , 0)

        self.act(self.alice , 'return/confirm')
        self.client.force_authenticate(omar)
        self.assertEqual(self.client.post(f'{URL}{today_request.pk}/accept/').status_code , 200)

    def test_deleting_an_account_during_the_stay(self):
        self.start()
        self.sara.delete()
        self.client.force_authenticate(self.alice)
        stay = self.client.get(f'{URL}{self.stay.pk}/').data
        self.assertEqual((stay['status'] , stay['disputed_by'] , stay['sitter']) , ('disputed' , 'sitter' , None))
        self.assertIn('deleted their account' , stay['dispute_reason'])
        self.assertEqual(self.act(self.alice , 'return/confirm').status_code , 200)
        # an admin still has to see it after both are gone
        self.alice.delete()
        self.assertEqual(SittingRequest.objects.get().status , 'disputed')

    def test_admin_edits_dont_undo_a_report(self):
        self.start()
        client = Client()
        client.force_login(create_user('admin' , is_staff=True , is_superuser=True))
        data = {'start_date': day(0) , 'end_date': day(3) , 'nightly_price': 100 , 'total_price': 250
                , 'booked_pets-TOTAL_FORMS': 0 , 'booked_pets-INITIAL_FORMS': 0}
        save = SittingRequestAdmin.save_model

        # the report is sent after the admin page loaded the stay , and before it saves it
        def slow_save(*args , **kwargs):
            self.assertEqual(self.act(self.alice , 'dispute' , {'reason': 'he is hurt'}).status_code , 200)
            save(*args , **kwargs)

        with mock.patch.object(SittingRequestAdmin , 'save_model' , slow_save):
            self.assertEqual(client.post(f'/admin/stays/sittingrequest/{self.stay.pk}/change/' , data).status_code , 302)
        self.stay.refresh_from_db()
        self.assertEqual((self.stay.total_price , self.stay.status , self.stay.dispute_reason) , (250 , 'disputed' , 'he is hurt'))

    def test_only_an_admin_closes_a_dispute(self):
        self.start()
        self.act(self.alice , 'dispute' , {'reason': 'he is hurt'})
        other = create_request(self.alice , self.sara , [self.cat] , 5 , 6 , status='accepted')
        admin = create_user('admin' , is_staff=True , is_superuser=True)
        client = Client()
        client.force_login(admin)
        url = '/admin/stays/sittingrequest/'
        self.assertContains(client.get(url) , 'disputed')
        self.assertContains(client.get(f'{url}{self.stay.pk}/change/') , 'he is hurt')
        client.post(url , {'action': 'close_disputes' , '_selected_action': [self.stay.pk , other.pk]})
        self.assertEqual([request.current_status for request in SittingRequest.objects.order_by('pk')] , ['returned' , 'accepted'])
        self.assertContains(client.get(f'{url}{self.stay.pk}/history/') , 'closed the dispute')
        self.assertEqual(self.client.get(f'{URL}{self.stay.pk}/').data['dispute_reason'] , 'he is hurt')

    # the statuses are calculated in python and in the database , so they have to agree
    def test_statuses_are_the_same_in_the_filter(self):
        SittingRequest.objects.all().delete()
        now = django_timezone.now()
        times = (None , now - HOUR , now + HOUR)
        for status , start , handed_over , returned in product(
            ('pending' , 'accepted' , 'declined' , 'cancelled' , 'disputed') , (-3 , -2 , -1 , 0 , 1) , times , times
        ):
            create_request(self.alice , self.sara , [] , start , 5 , status=status , handed_over_at=handed_over , returned_at=returned)
        stays = list(SittingRequest.objects.all())
        for status in SittingRequest.Status:
            expected = {stay.pk for stay in stays if stay.current_status == status}
            self.assertTrue(expected , status)
            self.assertEqual({stay.pk for stay in SittingRequest.objects.with_status(status)} , expected , status)


class PetAccessTests(SittingRequestTestCase):
    def test_care_sheet_is_only_visible_during_an_accepted_request(self):
        CareSheet.objects.create(pet=self.cat , food='twice a day')
        url = f'/api/pets/{self.cat.pk}/care-sheet/'
        for status , start , end , code in (('pending' , 1 , 3 , 403) , ('declined' , 1 , 3 , 403) , ('cancelled' , 1 , 3 , 403)
                                            , ('accepted' , -3 , -1 , 403) , ('accepted' , -1 , 3 , 200) , ('accepted' , 1 , 3 , 200)):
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


class HistoryTests(SittingRequestTestCase):
    def test_deleting_an_account_keeps_the_history_of_the_other_person(self):
        statuses = {}
        now = django_timezone.now()
        started = {'handed_over_at': now - 50 * HOUR}
        waiting = {**started , 'sitter_confirmed_return_at': now , 'returned_at': now + HOUR}
        for status , start , end , times , expected in (
            ('accepted' , -5 , -2 , {**started , 'returned_at': now - HOUR} , 'returned') , ('accepted' , -5 , -2 , {} , 'missed')
            , ('declined' , 1 , 3 , {} , 'declined') , ('pending' , -2 , 3 , {} , 'expired') , ('pending' , 1 , 3 , {} , 'cancelled')
            , ('accepted' , 1 , 3 , {} , 'cancelled') , ('accepted' , -2 , 3 , started , 'disputed')
            , ('accepted' , -2 , 3 , waiting , 'in_progress') , ('disputed' , -2 , 3 , started , 'disputed')
        ):
            stay = create_request(self.alice , self.sara , [self.cat] , start , end , status=status , **times)
            statuses[stay.pk] = expected
        self.alice.delete()

        self.client.force_authenticate(self.sara)
        stays = self.client.get(URL).data['results']
        self.assertEqual({stay['id']: stay['status'] for stay in stays} , statuses)
        for stay in stays:
            self.assertEqual((stay['owner'] , stay['sitter']['username']) , (None , 'sara'))
            self.assertEqual(stay['pets'] , [{'id': None , 'name': 'Mishmish' , 'species': 'cat'}])
            self.assertEqual(stay['cancelled_by'] , 'owner' if stay['status'] == 'cancelled' else None)
            # nothing can be done with it anymore
            for action in ('accept' , 'decline' , 'cancel' , 'handover/confirm'):
                self.assertEqual(self.act(self.sara , SittingRequest(pk=stay['id']) , action).status_code , 400)

    def test_deleting_the_sitter_frees_the_pet(self):
        stay = create_request(self.alice , self.sara , [self.cat] , status='accepted')
        create_sitter('omar')
        self.assertEqual(self.send(sitter='omar').status_code , 400)
        self.sara.delete()
        res = self.client.get(f'{URL}{stay.pk}/')
        self.assertEqual((res.data['sitter'] , res.data['status'] , res.data['cancelled_by']) , (None , 'cancelled' , 'sitter'))
        self.assertEqual(res.data['pets'][0]['id'] , self.cat.pk)
        self.assertEqual(self.send(sitter='omar').status_code , 201)

    def test_nothing_is_kept_after_both_delete_their_accounts(self):
        # deleted one by one , and together like the admin pages do
        for delete in (lambda: (self.alice.delete() , self.sara.delete()) , lambda: User.objects.all().delete()):
            create_request(self.alice , self.sara , [self.cat] , status='accepted')
            delete()
            self.assertFalse(SittingRequest.objects.exists())
            self.alice , self.sara = create_user('alice') , create_sitter('sara')
            self.cat = create_pet(self.alice)

    def test_deleted_and_renamed_pets_stay_in_the_history(self):
        lulu = create_pet(self.alice , name='Lulu')
        stay = create_request(self.alice , self.sara , [self.cat , lulu] , -5 , -2 , status='accepted')
        self.assertEqual(self.client.delete(f'/api/pets/{self.cat.pk}/').status_code , 204)
        Pet.objects.filter(pk=lulu.pk).update(name='Lala')
        self.assertEqual([(pet['id'] , pet['name']) for pet in self.client.get(f'{URL}{stay.pk}/').data['pets']]
                         , [(None , 'Mishmish') , (lulu.pk , 'Lulu')])

    def test_admin_pages(self):
        stay = create_request(self.alice , self.sara , [self.cat] , -5 , -2 , status='accepted')
        self.alice.delete()
        User.objects.filter(pk=self.sara.pk).update(is_staff=True , is_superuser=True)
        client = Client()
        client.force_login(User.objects.get(pk=self.sara.pk))
        url = f'/admin/stays/sittingrequest/{stay.pk}/change/'
        self.assertContains(client.get(url) , 'Mishmish')
        data = {'start_date': day(-5) , 'end_date': day(-2) , 'nightly_price': 100 , 'total_price': 250}
        inline = {'booked_pets-TOTAL_FORMS': 0 , 'booked_pets-INITIAL_FORMS': 0}
        self.assertEqual(client.post(url , {**data , **inline}).status_code , 302)
        stay.refresh_from_db()
        self.assertEqual((stay.total_price , stay.owner , stay.booked_pets.count()) , (250 , None , 1))


# the photos are deleted after the change is saved , so it can't run inside one transaction like the other tests
class CheckInTests(TransactionTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(PRIVATE_MEDIA_ROOT=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)

        self.client = APIClient()
        self.alice = create_user('alice')
        self.sara = create_sitter('sara')
        self.stay = create_request(self.alice , self.sara , [create_pet(self.alice)] , 0 , 3 , status='accepted')
        self.url = f'{URL}{self.stay.pk}/check-ins/'

    # handed over this many days ago
    def start(self , days=0 , **kwargs):
        time = django_timezone.now() - timedelta(days=days)
        SittingRequest.objects.filter(pk=self.stay.pk).update(**{
            'start_date': day(-days) , 'owner_confirmed_handover_at': time , 'sitter_confirmed_handover_at': time , 'handed_over_at': time
            , **kwargs
        })

    def send(self , user=None , **data):
        self.client.force_authenticate(user or self.sara)
        return self.client.post(self.url , {'photo': photo() , **data} , format='multipart')

    def missed(self):
        self.client.force_authenticate(self.alice)
        return self.client.get(self.url).data['missed_days']

    def test_send_and_list(self):
        self.start()
        first = self.send()
        self.assertEqual((first.status_code , first.data['note'] , first.data['day']) , (201 , '' , str(today())))
        second = self.send(note='she ate everything')
        for user in (self.alice , self.sara):
            self.client.force_authenticate(user)
            res = self.client.get(self.url)
            self.assertEqual([item['id'] for item in res.data['results']] , [second.data['id'] , first.data['id']])
            self.assertEqual(res.data['results'][0]['note'] , 'she ate everything')

    def test_only_the_sitter_can_send_and_nobody_else_can_see(self):
        self.start()
        link = self.send().data['photo']
        self.assertEqual(self.send(self.alice).status_code , 403)
        # a sitter of the same owner in another stay isn't enough
        omar = create_sitter('omar')
        other = create_request(self.alice , omar , [create_pet(self.alice)] , 0 , 3 , status='accepted')
        self.assertEqual(self.send(omar).status_code , 404)
        for url in (self.url , link , link.replace(f'/{self.stay.pk}/check-ins' , f'/{other.pk}/check-ins')):
            self.assertEqual(self.client.get(url).status_code , 404 , url)
        self.client.force_authenticate(None)
        for url in (self.url , link):
            self.assertEqual(self.client.get(url).status_code , 401 , url)
        self.assertEqual(self.client.post(self.url).status_code , 401)
        self.assertEqual(CheckIn.objects.count() , 1)

    def test_cannot_be_edited_or_deleted(self):
        self.start()
        pk = self.send().data['id']
        for method in (self.client.put , self.client.patch , self.client.delete):
            self.assertEqual(method(self.url).status_code , 405)
            self.assertEqual(method(f'{self.url}{pk}/photo/').status_code , 405)
            self.assertEqual(method(f'{self.url}{pk}/').status_code , 404)

    def test_the_photo_is_private_and_clean(self):
        self.start()
        for file_format in ('PNG' , 'JPEG' , 'WEBP'):
            exif = location_exif() if file_format == 'JPEG' else None
            link = self.send(photo=photo(file_format , exif=exif)).data['photo']
            self.assertNotIn('/media/' , link)
            for user in (self.alice , self.sara):
                self.client.force_authenticate(user)
                res = self.client.get(link , HTTP_ACCEPT='image/*')
                self.assertEqual((res.status_code , res['Content-Type'] , res['Cache-Control'])
                                 , (200 , f'image/{file_format.lower()}' , 'private'))
                with Image.open(io.BytesIO(b''.join(res.streaming_content))) as image:
                    self.assertEqual((image.format , len(image.getexif())) , (file_format , 0))
        with self.assertRaises(ValueError):
            CheckIn.objects.first().photo.url

    def test_invalid_check_ins(self):
        self.start()
        for data in ({'photo': ''} , {'photo': 'x'} , {'photo': photo('GIF')} , {'note': 'x' * 1001}):
            self.assertEqual(self.send(**data).status_code , 400 , data)
        self.assertFalse(CheckIn.objects.exists())

    def test_only_while_the_pets_are_with_the_sitter(self):
        # accepted , but nobody confirmed the handover
        self.assertEqual(self.send().status_code , 400)
        now = django_timezone.now()
        for kwargs , code in (
            # one confirmation is enough , so the sitter doesn't have to wait for the owner
            ({'owner_confirmed_handover_at': None , 'handed_over_at': now + HOUR} , 201)
            , ({} , 201) , ({'end_date': day(-1)} , 201) , ({'status': 'disputed' , 'disputed_at': now} , 201)
            , ({'status': 'disputed' , 'owner_confirmed_return_at': now} , 400)
            , ({'owner_confirmed_return_at': now , 'returned_at': now + HOUR} , 400)
            # the sitter's own confirmation doesn't stop them , it could be a mistake
            , ({'sitter_confirmed_return_at': now , 'returned_at': now + HOUR} , 201)
            , ({'status': 'disputed' , 'sitter_confirmed_return_at': now , 'disputed_at': now} , 201)
            # closed by an admin
            , ({'returned_at': now , 'disputed_at': now - HOUR} , 400)
        ):
            reset = {'status': 'accepted' , 'end_date': day(3) , 'owner_confirmed_return_at': None
                     , 'sitter_confirmed_return_at': None , 'returned_at': None , 'disputed_at': None}
            self.start(5 , **{**reset , **kwargs})
            self.assertEqual(self.send().status_code , code , kwargs)

    def test_missed_days(self):
        self.assertEqual(self.missed() , [])
        # the handover was today , then yesterday
        for days in (0 , 1):
            self.start(days)
            self.assertEqual(self.missed() , [])
        self.start(4)
        self.assertEqual(self.missed() , [day(-3) , day(-2) , day(-1)])
        CheckIn.objects.create(sitting_request=self.stay , day=day(-2) , photo='x.png')
        self.assertEqual(self.missed() , [day(-3) , day(-1)])
        # today's doesn't replace yesterday's
        self.send()
        self.assertEqual(self.missed() , [day(-3) , day(-1)])

    def test_missed_days_start_from_the_first_confirmation(self):
        now = django_timezone.now()
        self.start(4 , owner_confirmed_handover_at=now - timedelta(days=2))
        self.assertEqual(len(self.missed()) , 3)
        # the old stays don't have confirmations , so their sitters couldn't send anything
        self.start(4 , owner_confirmed_handover_at=None , sitter_confirmed_handover_at=None)
        self.assertEqual(self.missed() , [])

    def test_missed_days_stop_at_the_end(self):
        time = django_timezone.now() - timedelta(days=2)
        for field in ('owner_confirmed_return_at' , 'sitter_confirmed_return_at' , 'returned_at' , 'disputed_at'):
            self.start(4 , **{**dict.fromkeys(('owner_confirmed_return_at' , 'sitter_confirmed_return_at' , 'returned_at' , 'disputed_at'))
                              , field: time})
            self.assertEqual(self.missed() , [day(-3)] , field)

    # they can confirm the return days after the pets went home
    def test_days_after_the_last_one_arent_missed(self):
        self.start(6 , end_date=day(-3))
        self.assertEqual(self.missed() , [day(-5) , day(-4)])

    def test_rejecting_a_handover_after_a_check_in(self):
        now = django_timezone.now()
        for user , side in ((self.alice , 'owner') , (self.sara , 'sitter')):
            for returned in (None , now):
                self.start(status='accepted' , owner_confirmed_handover_at=None , handed_over_at=now + HOUR
                           , sitter_confirmed_return_at=returned , returned_at=returned and now + HOUR)
                self.assertEqual(self.send().status_code , 201)
                self.client.force_authenticate(user)
                res = self.client.post(f'{URL}{self.stay.pk}/handover/reject/')
                self.assertEqual((res.data['status'] , res.data['disputed_by']) , ('disputed' , side))
                self.assertIsNotNone(res.data['sitter_confirmed_handover_at'])
                self.assertEqual(self.client.post(f'{URL}{self.stay.pk}/cancel/').status_code , 400)
                self.assertEqual(self.send().status_code , 201)
                CheckIn.objects.all().delete()

    # cleaning a large photo is slow , so nobody can ask for it without being allowed to send it
    def test_the_photo_isnt_read_before_checking_the_stay(self):
        bob = create_user('bob')
        with mock.patch('apps.stays.serializers.clean_photo') as clean:
            self.assertEqual(self.send().status_code , 400)
            self.start()
            self.assertEqual(self.send(bob).status_code , 404)
            self.assertEqual(self.send(bob , photo='x').status_code , 404)
            self.assertEqual(self.send(self.alice).status_code , 403)
            for _ in range(CheckIn.DAILY_LIMIT):
                CheckIn.objects.create(sitting_request=self.stay , photo='x.png')
            self.assertEqual(self.send().status_code , 400)
        clean.assert_not_called()

    def test_days_follow_the_time_in_egypt(self):
        # the first is still the 1st in egypt , and the second is already the 2nd
        times = [datetime(2027 , 1 , 1 , hour , tzinfo=timezone.utc) for hour in (21 , 23)]
        self.start(owner_confirmed_handover_at=times[0] , sitter_confirmed_handover_at=times[0] , handed_over_at=times[0]
                   , start_date='2027-01-01' , end_date='2027-01-09')
        for time , expected in zip(times , ('2027-01-01' , '2027-01-02')):
            with mock.patch('django.utils.timezone.now' , return_value=time):
                self.assertEqual(self.send().data['day'] , expected)

    def test_daily_limit(self):
        self.start()
        for _ in range(CheckIn.DAILY_LIMIT - 1):
            CheckIn.objects.create(sitting_request=self.stay , photo='x.png')
        CheckIn.objects.create(sitting_request=self.stay , photo='x.png' , day=day(-1))

        def send():
            client = APIClient()
            client.force_authenticate(self.sara)
            return client.post(self.url , {'photo': photo()} , format='multipart').status_code

        self.assertEqual(sorted(run_together(send , times=4)) , [201] + [400] * 3)

    def test_kept_until_both_accounts_are_deleted(self):
        self.start()
        self.send()
        SittingRequest.objects.update(returned_at=django_timezone.now())
        path = CheckIn.objects.get().photo.path
        self.sara.delete()
        self.client.force_authenticate(self.alice)
        self.assertEqual(len(self.client.get(self.url).data['results']) , 1)
        self.assertTrue(os.path.exists(path))
        self.alice.delete()
        self.assertFalse(CheckIn.objects.exists())
        self.assertFalse(os.path.exists(path))

    def test_admin_pages(self):
        self.start()
        pk = self.send(note='she ate everything').data['id']
        link = f'/admin/stays/checkin/{pk}/photo/'
        client = Client()
        self.assertEqual(client.get(link).status_code , 302)
        # the staff also need the permission
        client.force_login(create_user('helper' , is_staff=True))
        self.assertEqual(client.get(link).status_code , 403)
        client.force_login(create_user('admin' , is_staff=True , is_superuser=True))
        other = create_request(self.alice , self.sara , [] , 5 , 6)
        CheckIn.objects.create(sitting_request=other , photo='x.png' , note='another stay')
        page = f'/admin/stays/checkin/?sitting_request__id__exact={self.stay.pk}'
        self.assertContains(client.get(f'/admin/stays/sittingrequest/{self.stay.pk}/change/') , page)
        self.assertContains(client.get(page) , 'she ate everything')
        self.assertContains(client.get(page) , link)
        self.assertNotContains(client.get(page) , 'another stay')
        self.assertContains(client.get(f'/admin/stays/checkin/{pk}/change/') , link)
        for url in ('add/' , f'{pk}/delete/'):
            self.assertEqual(client.get(f'/admin/stays/checkin/{url}').status_code , 403)
        self.assertEqual(client.post(f'/admin/stays/checkin/{pk}/change/' , {'note': 'x'}).status_code , 403)
        self.assertEqual(client.get(link)['Content-Type'] , 'image/png')

    def test_admin_can_save_a_stay_with_many_check_ins(self):
        CheckIn.objects.bulk_create(CheckIn(sitting_request=self.stay , photo='x.png') for _ in range(600))
        client = Client()
        client.force_login(create_user('admin' , is_staff=True , is_superuser=True))
        url = f'/admin/stays/sittingrequest/{self.stay.pk}/change/'
        page = client.get(url)
        self.assertContains(page , '600 check-ins')
        self.assertLess(page.content.count(b'<input') , 50)
        data = {'start_date': day(0) , 'end_date': day(4) , 'nightly_price': 100 , 'total_price': 200
                , 'booked_pets-TOTAL_FORMS': 0 , 'booked_pets-INITIAL_FORMS': 0}
        self.assertEqual(client.post(url , data).status_code , 302)
        self.stay.refresh_from_db()
        self.assertEqual(self.stay.end_date , day(4))


# the requests that were sent before a change to the tables
class MigrationTests(TransactionTestCase):
    def migrate(self , name):
        executor = MigrationExecutor(connection)
        executor.migrate([('stays' , name)])
        return executor.loader.project_state([('stays' , name)]).apps

    def test_pets_are_kept(self):
        # go back to the last migration for the other tests , even if this one fails
        # all the apps , because the ones that depend on the stays were undone too
        self.addCleanup(call_command , 'migrate' , verbosity=0)
        alice , sara = create_user('alice') , create_sitter('sara')
        cat , dog = create_pet(alice) , create_pet(alice , name='Rex' , species='dog')
        old = self.migrate('0001_initial').get_model('stays' , 'SittingRequest')
        stay = old.objects.create(owner_id=alice.pk , sitter_id=sara.pk , start_date=day(1) , end_date=day(3)
                                  , nightly_price=1 , total_price=1)
        stay.pets.set([cat.pk , dog.pk])

        self.migrate('0002_keep_history')
        booked = BookedPet.objects.filter(sitting_request=stay.pk)
        self.assertEqual([(pet.pet_id , pet.name , pet.species) for pet in booked]
                         , [(cat.pk , 'Mishmish' , 'cat') , (dog.pk , 'Rex' , 'dog')])

        # and back again
        old = self.migrate('0001_initial').get_model('stays' , 'SittingRequest')
        self.assertEqual(set(old.objects.get(pk=stay.pk).pets.values_list('pk' , flat=True)) , {cat.pk , dog.pk})

    def test_old_stays_arent_missed(self):
        self.addCleanup(call_command , 'migrate' , verbosity=0)
        alice , sara = create_user('alice') , create_sitter('sara')
        old = self.migrate('0002_keep_history').get_model('stays' , 'SittingRequest')
        expected = {}
        for status , start , end , ended_on , new in (('accepted' , -9 , -5 , None , 'returned') , ('ended' , -9 , 5 , day(-3) , 'returned')
                                                      , ('accepted' , -9 , 5 , None , 'in_progress') , ('accepted' , 1 , 5 , None , 'accepted')
                                                      , ('declined' , -9 , -5 , None , 'declined')):
            stay = old.objects.create(owner_id=alice.pk , sitter_id=sara.pk , start_date=day(start) , end_date=day(end)
                                      , nightly_price=1 , total_price=1 , status=status , ended_on=ended_on)
            expected[stay.pk] = new
        self.migrate('0003_handover_and_return')
        self.assertEqual({stay.pk: stay.current_status for stay in SittingRequest.objects.all()} , expected)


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

    def test_both_sides_confirming_at_the_same_time(self):
        stay = create_request(self.alice , self.sara , [create_pet(self.alice)] , 0 , 3 , status='accepted')
        for action , status in (('handover' , 'in_progress') , ('return' , 'returned')):
            users = [self.alice , self.sara]

            def run():
                client = APIClient()
                client.force_authenticate(users.pop())
                return client.post(f'{URL}{stay.pk}/{action}/confirm/').status_code

            self.assertEqual(run_together(run , times=2) , [200 , 200])
            stay.refresh_from_db()
            self.assertEqual(stay.current_status , status)
