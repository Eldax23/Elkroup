from rest_framework import serializers

from .models import Notification


# also sent through the websocket , so it only has simple values
class NotificationSerializer(serializers.ModelSerializer):
    actor = serializers.CharField(source='actor.username' , read_only=True , allow_null=True , default=None
                                  , help_text='the username of who did it , null for an admin or a deleted account')
    sitting_request = serializers.IntegerField(source='sitting_request_id' , read_only=True)

    class Meta:
        model = Notification
        fields = ('id' , 'kind' , 'actor' , 'sitting_request' , 'read_at' , 'created_at')
        read_only_fields = fields


class MarkAsReadSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1 , max_value=2 ** 63 - 1) , required=False , allow_empty=False , max_length=100
        , help_text='the notifications to mark , or leave it out to mark all of them'
    )


class UnreadCountSerializer(serializers.Serializer):
    unread_count = serializers.IntegerField()
