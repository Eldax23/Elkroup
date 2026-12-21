from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics , status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.users.models import User
from .models import SitterProfile
from .serializers import SitterProfileSerializer


# create , see , edit or delete your own sitter profile
class MySitterProfileView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SitterProfileSerializer

    def get_object(self):
        return get_object_or_404(SitterProfile.objects.with_details() , user=self.request.user)

    # creates the profile the first time , and updates it after that
    @transaction.atomic
    def put(self , request , *args , **kwargs):
        # duplicate requests from the same user wait for each other
        User.lock(request.user)
        profile = SitterProfile.objects.filter(user=request.user).first()
        if profile is None and not request.user.email_verified:
            raise PermissionDenied('verify your email before becoming a sitter')

        serializer = self.get_serializer(profile , data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(user=request.user)
        return Response(serializer.data , status=status.HTTP_200_OK if profile else status.HTTP_201_CREATED)


# the sitter profile of a specific user , even if he isn't available now
class UserSitterProfileView(generics.RetrieveAPIView):
    serializer_class = SitterProfileSerializer

    def get_object(self):
        return get_object_or_404(SitterProfile.objects.with_details() , user__username=self.kwargs['username'])
