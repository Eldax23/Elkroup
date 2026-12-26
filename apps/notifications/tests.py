import asyncio
import os
import re
import time
from datetime import timedelta
from threading import Event , Thread
from unittest import mock , skipUnless

from channels.db import database_sync_to_async
from channels.layers import channel_layers
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.db import connection , transaction
from django.test import Client , TransactionTestCase , override_settings
from django.utils import timezone
from rest_framework.test import APIClient , APITestCase
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from apps.chat.models import Room
from apps.stays.models import SittingRequest
from apps.stays.tests import create_pet , create_request , create_sitter , create_user , day
from apps.users.models import User
from config.asgi import application
from config.testing import photo
from .models import Notification

URL = '/api/notifications/'
Kind = Notification.Kind


class NotificationTestCase(APITestCase):
    def setUp(self):
        self.alice , self.sara = create_user('alice') , create_sitter('sara')
        self.cat = create_pet(self.alice)

    def create_stay(self , **kwargs):
        return create_request(self.alice , self.sara , [self.cat] , 0 , 3 , **{'status': 'accepted' , **kwargs})

    def act(self , user , stay , action , data=None):
        self.client.force_authenticate(user)
        res = self.client.post(f'/api/sitting-requests/{stay.pk}/{action}/' , data , format='json')
        self.assertEqual(res.status_code , 200 , (action , res.data))

    # who received what since the last time , and who did it
    def sent(self):
        sent = [(n.user.username , n.kind , n.actor and n.actor.username) for n in Notification.objects.order_by('pk')]
        Notification.objects.all().delete()
        return sent


class StayNotificationTests(NotificationTestCase):
    def test_sending_and_answering_a_request(self):
        self.client.force_authenticate(self.alice)
        data = {'sitter': 'sara' , 'pets': [self.cat.pk] , 'start_date': day(1) , 'end_date': day(3)}
        self.assertEqual(self.client.post('/api/sitting-requests/' , data , format='json').status_code , 201)
        self.assertEqual(self.sent() , [('sara' , 'request_received' , 'alice')])
        self.act(self.sara , SittingRequest.objects.get() , 'accept')
        self.assertEqual(self.sent() , [('alice' , 'request_accepted' , 'sara')])
        self.act(self.sara , SittingRequest.objects.get() , 'cancel')
        self.assertEqual(self.sent() , [('alice' , 'request_cancelled' , 'sara')])
        self.act(self.sara , self.create_stay(status='pending') , 'decline')
        self.assertEqual(self.sent() , [('alice' , 'request_declined' , 'sara')])

    def test_the_stay(self):
        stay = self.create_stay()
        for user , action , expected in (
            (self.sara , 'handover/confirm' , ('alice' , 'handover_confirmed' , 'sara'))
            , (self.alice , 'handover/reject' , ('sara' , 'handover_rejected' , 'alice'))
            , (self.sara , 'handover/confirm' , ('alice' , 'handover_confirmed' , 'sara'))
            , (self.alice , 'handover/confirm' , ('sara' , 'handover_confirmed' , 'alice'))
            , (self.alice , 'dispute' , ('sara' , 'problem_reported' , 'alice'))
            # still a confirmation , even if the stay stays disputed
            , (self.sara , 'return/confirm' , ('alice' , 'return_confirmed' , 'sara'))
        ):
            self.act(user , stay , action , {'reason': 'x'})
            self.assertEqual(self.sent() , [expected])

    def test_rejecting_a_handover_can_end_differently(self):
        now = timezone.now()
        waiting = {'owner_confirmed_handover_at': now , 'handed_over_at': now + timedelta(hours=1)}
        # too late to confirm it again
        self.act(self.sara , self.create_stay(**waiting) , 'handover/confirm')
        late = self.create_stay(**waiting)
        SittingRequest.objects.filter(pk=late.pk).update(start_date=day(-2))
        returned = self.create_stay(**waiting , owner_confirmed_return_at=now , returned_at=now + timedelta(hours=1))
        self.sent()
        self.act(self.sara , late , 'handover/reject')
        self.act(self.sara , returned , 'handover/reject')
        self.assertEqual(self.sent() , [('alice' , 'problem_reported' , 'sara') , ('alice' , 'request_cancelled' , 'sara')])

    def test_refused_actions_dont_notify(self):
        stay = self.create_stay()
        self.client.force_authenticate(self.sara)
        for action in ('accept' , 'handover/reject' , 'return/confirm' , 'dispute' , 'check-ins'):
            self.assertEqual(self.client.post(f'/api/sitting-requests/{stay.pk}/{action}/').status_code , 400 , action)
        self.assertEqual(self.sent() , [])

    def test_closing_a_problem_tells_both_sides(self):
        stay = self.create_stay(status='disputed')
        client = Client()
        client.force_login(create_user('admin' , is_staff=True , is_superuser=True))
        client.post('/admin/stays/sittingrequest/' , {'action': 'close_disputes' , '_selected_action': [stay.pk]})
        self.assertEqual(self.sent() , [('alice' , 'problem_closed' , None) , ('sara' , 'problem_closed' , None)])

    def test_deleting_an_account_tells_the_other_side(self):
        self.create_stay()
        self.create_stay(handed_over_at=timezone.now())
        self.create_stay(status='declined')
        self.sara.delete()
        self.assertCountEqual(self.sent() , [('alice' , 'request_cancelled' , None) , ('alice' , 'problem_reported' , None)])

    def test_nobody_left_to_tell(self):
        stay = self.create_stay(handed_over_at=timezone.now() , owner_confirmed_handover_at=timezone.now())
        self.sara.delete()
        self.sent()
        self.act(self.alice , stay , 'return/confirm')
        self.assertEqual(self.sent() , [])


