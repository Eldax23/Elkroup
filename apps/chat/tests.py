import os
from unittest import mock , skipUnless

from channels.db import database_sync_to_async
from channels.layers import channel_layers
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.test import TransactionTestCase , override_settings
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.users.models import User
from config.asgi import application
from config.testing import run_together
from .models import Room , Message


def create_users():
    return [
        User.objects.create_user(username=name , email=f'{name}@example.com' , password='StrongPass123!')
        for name in ('alice' , 'bob' , 'carol')
    ]


class RoomTests(APITestCase):
    def setUp(self):
        self.alice , self.bob , self.carol = create_users()
        self.room , _ = Room.get_or_create_dm(self.alice , self.bob)
        self.client.force_authenticate(self.alice)

    def test_rooms_are_only_visible_to_members(self):
        self.assertEqual(len(self.client.get('/api/rooms/').data) , 1)
        self.client.force_authenticate(self.carol)
        self.assertEqual(self.client.get('/api/rooms/').data , [])
        self.assertEqual(self.client.get(f'/api/rooms/{self.room.pk}/').status_code , 404)
        self.assertEqual(self.client.get(f'/api/rooms/{self.room.pk}/messages/').status_code , 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get('/api/rooms/').status_code , 401)

    def test_last_message_and_order(self):
        group = self.client.post('/api/rooms/group/' , {'name': 'g' , 'members': ['bob']} , format='json').data
        self.assertIsNone(group['last_message'])
        Message.objects.create(room=self.room , sender=self.bob , content='first')
        Message.objects.create(room=self.room , sender=self.bob , content='last')
        rooms = self.client.get('/api/rooms/').data
        self.assertEqual([room['id'] for room in rooms] , [self.room.pk , group['id']])
        self.assertEqual(rooms[0]['last_message']['content'] , 'last')
        self.assertEqual(len(rooms[0]['members']) , 2)

    def test_create_dm(self):
        res = self.client.post('/api/rooms/dm/' , {'username': 'bob'})
        self.assertEqual((res.status_code , res.data['id']) , (200 , self.room.pk))
        self.assertEqual(self.client.post('/api/rooms/dm/' , {'username': 'carol'}).status_code , 201)

    def test_create_group_validation(self):
        for data in ({'name': ' '} , {'name': 'x' * 51} , {'name': 'g' , 'members': ['ghost']} , {'name': 'g' , 'members': 'bob'}):
            res = self.client.post('/api/rooms/group/' , data , format='json')
            self.assertEqual(res.status_code , 400 , data)

    def test_messages_are_paginated(self):
        for i in range(35):
            Message.objects.create(room=self.room , sender=self.bob , content=str(i))
        page = self.client.get(f'/api/rooms/{self.room.pk}/messages/').data
        self.assertEqual(len(page['results']) , 30)
        self.assertEqual(page['results'][0]['content'] , '34')
        self.assertEqual(len(self.client.get(page['next']).data['results']) , 5)


class DuplicateRequestTests(TransactionTestCase):
    def test_both_users_opening_a_dm_at_the_same_time(self):
        alice , bob , _ = create_users()
        pairs = [(alice , bob) , (bob , alice)] * 4
        results = run_together(lambda: Room.get_or_create_dm(*pairs.pop()))
        self.assertEqual(len({room.pk for room , _ in results}) , 1)
        self.assertEqual(sum(created for _ , created in results) , 1)
        self.assertEqual(Room.objects.count() , 1)


