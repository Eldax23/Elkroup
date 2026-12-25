from django.utils import timezone
from drf_spectacular.utils import extend_schema , extend_schema_view
from rest_framework import generics
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Notification
from .pagination import NotificationPagination
from .serializers import MarkAsReadSerializer , NotificationSerializer , UnreadCountSerializer


def unread(user):
    return Notification.objects.filter(user=user , read_at=None)


@extend_schema_view(
    get=extend_schema(summary='List your notifications , newest first , with how many you didn\'t read'),
)
class NotificationListView(generics.ListAPIView):
    serializer_class = NotificationSerializer
    pagination_class = NotificationPagination

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).select_related('actor')

    def list(self , request , *args , **kwargs):
        response = super().list(request , *args , **kwargs)
        response.data['unread_count'] = unread(request.user).count()
        return response


# the ids of other users are ignored , so it doesn't tell that they exist
class MarkAsReadView(APIView):
    @extend_schema(summary='Mark some of your notifications as read , or all of them'
                   , request=MarkAsReadSerializer , responses=UnreadCountSerializer)
    def post(self , request):
        serializer = MarkAsReadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        notifications = unread(request.user)
        if 'ids' in serializer.validated_data:
            notifications = notifications.filter(pk__in=serializer.validated_data['ids'])
        notifications.update(read_at=timezone.now())
        return Response({'unread_count': unread(request.user).count()})
