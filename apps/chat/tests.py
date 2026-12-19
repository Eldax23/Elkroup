import json
import os
from unittest import skipUnless

from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.test import TransactionTestCase , override_settings
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.users.models import User
from config.asgi import application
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


# using the in memory layer so the tests don't need redis
@override_settings(CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}})
class ChatConsumerTests(TransactionTestCase):
    def setUp(self):
        self.alice , self.bob , self.carol = create_users()
        self.room , _ = Room.get_or_create_dm(self.alice , self.bob)
        self.message = Message.objects.create(room=self.room , sender=self.alice , content='original')

    async def join(self , user):
        url = f'/ws/chat/{self.room.pk}/?token={AccessToken.for_user(user)}'
        socket = WebsocketCommunicator(application , url , headers=[(b'origin' , b'http://localhost:5173')])
        connected , _ = await socket.connect()
        return socket , connected

    async def join_both(self):
        alice , _ = await self.join(self.alice)
        bob , _ = await self.join(self.bob)
        await self.events(alice)
        await self.events(bob)
        return alice , bob

    # all the events that were sent to this socket so far
    async def events(self , socket):
        events = []
        while not await socket.receive_nothing(timeout=0.1):
            events.append(json.loads(await socket.receive_from()))
        return events

    async def test_outsiders_are_rejected_silently(self):
        alice , _ = await self.join(self.alice)
        await self.events(alice)
        carol , connected = await self.join(self.carol)
        self.assertFalse(connected)
        await carol.disconnect()
        self.assertEqual(await self.events(alice) , [])
        await alice.disconnect()

    async def test_presence(self):
        alice , _ = await self.join(self.alice)
        bob , _ = await self.join(self.bob)
        online = {event['username'] for event in await self.events(bob) if event['online']}
        self.assertEqual(online , {'alice' , 'bob'})

        # closing one of two tabs keeps the user online
        second_tab , _ = await self.join(self.bob)
        await self.events(alice)
        await second_tab.disconnect()
        self.assertTrue((await self.events(alice))[-1]['online'])

        await bob.disconnect()
        self.assertFalse((await self.events(alice))[-1]['online'])
        await alice.disconnect()

    async def test_message_and_typing(self):
        alice , bob = await self.join_both()
        await alice.send_json_to({'type': 'message' , 'content': ' hey '})
        await alice.send_json_to({'type': 'typing' , 'is_typing': False})
        message , typing = await self.events(bob)
        self.assertEqual((message['content'] , message['sender']) , ('hey' , 'alice'))
        self.assertFalse(typing['is_typing'])
        await alice.disconnect()
        await bob.disconnect()

    async def test_only_the_sender_can_edit_or_delete(self):
        alice , bob = await self.join_both()
        edit = {'type': 'edit' , 'message_id': self.message.pk , 'new_message': 'edited'}
        delete = {'type': 'delete' , 'message_id': self.message.pk}

        await bob.send_json_to(edit)
        await bob.send_json_to(delete)
        self.assertEqual([event['type'] for event in await self.events(bob)] , ['error' , 'error'])
        self.assertEqual(await self.events(alice) , [])

        await alice.send_json_to(edit)
        self.assertEqual((await self.events(bob))[0]['new_message'] , 'edited')
        await self.message.arefresh_from_db()
        self.assertEqual(self.message.content , 'edited')

        await alice.send_json_to(delete)
        self.assertEqual((await self.events(bob))[0]['type'] , 'delete')
        self.assertFalse(await Message.objects.filter(pk=self.message.pk).aexists())
        await alice.disconnect()
        await bob.disconnect()

    async def test_invalid_payloads_do_not_crash(self):
        alice , _ = await self.join(self.alice)
        await self.events(alice)
        for payload in ('not json' , '[1]' , '{"type": "message", "content": 5}'
                        , '{"type": "edit", "message_id": "x"}' , '{"type": "delete", "message_id": {}}'):
            await alice.send_to(text_data=payload)
        await alice.send_to(bytes_data=b'123')
        await alice.send_json_to({'type': 'message' , 'content': 'still alive'})
        self.assertEqual((await self.events(alice))[-1]['content'] , 'still alive')
        await alice.disconnect()


# same tests but with the actual redis layer from settings.py , needs a running redis
# run it with: TEST_REDIS=1 python manage.py test apps.chat
@skipUnless(os.getenv('TEST_REDIS') , 'TEST_REDIS is not set')
@override_settings(CHANNEL_LAYERS=settings.CHANNEL_LAYERS)
class RedisChatConsumerTests(ChatConsumerTests):
    pass
