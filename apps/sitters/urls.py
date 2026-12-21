from django.urls import path
from . import views

urlpatterns = [
    path('sitters/me/' , views.MySitterProfileView.as_view() , name='my-sitter-profile'),
    path('users/<str:username>/sitter/' , views.UserSitterProfileView.as_view() , name='user-sitter-profile'),
]
