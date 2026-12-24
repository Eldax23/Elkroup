from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Room , Message
from .signals import user_group
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
import json
import logging

logger = logging.getLogger(__name__)


class ChatConsumer(AsyncWebsocketConsumer):

    # triggers when connected to the websocket
    async def connect(self):
        # get the the user who wants to connect to the chat
        self.user = self.scope['user']

        # if he is not authenticated  , stop the connection
        if not self.user.is_authenticated:
            logger.warning("Connection rejected: anonymous user attempting to join room")
            await self.close()
            return

        logger.info(f"User {self.user.id} ({self.user.username}) connecting to chat")
        
        self.room_id = self.scope['url_route']['kwargs']['room_id']
        # used to close the connection when the user gets banned or changes his password
        await self.channel_layer.group_add(user_group(self.user.id) , self.channel_name)

        # check if the user belongs to the conversation
        # he could have been banned just before joining the group above , so check that again too
        if not await self.is_logged_in() or not await self.is_member():
            await self.channel_layer.group_discard(user_group(self.user.id) , self.channel_name)
            await self.close()
            return

        # only set after the check , so rejected users don't trigger presence on disconnect
        self.room_group = f'room__{self.room_id}'

        # adding the connection to the room
        await self.channel_layer.group_add(self.room_group , self.channel_name)
        await self.accept()

        # return json response when successfully connected
        # triggers the presence event handler
        await self.channel_layer.group_send(self.room_group , {
            'type': 'presence',
            'user_id': self.user.id,
            'username': self.user.username,
            'online': True,
            'reply_to': self.channel_name
        })

    
    # triggers when disconnected from the websocket
    # which also triggers the presence event handler
    async def disconnect(self, code):
        if hasattr(self,'room_group'):
            await self.channel_layer.group_discard(user_group(self.user.id) , self.channel_name)
            await self.channel_layer.group_discard(self.room_group , self.channel_name)
            await self.channel_layer.group_send(self.room_group , {
                'type': 'presence',
                'user_id': self.user.id,
                'username': self.user.username,
                'online': False
            })


    async def send_error(self , detail):
        await self.send(text_data=json.dumps({
            'type': 'error',
            'detail': detail
        }))


    async def receive(self, text_data=None, bytes_data=None):
        # in case the event that closes the chat was lost (redis was down for example)
        if not await self.is_logged_in():
            await self.close(code=4001)
            return

        try:
            data = json.loads(text_data or '')
        except json.JSONDecodeError:
            await self.send_error('Invalid JSON payload.')
            return

        # the payload must be a json object (not a list , number ...)
        if not isinstance(data , dict):
            await self.send_error('Invalid JSON payload.')
            return

        # get type of message , chat_message , edit_message , delete_message
        msg_type = data.get('type')

        if msg_type == 'message':
            content = self.clean_content(data.get('content'))

            if not content:
                # user sent an empty message
                return
            
            # save message to db
            message = await self.save_message_in_db(content)
            await self.channel_layer.group_send(self.room_group , {
                'type': 'chat_message',
                'id': message.id,
                'content': message.content,
                'sender': self.user.username,
                'created_at': message.created_at.isoformat()
            })

        elif msg_type == 'typing':
            # send a request that triggers the typing_indication event handler function
            await self.channel_layer.group_send(self.room_group , {
                'type': 'typing_indicator',
                'user_id': self.user.id,
                'username': self.user.username,
                'is_typing': bool(data.get('is_typing' , True))
            })
        
        elif msg_type == 'edit':
            msg_id = data.get('message_id')
            newMessage = self.clean_content(data.get('new_message'))
            if isinstance(msg_id , int) and newMessage:
                edited = await self.edit_message_in_db(msg_id=msg_id , newMessage=newMessage)
                if not edited:
                    await self.send_error('You can only edit your own messages.')
                    return

                # triggers the message_edited event handler
                await self.channel_layer.group_send(self.room_group , {
                    'type': 'message_edited',
                    'message_id': msg_id,
                    'new_message': newMessage
                })

        elif msg_type in ('delete' , 'deleted'):
            msg_id = data.get('message_id')
            if isinstance(msg_id , int):
                deleted = await self.delete_message_in_db(msg_id=msg_id)
                if not deleted:
                    await self.send_error('You can only delete your own messages.')
                    return

                # triggers the message_deleted event handler
                await self.channel_layer.group_send(self.room_group , {
                    'type': 'message_deleted',
                    'message_id': msg_id,
                })



        
    # returns the stripped text , or an empty string if its not a text
    def clean_content(self , content):
        if not isinstance(content , str):
            return ''

        # remove what the database can't store (null characters and broken unicode)
        content = content.replace('\x00' , '').encode('utf-8' , 'ignore').decode()
        return content.strip()


# ----------------------------- event handlers ----------------------------

    async def chat_message(self , event):
     await self.send(text_data=json.dumps({
        'type': 'message',
        'id': event['id'],
        'content': event['content'],
        'sender': event['sender'],
        'created_at': event['created_at']
     }))


    async def typing_indicator(self , event):
     await self.send(text_data = json.dumps({
        'type': 'typing',
        'user_id': event['user_id'],
        'username': event['username'],
        'is_typing': event['is_typing']
     }))



    async def message_edited(self , event):
     await self.send(text_data=json.dumps({
        'type': 'edit',
        'message_id': event['message_id'],
        'new_message': event['new_message']
     }))


    async def message_deleted(self , event):
        await self.send(text_data=json.dumps({
        'type': 'delete',
        'message_id': event['message_id'],
        }))

    async def presence(self , event):
        await self.send(text_data=json.dumps({
            'type': 'presence',
            'user_id': event['user_id'],
            'username': event['username'],
            'online': event['online']
        }))

        me = {
            'type': 'presence',
            'user_id': self.user.id,
            'username': self.user.username,
            'online': True
        }

        # somebody just joined , so tell him that this user is already online
        reply_to = event.get('reply_to')
        if reply_to and reply_to != self.channel_name:
            await self.channel_layer.send(reply_to , me)

        # this user closed one of his tabs but he is still connected from this one
        if not event['online'] and event['user_id'] == self.user.id:
            await self.channel_layer.group_send(self.room_group , me)


    # the user got banned , deleted or changed his password (check signals.py)
    async def logged_out(self , event):
        await self.close(code=4001)


    # false if he got banned , deleted or changed his password after opening the chat
    @database_sync_to_async
    def is_logged_in(self):
        try:
            JWTAuthentication().get_user(self.scope['access_token'])
            return True
        except AuthenticationFailed:
            return False

    # check whether a user a member of this room or no
    @database_sync_to_async
    def is_member(self):
        return Room.objects.filter(pk=self.room_id , members=self.user).exists()

    @database_sync_to_async
    def save_message_in_db(self , content):
    # get the current room
        curr_room = Room.objects.get(pk=self.room_id)

        return Message.objects.create(room=curr_room , sender=self.user , content=content)


    @database_sync_to_async
    def edit_message_in_db(self , msg_id , newMessage):
        try: 
            # the message must be in this room and sent by this user
            message = Message.objects.get(pk=msg_id , room_id=self.room_id , sender=self.user)
            message.content = newMessage
            message.save()
            return True
        except Message.DoesNotExist:
            return False

    @database_sync_to_async
    def delete_message_in_db(self , msg_id):
        try:
            message = Message.objects.get(pk=msg_id , room_id=self.room_id , sender=self.user)
            message.delete()
            return True
        except Message.DoesNotExist:
            return False
    

