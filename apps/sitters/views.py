from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema , extend_schema_view
from rest_framework import generics , status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import JSONParser
from rest_framework.response import Response

from apps.users.models import User
from .models import SitterProfile
from .pagination import SitterPagination
from .serializers import SitterFilterSerializer , SitterProfileSerializer


# list the available sitters , ex: /sitters/?governorate=cairo&species=cat&max_price=200
@extend_schema_view(
    get=extend_schema(summary='List the available sitters , newest first' , parameters=[SitterFilterSerializer]),
)
class SitterListView(generics.ListAPIView):
    serializer_class = SitterProfileSerializer
    pagination_class = SitterPagination

    def get_queryset(self):
        filters = SitterFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        # you can't be your own sitter
        sitters = SitterProfile.objects.listed().exclude(user=self.request.user).with_details()

        if 'governorate' in filters.validated_data:
            sitters = sitters.filter(governorate=filters.validated_data['governorate'])
        if 'species' in filters.validated_data:
            sitters = sitters.filter(accepts__contains=[filters.validated_data['species']])
        if 'max_price' in filters.validated_data:
            sitters = sitters.filter(nightly_price__lte=filters.validated_data['max_price'])

        return sitters


# create , see , edit or delete your own sitter profile
@extend_schema_view(
    get=extend_schema(summary='Get your own sitter profile'),
    put=extend_schema(
        summary='Become a sitter , or update your sitter profile',
        responses={200: SitterProfileSerializer , 201: SitterProfileSerializer},
    ),
    patch=extend_schema(summary='Edit some fields of your sitter profile'),
    delete=extend_schema(summary='Stop being a sitter'),
)
class MySitterProfileView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SitterProfileSerializer
    # a form can't tell the difference between false and a field that wasn't sent , so it would hide the sitter
    parser_classes = [JSONParser]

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

    # the profile is read after the lock , so an old copy of it can't undo another edit or bring back a deleted profile
    @transaction.atomic
    def patch(self , request , *args , **kwargs):
        User.lock(request.user)
        return super().patch(request , *args , **kwargs)

    @transaction.atomic
    def delete(self , request , *args , **kwargs):
        User.lock(request.user)
        return super().delete(request , *args , **kwargs)


# the sitter profile of a specific user , even if he isn't available now
@extend_schema_view(
    get=extend_schema(summary='Get the sitter profile of a user'),
)
class UserSitterProfileView(generics.RetrieveAPIView):
    serializer_class = SitterProfileSerializer

    def get_object(self):
        # a banned user can't be a sitter
        sitters = SitterProfile.objects.filter(user__is_active=True).with_details()
        return get_object_or_404(sitters , user__username=self.kwargs['username'])
