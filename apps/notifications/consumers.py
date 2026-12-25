import json

from config.live import LiveConsumer , user_group
from .models import notifications_group


# only sends the new notifications , the old ones and marking them as read are in the api
class NotificationConsumer(LiveConsumer):
    groups_joined = ()

    async def connect(self):
        user = self.scope['user']
        if not user.is_authenticated:
            await self.close()
            return

        # the first one closes the connection when the user gets banned or changes his password
        self.groups_joined = (user_group(user.pk) , notifications_group(user.pk))
        for group in self.groups_joined:
            await self.channel_layer.group_add(group , self.channel_name)

        # he could have been banned just before joining the groups
        if not await self.is_logged_in():
            await self.leave_groups()
            await self.close()
            return
        await self.accept()

    async def disconnect(self , code):
        await self.leave_groups()

    async def leave_groups(self):
        for group in self.groups_joined:
            await self.channel_layer.group_discard(group , self.channel_name)
        self.groups_joined = ()

    async def notification(self , event):
        # in case the event that closes the connection was lost
        if not await self.is_logged_in():
            await self.close(code=4001)
            return
        await self.send(text_data=json.dumps({'type': 'notification' , **event['notification']}))
