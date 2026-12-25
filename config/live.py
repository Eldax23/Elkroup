import logging

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.layers import get_channel_layer
from django.db import transaction
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

logger = logging.getLogger(__name__)


# every connection of this user is in this group , whatever it was opened for
# so only send events that all the consumers know
def user_group(user_id):
    return f'user__{user_id}'


# sends an event to the open connections after the change is saved
def send_live(group , event):
    def send():
        try:
            async_to_sync(get_channel_layer().group_send)(group , event)
        except Exception:
            # the change itself is already saved , so it shouldn't fail because redis is down
            logger.exception('could not send a live event to %s' , group)

    transaction.on_commit(send)


# the base of the websockets , the token is only checked by the middleware when they are opened
class LiveConsumer(AsyncWebsocketConsumer):
    # false if he got banned , deleted or changed his password after opening it
    @database_sync_to_async
    def is_logged_in(self):
        try:
            JWTAuthentication().get_user(self.scope['access_token'])
            return True
        except AuthenticationFailed:
            return False

    # the user got banned , deleted or changed his password (check signals.py in the chat)
    async def logged_out(self , event):
        await self.close(code=4001)
