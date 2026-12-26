from django.db import models

from apps.stays.models import SittingRequest
from apps.users.models import User
from config.live import send_live
from .emails import send_notification_email


# the open pages of this user that are waiting for notifications
def notifications_group(user_id):
    return f'notifications__{user_id}'


# tells a user that something happened in one of his stays
# the text isn't saved , the website writes it from the kind so it can be translated
class Notification(models.Model):
    class Kind(models.TextChoices):
        REQUEST_RECEIVED = 'request_received'
        REQUEST_ACCEPTED = 'request_accepted'
        REQUEST_DECLINED = 'request_declined'
        REQUEST_CANCELLED = 'request_cancelled'
        HANDOVER_CONFIRMED = 'handover_confirmed'
        HANDOVER_REJECTED = 'handover_rejected'
        CHECK_IN_SENT = 'check_in_sent'
        RETURN_CONFIRMED = 'return_confirmed'
        PROBLEM_REPORTED = 'problem_reported'
        # by an admin
        PROBLEM_CLOSED = 'problem_closed'

    # who receives it
    user = models.ForeignKey(User , on_delete=models.CASCADE , related_name='notifications')
    kind = models.CharField(max_length=30 , choices=Kind.choices)
    # who did it , null if it was an admin or he deleted his account
    actor = models.ForeignKey(User , on_delete=models.SET_NULL , null=True , related_name='+')
    sitting_request = models.ForeignKey(SittingRequest , on_delete=models.CASCADE , related_name='notifications')
    # null until he reads it
    read_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['user' , '-created_at' , '-id'] , name='newest_notifications')]

    def __str__(self):
        return f"{self.kind} for user {self.user_id}"

    # saves it with the change that caused it , and shows it in the open pages after both are saved
    # the important ones are also sent by email
    @classmethod
    def send(cls , user , kind , sitting_request , actor=None):
        # he deleted his account
        if user is None:
            return

        from .serializers import NotificationSerializer
        notification = cls.objects.create(user=user , kind=kind , sitting_request=sitting_request , actor=actor)
        data = dict(NotificationSerializer(notification).data)
        send_live(notifications_group(user.pk) , {'type': 'notification' , 'notification': data})
        send_notification_email(notification)
