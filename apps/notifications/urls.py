from django.urls import path
from . import views

urlpatterns = [
    path('notifications/' , views.NotificationListView.as_view() , name='notifications'),
    path('notifications/read/' , views.MarkAsReadView.as_view() , name='mark-notifications-as-read'),
]
