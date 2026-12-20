from django.shortcuts import get_object_or_404
from rest_framework import generics , permissions

from apps.users.models import User
from .models import Pet
from .permissions import IsOwnerOrReadOnly
from .serializers import PetSerializer


# list your own pets , or add a new one
class MyPetsView(generics.ListCreateAPIView):
    serializer_class = PetSerializer

    def get_queryset(self):
        return Pet.objects.filter(owner=self.request.user).with_details().order_by('created_at' , 'id')

    def perform_create(self , serializer):
        serializer.save(owner=self.request.user)


# the pets of a specific user based on his username
class UserPetsView(generics.ListAPIView):
    serializer_class = PetSerializer

    def get_queryset(self):
        user = get_object_or_404(User , username=self.kwargs['username'])
        return Pet.objects.filter(owner=user).with_details().order_by('created_at' , 'id')


class PetDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Pet.objects.with_details()
    serializer_class = PetSerializer
    permission_classes = [permissions.IsAuthenticated , IsOwnerOrReadOnly]