# using the in memory layer so the tests don't need redis
@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}})
class ChatConsumerTests(TransactionTestCase):
    def setUp(self):
        # each test runs in its own event loop , so it needs its own channel layer
        channel_layers.backends.clear()
        self.alice , self.bob , self.carol = create_users()
        self.room , _ = Room.get_or_create_dm(self.alice , self.bob)
        self.message = Message.objects.create(room=self.room , sender=self.alice , content='original')

    async def join(self , user):
        url = f'/ws/chat/{self.room.pk}/?token={AccessToken.for_user(user)}'
        socket = WebsocketCommunicator(application , url , headers=[(b'origin' , b'http://localhost:5173')])
        connected , _ = await socket.connect(timeout=5)
        return socket , connected

    async def join_both(self):
        alice , _ = await self.join(self.alice)
        bob , _ = await self.join(self.bob)
        await self.until(alice , type='presence' , username='bob')
        await self.until(bob , type='presence' , username='alice')
        return alice , bob

    # reads the events of this socket until it finds the expected one
    # returns all the events that were read , the expected one is the last
    async def until(self , socket , **expected):
        events = []
        while True:
            event = await socket.receive_json_from(timeout=5)
            events.append(event)
            if expected.items() <= event.items():
                return events

    async def test_characters_that_cannot_be_saved_are_removed(self):
        alice , _ = await self.join(self.alice)
        await alice.send_json_to({'type': 'message' , 'content': 'he\x00y\ud800'})
        events = await self.until(alice , type='message')
        self.assertEqual(events[-1]['content'] , 'hey')
        await alice.disconnect()

    async def test_outsiders_are_rejected_silently(self):
        alice , _ = await self.join(self.alice)
        carol , connected = await self.join(self.carol)
        self.assertFalse(connected)
        await carol.disconnect()

        await alice.send_json_to({'type': 'message' , 'content': 'hey'})
        events = await self.until(alice , type='message')
        self.assertNotIn('carol' , [event.get('username') for event in events])
        await alice.disconnect()

    async def test_presence(self):
        # join_both checks that each one of them sees that the other is online
        alice , bob = await self.join_both()

        # closing one of two tabs keeps the user online
        second_tab , _ = await self.join(self.bob)
        await second_tab.disconnect()
        await self.until(alice , type='presence' , username='bob' , online=False)
        await self.until(alice , type='presence' , username='bob' , online=True)

        await bob.disconnect()
        await self.until(alice , type='presence' , username='bob' , online=False)
        await alice.send_json_to({'type': 'message' , 'content': 'anyone?'})
        events = await self.until(alice , type='message')
        self.assertEqual([event['type'] for event in events] , ['message'])
        await alice.disconnect()

    # waits until the server closes this socket , after reading what was sent before that
    async def closed(self , socket):
        while True:
            event = await socket.receive_output(timeout=5)
            if event['type'] == 'websocket.close':
                return event['code']

    async def test_banned_users_are_disconnected(self):
        alice , bob = await self.join_both()
        # an edit that isn't a ban keeps him connected
        self.bob.bio = 'hello'
        await self.bob.asave()
        self.bob.is_active = False
        await self.bob.asave()
        self.assertEqual(await self.closed(bob) , 4001)
        # the server ends the connection , like a real one does after closing it
        await bob.disconnect(code=4001)
        await self.until(alice , type='presence' , username='bob' , online=False)

        # he can't come back with the same token , and alice is still connected
        again , connected = await self.join(self.bob)
        self.assertFalse(connected)
        await alice.send_json_to({'type': 'message' , 'content': 'hey'})
        await self.until(alice , type='message')
        await alice.disconnect()

    async def test_banned_users_cant_send_when_the_event_is_lost(self):
        bob , _ = await self.join(self.bob)
        # update doesn't send the event
        await User.objects.filter(pk=self.bob.pk).aupdate(is_active=False)
        await bob.send_json_to({'type': 'message' , 'content': 'still here'})
        self.assertEqual(await self.closed(bob) , 4001)
        self.assertFalse(await Message.objects.filter(content='still here').aexists())

    async def test_banned_while_connecting(self):
        await User.objects.filter(pk=self.bob.pk).aupdate(is_active=False)
        # the middleware checked him just before the ban
        with mock.patch('apps.chat.middleware.JWTAuthentication') as authentication:
            authentication.return_value.get_user.return_value = self.bob
            _ , connected = await self.join(self.bob)
        self.assertFalse(connected)

    async def test_changing_the_password_closes_the_chats(self):
        url = f'/ws/chat/{self.room.pk}/?token={AccessToken.for_user(self.bob)}'
        bob , _ = await self.join(self.bob)
        await database_sync_to_async(self.bob.set_password)('AnotherPass456!')
        await self.bob.asave(update_fields=['password'])
        self.assertEqual(await self.closed(bob) , 4001)

        old = WebsocketCommunicator(application , url , headers=[(b'origin' , b'http://localhost:5173')])
        self.assertFalse((await old.connect(timeout=5))[0])
        # a new token works
        new , connected = await self.join(self.bob)
        self.assertTrue(connected)
        await new.disconnect()

    async def test_deleted_users_are_disconnected(self):
        carol_room = await database_sync_to_async(Room.get_or_create_dm)(self.alice , self.carol)
        self.room = carol_room[0]
        carol , _ = await self.join(self.carol)
        await self.carol.adelete()
        self.assertEqual(await self.closed(carol) , 4001)

    async def test_message_and_typing(self):
        alice , bob = await self.join_both()
        await alice.send_json_to({'type': 'message' , 'content': ' hey '})
        message = (await self.until(bob , type='message'))[-1]
        self.assertEqual((message['content'] , message['sender']) , ('hey' , 'alice'))

        for is_typing in (True , False):
            await alice.send_json_to({'type': 'typing' , 'is_typing': is_typing})
            typing = (await self.until(bob , type='typing'))[-1]
            self.assertEqual(typing['is_typing'] , is_typing)
        await alice.disconnect()
        await bob.disconnect()

    async def test_only_the_sender_can_edit_or_delete(self):
        alice , bob = await self.join_both()
        edit = {'type': 'edit' , 'message_id': self.message.pk}
        delete = {'type': 'delete' , 'message_id': self.message.pk}

        await bob.send_json_to({**edit , 'new_message': 'forged'})
        await self.until(bob , type='error')
        await bob.send_json_to(delete)
        await self.until(bob , type='error')

        # the first edit that alice receives must be her own , not the one from bob
        await alice.send_json_to({**edit , 'new_message': 'edited'})
        events = await self.until(alice , type='edit')
        self.assertEqual(events[-1]['new_message'] , 'edited')
        self.assertNotIn('delete' , [event['type'] for event in events])
        await self.message.arefresh_from_db()
        self.assertEqual(self.message.content , 'edited')

        await alice.send_json_to(delete)
        await self.until(bob , type='delete')
        self.assertFalse(await Message.objects.filter(pk=self.message.pk).aexists())
        await alice.disconnect()
        await bob.disconnect()

    async def test_invalid_payloads_do_not_crash(self):
        alice , _ = await self.join(self.alice)
        for payload in ('not json' , '[1]' , '{"type": "message", "content": 5}'
                        , '{"type": "edit", "message_id": "x"}' , '{"type": "delete", "message_id": {}}'):
            await alice.send_to(text_data=payload)
        await alice.send_to(bytes_data=b'123')
        await alice.send_json_to({'type': 'message' , 'content': 'still alive'})
        message = (await self.until(alice , type='message'))[-1]
        self.assertEqual(message['content'] , 'still alive')
        await alice.disconnect()


# same tests but with the actual redis layer from settings.py , needs a running redis
# run it with: TEST_REDIS=1 python manage.py test apps.chat
@skipUnless(os.getenv('TEST_REDIS') , 'TEST_REDIS is not set')
@override_settings(CHANNEL_LAYERS=settings.CHANNEL_LAYERS)
class RedisChatConsumerTests(ChatConsumerTests):
    pass
