from django.db import models , transaction
from django.db.models.functions import Coalesce
from apps.users.models import User

# Create your models here.



# this is the Room model which holds all conversations between users
# could be a group or a dm
class Room(models.Model):
    # the name of the conversation (group name)
    # if its a group then it holds the group name
    name = models.CharField(max_length=50 , blank=True)

    # contains the people who participates in this convo (could be 2 or more)
    # user -> many convos , convo -> many users (many to many)
    members = models.ManyToManyField(User , blank=True , related_name="chat_rooms")


    # clarifies whether this is a groupchat or a dm
    is_dm = models.BooleanField(default=False)

    # denotes the user who created this room (conversation)
    created_by = models.ForeignKey(User , on_delete=models.SET_NULL , null=True , related_name="created_chats")

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Room: {self.name}" if self.name else f"DM Room {self.pk}"

    @classmethod
    def for_user(cls , user):
        # the rooms of this user with their members and last message
        # rooms with the most recent activity come first
        last_message = Message.objects.select_related('sender').order_by('-created_at' , '-id')[:1]
        return cls.objects.filter(members=user).annotate(
            last_activity=Coalesce(models.Max('messages__created_at') , 'created_at')
        ).prefetch_related(
            'members',
            models.Prefetch('messages' , queryset=last_message , to_attr='last_messages')
        ).order_by('-last_activity')

    @classmethod
    @transaction.atomic
    def get_or_create_dm(cls , user_a , user_b):
        # check if there is an existing room between two users
        # if not , then create one
        # both users are locked , so opening it twice at the same time doesn't create two rooms
        User.lock(user_a , user_b)

        rooms = cls.objects.filter(is_dm=True , members=user_a).filter(members=user_b)
        if rooms.exists():
            return rooms.first() , False
        
        room = cls.objects.create(is_dm=True , created_by=user_a)
        room.members.add(user_a , user_b)

        return room , True
        






class Message(models.Model):

    content = models.TextField()

    # the user who sent this message
    # user sends (many) messages (one-to-many)
    sender = models.ForeignKey(User , on_delete=models.CASCADE , related_name='sent_messages')

    # the room this message got sent in
    room = models.ForeignKey(Room , on_delete=models.CASCADE , related_name='messages')

    created_at = models.DateTimeField(auto_now_add=True)

