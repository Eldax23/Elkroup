from django.urls import path
from . import views

urlpatterns = [
    path('pets/' , views.MyPetsView.as_view() , name='my-pets'),
    path('pets/<int:pk>/' , views.PetDetailView.as_view() , name='pet-detail'),
    path('users/<str:username>/pets/' , views.UserPetsView.as_view() , name='user-pets'),
]
