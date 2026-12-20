from django.urls import path
from . import views

urlpatterns = [
    path('pets/' , views.MyPetsView.as_view() , name='my-pets'),
    path('pets/<int:pk>/' , views.PetDetailView.as_view() , name='pet-detail'),
    path('users/<str:username>/pets/' , views.UserPetsView.as_view() , name='user-pets'),

    # photos
    path('pets/<int:pk>/photos/' , views.AddPetPhotoView.as_view() , name='add-pet-photo'),
    path('pets/<int:pet_id>/photos/<int:pk>/' , views.DeletePetPhotoView.as_view() , name='delete-pet-photo'),

    # private instructions
    path('pets/<int:pk>/care-sheet/' , views.CareSheetView.as_view() , name='care-sheet'),
]
