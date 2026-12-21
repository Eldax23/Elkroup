from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from .models import Message , Room
from apps.users.serializers import UserSerializer
from apps.users.models import User

class RoomSerializer(serializers.ModelSerializer):
    # current members of the chat
    members = UserSerializer(many=True , read_only=True)
    # the most recent message , null if nobody sent anything yet
    last_message = serializers.SerializerMethodField()
    class Meta:
        model = Room
        fields = ('id' , 'name' , 'members' , 'is_dm' , 'created_at' , 'last_message')

    # the api docs can't guess the type of a method
    @extend_schema_field({'allOf': [{'$ref': '#/components/schemas/Message'}] , 'nullable': True})
    def get_last_message(self , obj):
        # fetched in the query itself (check for_user in models.py)
        message = obj.last_messages[0] if obj.last_messages else None
        return MessageSerializer(message , context=self.context).data if message else None



class MessageSerializer(serializers.ModelSerializer):
    # the user who sent the message
    sender = UserSerializer(read_only=True)
    class Meta:
        model = Message
        fields = ('id' , 'content' , 'sender', 'created_at')
        read_only_fields = ('id' , 'sender' , 'created_at')


class CreateDMSerializer(serializers.Serializer):
    username = serializers.CharField()


class CreateGroupSerializer(serializers.Serializer):
    # same max length as the name in the Room model
    name = serializers.CharField(max_length=50)
    # usernames of the members
    members = serializers.ListField(child=serializers.CharField() , default=list)

    def validate_members(self , usernames):
        users = list(User.objects.filter(username__in=usernames))
        unknown = set(usernames) - {user.username for user in users}
        if unknown:
            raise serializers.ValidationError(f"users not found: {', '.join(sorted(unknown))}")

        # return the actual users instead of their usernames
        return users