class LimitTests(NotificationTestCase):
    def setUp(self):
        super().setUp()
        # each hour is counted alone , so the tests shouldn't start in one and end in the next
        patcher = mock.patch('apps.users.throttles.now' , return_value=time.time())
        self.now = patcher.start()
        self.addCleanup(patcher.stop)

    @mock.patch('apps.stays.throttles.SendRequestThrottle.limit' , 2)
    def test_sending_requests_is_limited(self):
        def send(user):
            self.client.force_authenticate(user)
            return self.client.post('/api/sitting-requests/').status_code

        self.assertEqual([send(self.alice) for _ in range(3)] , [400 , 400 , 429])
        # reading them isn't , and neither are the others
        self.assertEqual(self.client.get('/api/sitting-requests/').status_code , 200)
        self.assertEqual(send(self.sara) , 400)
        self.now.return_value += 60 * 60
        self.assertEqual(send(self.alice) , 400)

    @mock.patch('apps.stays.throttles.StayActionThrottle.limit' , 4)
    def test_repeating_actions_is_limited(self):
        stay = self.create_stay()
        for action in ('confirm' , 'reject') * 2:
            self.act(self.alice , stay , f'handover/{action}')
        res = self.client.post(f'/api/sitting-requests/{stay.pk}/handover/confirm/')
        self.assertEqual((res.status_code , len(self.sent())) , (429 , 4))
        self.act(self.sara , stay , 'handover/confirm')


