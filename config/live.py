import asyncio
import logging
import time

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.layers import get_channel_layer
from django.db import transaction
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import TokenError

logger = logging.getLogger(__name__)

# how many seconds to wait for redis , the user is waiting for the response at the same time
SEND_TIMEOUT = 2


# every connection of this user is in this group , whatever it was opened for
# so only send events that all the consumers know
def user_group(user_id):
    return f'user__{user_id}'


# sends an event to the open connections after the change is saved
def send_live(group , event):
    async def deliver():
        await asyncio.wait_for(get_channel_layer().group_send(group , event) , SEND_TIMEOUT)

    def send():
        try:
            async_to_sync(deliver)()
        except Exception:
            # the change itself is already saved , so it shouldn't fail because redis is down or stuck
            logger.exception('could not send a live event to %s' , group)

    transaction.on_commit(send)


# the base of the websockets , the token is only checked by the middleware when they are opened
class LiveConsumer(AsyncWebsocketConsumer):
    expiry = None

    # closed when the token expires , so a stolen one can't be used forever
    # the website opens it again with a new token
    async def accept(self , *args , **kwargs):
        await super().accept(*args , **kwargs)
        self.expiry = asyncio.create_task(self.close_when_expired())

    async def close_when_expired(self):
        await asyncio.sleep(max(0 , self.scope['access_token']['exp'] - time.time()))
        await self.close(code=4001)

    async def websocket_disconnect(self , message):
        if self.expiry:
            self.expiry.cancel()
        await super().websocket_disconnect(message)

    # false if the token expired , or he got banned , deleted or changed his password after opening it
    @database_sync_to_async
    def is_logged_in(self):
        try:
            self.scope['access_token'].check_exp()
            JWTAuthentication().get_user(self.scope['access_token'])
            return True
        except (AuthenticationFailed , TokenError):
            return False

    # the user got banned , deleted or changed his password (check signals.py in the chat)
    async def logged_out(self , event):
        await self.close(code=4001)
