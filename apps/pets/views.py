from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema , extend_schema_view
from rest_framework import generics , permissions , serializers

from apps.stays.models import SittingRequest
from apps.users.models import User
from .models import CareSheet , Pet , PetPhoto
from .permissions import IsOwnerOrReadOnly
from .serializers import CareSheetSerializer , PetPhotoSerializer , PetSerializer


# list your own pets , or add a new one
@extend_schema_view(
    get=extend_schema(summary='List your own pets'),
    post=extend_schema(summary='Add a pet'),
)
class MyPetsView(generics.ListCreateAPIView):
    serializer_class = PetSerializer

    def get_queryset(self):
        return Pet.objects.filter(owner=self.request.user).with_details().order_by('created_at' , 'id')

    def perform_create(self , serializer):
        serializer.save(owner=self.request.user)


# the pets of a specific user based on his username
@extend_schema_view(
    get=extend_schema(summary='List the pets of a user'),
)
class UserPetsView(generics.ListAPIView):
    serializer_class = PetSerializer

    def get_queryset(self):
        user = get_object_or_404(User , username=self.kwargs['username'])
        return Pet.objects.filter(owner=user).with_details().order_by('created_at' , 'id')


@extend_schema_view(
    get=extend_schema(summary='Get a pet with its photos and owner history'),
    put=extend_schema(summary='Edit your pet'),
    patch=extend_schema(summary='Edit some fields of your pet'),
    delete=extend_schema(summary='Delete your pet and its photos'),
)
class PetDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Pet.objects.with_details()
    serializer_class = PetSerializer
    permission_classes = [permissions.IsAuthenticated , IsOwnerOrReadOnly]

    @transaction.atomic
    def perform_destroy(self , instance):
        # wait for the photos that are being uploaded , so they get deleted too
        pet = get_object_or_404(Pet.objects.select_for_update() , pk=instance.pk)
        if SittingRequest.objects.filter(pets=pet).active().exists():
            raise serializers.ValidationError({'detail': 'this pet has a sitting request , cancel it first'})
        pet.delete()


@extend_schema_view(
    post=extend_schema(summary='Add a photo to your pet , at most 10' , request={'multipart/form-data': PetPhotoSerializer}),
)
class AddPetPhotoView(generics.CreateAPIView):
    serializer_class = PetPhotoSerializer

    @transaction.atomic
    def perform_create(self , serializer):
        # the pet is locked , so uploading many photos at the same time can't pass the limit
        pet = get_object_or_404(Pet.objects.select_for_update(no_key=True) , pk=self.kwargs['pk'])
        if pet.owner_id != self.request.user.pk:
            self.permission_denied(self.request)
        if pet.photos.count() >= PetPhoto.LIMIT:
            raise serializers.ValidationError({'image': [f"a pet can't have more than {PetPhoto.LIMIT} photos"]})

        serializer.save(pet=pet)


@extend_schema_view(
    delete=extend_schema(summary='Delete a photo of your pet' , responses={204: None}),
)
class DeletePetPhotoView(generics.DestroyAPIView):
    def get_queryset(self):
        # only the photos of your own pets
        return PetPhoto.objects.filter(pet=self.kwargs['pet_id'] , pet__owner=self.request.user)


# only the owner can change the care sheet , and a sitter can see it after accepting to take the pet
@extend_schema_view(
    get=extend_schema(summary='Get the private care sheet of your pet , or of a pet you accepted to sit'),
    put=extend_schema(summary='Edit the care sheet of your pet'),
    patch=extend_schema(summary='Edit some fields of the care sheet'),
)
class CareSheetView(generics.RetrieveUpdateAPIView):
    serializer_class = CareSheetSerializer

    def get_object(self):
        pet = get_object_or_404(Pet , pk=self.kwargs['pk'])
        if pet.owner_id != self.request.user.pk:
            reading = self.request.method in permissions.SAFE_METHODS
            if not (reading and SittingRequest.can_see_care_sheet(self.request.user , pet)):
                self.permission_denied(self.request)

        # it starts empty until the owner fills it
        sheet , _ = CareSheet.objects.get_or_create(pet=pet)
        return sheet