# the emails are sent in the background , so run them immediately to check them
class EmailTests(NotificationTestCase):
    def setUp(self):
        super().setUp()
        # the limits are saved in the cache
        cache.clear()
        for patcher in (mock.patch('apps.notifications.emails.pool.submit' , side_effect=lambda function , *args: function(*args))
                        , mock.patch('apps.users.throttles.now' , return_value=time.time())):
            patcher.start()
            self.addCleanup(patcher.stop)

    def notify(self , kind , user=None , actor=None , **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            Notification.send(user or self.alice , kind , self.create_stay(**kwargs) , actor)

    def test_only_the_important_ones(self):
        important = {'request_received' , 'request_accepted' , 'request_declined' , 'request_cancelled' , 'problem_reported' , 'problem_closed'}
        for kind in Kind:
            mail.outbox.clear()
            self.notify(kind)
            self.assertEqual([email.to for email in mail.outbox] , [['alice@example.com']] if kind in important else [] , kind)
            if mail.outbox:
                self.assertNotIn('{' , mail.outbox[0].body)

    def test_sending_a_request(self):
        # nothing that the other side chose is in the email
        User.objects.filter(pk=self.alice.pk).update(username='evil.com')
        self.client.force_authenticate(User.objects.get(pk=self.alice.pk))
        data = {'sitter': 'sara' , 'pets': [self.cat.pk] , 'start_date': day(1) , 'end_date': day(3) , 'message': 'open bad.com'}
        with self.captureOnCommitCallbacks(execute=True):
            pk = self.client.post('/api/sitting-requests/' , data , format='json').data['id']
        email , = mail.outbox
        self.assertEqual((email.to , email.subject) , (['sara@example.com'] , 'You have a new sitting request'))
        self.assertIn(f'from {day(1).day} {day(1):%B %Y} to {day(3).day} {day(3):%B %Y}' , email.body)
        for text in ('evil.com' , 'bad.com' , 'Mishmish'):
            self.assertNotIn(text , email.body + email.subject)
        # the link works until there is a website
        link = re.search(r'http://localhost:8000(\S+)' , email.body).group(1)
        self.assertEqual(link , f'/requests/{pk}')
        self.client.force_authenticate(None)
        self.assertContains(self.client.get(link) , f'Sitting request {pk}')

    def test_only_verified_and_active_users(self):
        for fields in ({'email_verified': False} , {'is_active': False}):
            bob = create_user(f'bob{len(User.objects.all())}' , **fields)
            self.notify(Kind.REQUEST_ACCEPTED , bob)
        self.assertEqual((mail.outbox , Notification.objects.count()) , ([] , 2))

    def test_nothing_is_sent_when_the_action_isnt_saved(self):
        with self.captureOnCommitCallbacks(execute=True) , self.assertRaises(ZeroDivisionError) , transaction.atomic():
            Notification.send(self.alice , Kind.REQUEST_ACCEPTED , self.create_stay())
            1 / 0
        self.assertEqual(mail.outbox , [])

    @mock.patch('apps.notifications.throttles.NotificationEmailThrottle.limit' , 2)
    def test_one_user_cant_fill_the_inbox_of_another(self):
        for _ in range(4):
            self.notify(Kind.REQUEST_CANCELLED , self.sara , self.alice)
        self.assertEqual((len(mail.outbox) , Notification.objects.count()) , (2 , 4))
        # a problem is counted alone , so it still arrives
        self.notify(Kind.PROBLEM_REPORTED , self.sara , self.alice)
        self.assertEqual(len(mail.outbox) , 3)
        # the others can still reach her , and the admins don't have a limit
        self.notify(Kind.REQUEST_RECEIVED , self.sara , create_user('bob'))
        for _ in range(3):
            self.notify(Kind.PROBLEM_CLOSED , self.sara)
        self.assertEqual(len(mail.outbox) , 7)

    @mock.patch('apps.notifications.throttles.NotificationEmailThrottle.limit' , 2)
    def test_deleting_an_account_doesnt_fill_the_inbox(self):
        for number in range(1 , 5):
            create_request(self.alice , self.sara , [self.cat] , number * 3 , number * 3 + 1)
        self.create_stay(handed_over_at=timezone.now())
        with self.captureOnCommitCallbacks(execute=True):
            self.alice.delete()
        self.assertEqual(Notification.objects.count() , 5)
        self.assertEqual(sorted(email.subject for email in mail.outbox)
                         , ['A problem was reported in your stay'] + ['A sitting request was cancelled'] * 2)

    def test_a_broken_mail_server_doesnt_stop_the_action(self):
        stay = self.create_stay(status='pending')
        with (self.settings(EMAIL_BACKEND='config.testing.BrokenEmailBackend') , self.assertLogs('apps.notifications.emails' , 'ERROR')
              , self.captureOnCommitCallbacks(execute=True)):
            self.act(self.sara , stay , 'accept')
        stay.refresh_from_db()
        self.assertEqual(stay.status , 'accepted')


class BackgroundEmailTests(TransactionTestCase):
    def test_the_response_doesnt_wait_for_the_mail_server(self):
        alice , sara = create_user('alice') , create_sitter('sara')
        stay = create_request(alice , sara , [create_pet(alice)])
        started , finish , sent = Event() , Event() , Event()

        def slow(*args):
            started.set()
            if finish.wait(timeout=20):
                sent.set()

        client = APIClient()
        client.force_authenticate(sara)
        with mock.patch('apps.notifications.emails.send_mail' , side_effect=slow):
            self.assertEqual(client.post(f'/api/sitting-requests/{stay.pk}/accept/').status_code , 200)
            # the response is already here , and the email is still being sent
            self.assertTrue(started.wait(timeout=10))
            self.assertFalse(sent.is_set())
            finish.set()
            self.assertTrue(sent.wait(timeout=10))


class ReadNotificationTests(NotificationTestCase):
    def notify(self , user , times=1):
        stay = self.create_stay()
        for _ in range(times):
            Notification.send(user , Kind.REQUEST_ACCEPTED , stay , self.sara)

    def test_list(self):
        self.notify(self.alice , 25)
        self.notify(self.sara)
        self.client.force_authenticate(self.alice)
        # the notifications with their actors , and the count
        with self.assertNumQueries(2):
            page = self.client.get(URL).data
        self.assertEqual((len(page['results']) , page['unread_count']) , (20 , 25))
        first = page['results'][0]
        self.assertEqual((first['kind'] , first['actor'] , first['read_at']) , ('request_accepted' , 'sara' , None))
        self.assertEqual(first['sitting_request'] , SittingRequest.objects.earliest('pk').pk)
        self.assertGreater(first['id'] , page['results'][1]['id'])
        self.assertEqual(len(self.client.get(page['next']).data['results']) , 5)

        # deleting the actor keeps them
        self.sara.delete()
        self.assertIsNone(self.client.get(URL).data['results'][-1]['actor'])

    def test_mark_as_read(self):
        self.notify(self.alice , 3)
        self.notify(self.sara)
        ids = list(Notification.objects.order_by('pk').values_list('pk' , flat=True))
        self.client.force_authenticate(self.alice)

        def read(data=None):
            return self.client.post(f'{URL}read/' , data , format='json')

        # the last one is for sara
        self.assertEqual(read({'ids': [ids[0] , ids[3] , 999999]}).data , {'unread_count': 2})
        first = Notification.objects.get(pk=ids[0]).read_at
        for data in ({'ids': []} , {'ids': 'x'} , {'ids': [2 ** 70]} , {'ids': list(range(1 , 102))}):
            self.assertEqual(read(data).status_code , 400 , data)
        self.assertEqual(read().data , {'unread_count': 0})
        # reading it again doesn't change when it was read
        self.assertEqual(Notification.objects.get(pk=ids[0]).read_at , first)
        self.assertIsNone(Notification.objects.get(pk=ids[3]).read_at)

    def test_anonymous_users_get_401(self):
        self.assertEqual(self.client.get(URL).status_code , 401)
        self.assertEqual(self.client.post(f'{URL}read/').status_code , 401)


# deleting the users has to be saved for real , because the database checks the links at the end
class DeletedAccountsTests(TransactionTestCase):
    def test_deleting_both_accounts_together(self):
        alice , sara = create_user('alice') , create_sitter('sara')
        create_request(alice , sara , [create_pet(alice)] , 0 , 3 , status='accepted' , handed_over_at=timezone.now())
        create_request(alice , sara , [create_pet(alice)] , 0 , 3 , status='accepted')
        User.objects.all().delete()
        self.assertEqual(SittingRequest.objects.get().status , 'disputed')
        self.assertFalse(Notification.objects.exists())

    # deletes the user while the action of the other side is being saved
    def delete_during(self , deleted , user , stay , action):
        errors = []

        def delete():
            try:
                User.objects.get(pk=deleted.pk).delete()
            except Exception as error:
                errors.append(error)
            finally:
                connection.close()

        thread = Thread(target=delete)
        client = APIClient()
        client.force_authenticate(user)
        with transaction.atomic():
            self.assertEqual(client.post(f'/api/sitting-requests/{stay.pk}/{action}/').status_code , 200)
            thread.start()
            # only save the action after the deletion is waiting for it
            self.wait_until_blocked()
        thread.join(timeout=10)
        self.assertEqual(errors , [])
        self.assertFalse(User.objects.filter(pk=deleted.pk).exists())

    def wait_until_blocked(self):
        for _ in range(100):
            with connection.cursor() as cursor:
                cursor.execute('SELECT count(*) FROM pg_locks WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid))')
                if cursor.fetchone()[0]:
                    return
            time.sleep(0.05)
        self.fail('the deletion never waited')

    def test_deleting_an_account_during_the_handover(self):
        alice , sara = create_user('alice') , create_sitter('sara')
        stay = create_request(alice , sara , [create_pet(alice)] , 0 , 3 , status='accepted')
        self.delete_during(sara , alice , stay , 'handover/confirm')
        stay.refresh_from_db()
        self.assertEqual(stay.status , 'disputed')
        self.assertEqual([n.kind for n in alice.notifications.all()] , ['problem_reported'])

    def test_deleting_an_account_that_is_being_notified(self):
        alice , sara = create_user('alice') , create_sitter('sara')
        stay = create_request(alice , sara , [create_pet(alice)] , 0 , 3 , status='disputed' , handed_over_at=timezone.now())
        self.delete_during(alice , sara , stay , 'return/confirm')
        self.assertFalse(Notification.objects.exists())


# using the in memory layer so the tests don't need redis
@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}})
class LiveNotificationTests(TransactionTestCase):
    def setUp(self):
        # each test runs in its own event loop , so it needs its own channel layer
        channel_layers.backends.clear()
        self.alice , self.sara = create_user('alice') , create_sitter('sara')
        self.stay = create_request(self.alice , self.sara , [create_pet(self.alice)] , 0 , 3 , status='accepted')

    async def open(self , user=None , path='notifications' , token=None):
        token = token or (AccessToken.for_user(user) if user else '')
        socket = WebsocketCommunicator(application , f'/ws/{path}/?token={token}' , headers=[(b'origin' , b'http://localhost:5173')])
        return socket , (await socket.connect(timeout=5))[0]

    @database_sync_to_async
    def confirm_handover(self):
        client = APIClient()
        client.force_authenticate(self.sara)
        return client.post(f'/api/sitting-requests/{self.stay.pk}/handover/confirm/').status_code

    async def test_only_the_receiver_gets_it_in_all_his_pages(self):
        first , _ = await self.open(self.alice)
        second , _ = await self.open(self.alice)
        sara , _ = await self.open(self.sara)
        self.assertEqual(await self.confirm_handover() , 200)
        for socket in (first , second):
            event = await socket.receive_json_from(timeout=5)
            self.assertEqual((event['type'] , event['kind'] , event['actor'] , event['sitting_request'] , event['read_at'])
                             , ('notification' , 'handover_confirmed' , 'sara' , self.stay.pk , None))
            self.assertEqual(event['id'] , (await Notification.objects.aget()).pk)
        self.assertTrue(await sara.receive_nothing())
        for socket in (first , second , sara):
            await socket.disconnect()

    async def test_check_ins_are_sent_live(self):
        await self.confirm_handover()
        alice , _ = await self.open(self.alice)

        def send():
            client = APIClient()
            client.force_authenticate(self.sara)
            with mock.patch('config.storage.PrivateStorage._save' , return_value='x.png'):
                return client.post(f'/api/sitting-requests/{self.stay.pk}/check-ins/' , {'photo': photo()} , format='multipart').status_code

        self.assertEqual(await database_sync_to_async(send)() , 201)
        self.assertEqual((await alice.receive_json_from(timeout=5))['kind'] , 'check_in_sent')
        await alice.disconnect()

    async def test_anonymous_and_banned_users_are_rejected(self):
        self.assertFalse((await self.open())[1])
        await User.objects.filter(pk=self.alice.pk).aupdate(is_active=False)
        self.assertFalse((await self.open(self.alice))[1])
        # the middleware checked him just before the ban
        with mock.patch('apps.chat.middleware.JWTAuthentication') as authentication:
            authentication.return_value.get_user.return_value = self.alice
            self.assertFalse((await self.open(self.alice))[1])

    async def test_banned_users_are_disconnected(self):
        alice , _ = await self.open(self.alice)
        self.alice.is_active = False
        await self.alice.asave()
        self.assertEqual(await alice.receive_output(timeout=5) , {'type': 'websocket.close' , 'code': 4001})

    async def test_banned_users_get_nothing_when_the_event_is_lost(self):
        alice , _ = await self.open(self.alice)
        # update doesn't send the event
        await User.objects.filter(pk=self.alice.pk).aupdate(is_active=False)
        await self.confirm_handover()
        self.assertEqual(await alice.receive_output(timeout=5) , {'type': 'websocket.close' , 'code': 4001})

    async def test_messages_from_the_client_are_ignored(self):
        alice , _ = await self.open(self.alice)
        await alice.send_to(text_data='not json')
        await alice.send_to(bytes_data=b'123')
        await self.confirm_handover()
        self.assertEqual((await alice.receive_json_from(timeout=5))['kind'] , 'handover_confirmed')
        await alice.disconnect()

    async def test_closed_when_the_token_expires(self):
        room , _ = await database_sync_to_async(Room.get_or_create_dm)(self.alice , self.sara)
        token = AccessToken.for_user(self.alice)
        token.set_exp(lifetime=timedelta(seconds=3))
        for path in ('notifications' , f'chat/{room.pk}'):
            socket , connected = await self.open(path=path , token=token)
            self.assertTrue(connected , path)
            event = {}
            while event.get('type') != 'websocket.close':
                event = await socket.receive_output(timeout=6)
            self.assertEqual(event['code'] , 4001 , path)
            await socket.disconnect(code=4001)
            token = AccessToken.for_user(self.alice)
            token.set_exp(lifetime=timedelta(seconds=3))

    # like when the computer was asleep , so the timer is late
    async def test_expired_tokens_get_nothing(self):
        with mock.patch('config.live.LiveConsumer.close_when_expired' , new=mock.AsyncMock()):
            alice , _ = await self.open(self.alice)
        with mock.patch('rest_framework_simplejwt.tokens.AccessToken.check_exp' , side_effect=TokenError):
            await self.confirm_handover()
            self.assertEqual(await alice.receive_output(timeout=5) , {'type': 'websocket.close' , 'code': 4001})

    async def test_actions_dont_wait_when_redis_is_stuck(self):
        async def stuck(*args):
            await asyncio.sleep(30)

        with mock.patch('config.live.get_channel_layer') as layer , mock.patch('config.live.SEND_TIMEOUT' , 0.1):
            layer.return_value.group_send = stuck
            start = time.monotonic()
            self.assertEqual(await self.confirm_handover() , 200)
        self.assertLess(time.monotonic() - start , 5)
        self.assertEqual(await Notification.objects.acount() , 1)

    # the change is already saved , so it can't fail
    async def test_actions_work_when_redis_is_down(self):
        with mock.patch('config.live.get_channel_layer' , side_effect=ConnectionRefusedError):
            self.assertEqual(await self.confirm_handover() , 200)
        self.assertEqual(await Notification.objects.acount() , 1)


# same tests but with the actual redis layer from settings.py , needs a running redis
@skipUnless(os.getenv('TEST_REDIS') , 'TEST_REDIS is not set')
@override_settings(CHANNEL_LAYERS=settings.CHANNEL_LAYERS)
class RedisLiveNotificationTests(LiveNotificationTests):
    pass
