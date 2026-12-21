from django.urls import path
from . import views

urlpatterns = [
    path('sitters/' , views.SitterListView.as_view() , name='sitters'),
    path('sitters/me/' , views.MySitterProfileView.as_view() , name='my-sitter-profile'),
    path('users/<str:username>/sitter/' , views.UserSitterProfileView.as_view() , name='user-sitter-profile'),
]
