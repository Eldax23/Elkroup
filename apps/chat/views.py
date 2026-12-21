from django.shortcuts import get_object_or_404

from drf_spectacular.utils import extend_schema , extend_schema_view
from rest_framework import generics , status , permissions
from rest_framework.decorators import api_view , permission_classes
from rest_framework.response import Response
from .serializers import RoomSerializer , MessageSerializer , CreateDMSerializer , CreateGroupSerializer
from .models import Room
from .pagination import MessagePagination
from apps.users.models import User
# Create your views here.


# list all available rooms
@extend_schema_view(
    get=extend_schema(summary='List your chats with their last message'),
)
class RoomListView(generics.ListAPIView):
    serializer_class = RoomSerializer

    def get_queryset(self):
        # only list the rooms that the current user is a member of
        return Room.for_user(self.request.user)


@extend_schema_view(
    get=extend_schema(summary='Get one of your chats'),
)
class RoomDetailView(generics.RetrieveAPIView):
    serializer_class = RoomSerializer

    def get_queryset(self):
        # only get the room which the user who issued the request are part of
        return Room.for_user(self.request.user)
    

@extend_schema_view(
    get=extend_schema(summary='List the messages of a chat , newest first'),
)
class MessageHistoryView(generics.ListAPIView):
    serializer_class = MessageSerializer
    # newest messages come first
    pagination_class = MessagePagination

    def get_queryset(self):
        # fetching the room in which its id got sent in the url  , and the user is also a member of
        room = get_object_or_404(Room , pk=self.kwargs['room_id'] , members=self.request.user)
        # get all the messages of that room and fetch the sender aswell
        return room.messages.select_related('sender').all()
    

@extend_schema(
    summary='Start a dm with a user , or get the one that already exists',
    request=CreateDMSerializer,
    responses={200: RoomSerializer , 201: RoomSerializer},
)
@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def create_dm(request):
    # start or retrieve a dm between the user who sent this request and another user
    serializer = CreateDMSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    # the other user 
    target = get_object_or_404(User , username=serializer.validated_data['username'])

    # then the user tried to create a dm with himself
    if request.user == target:
        return Response({'detail': 'you cannot dm yourself'} , status=400)
    
    room , created = Room.get_or_create_dm(request.user , target)

    # fetch it again with its members and last message
    room = Room.for_user(request.user).get(pk=room.pk)

    return Response(
        RoomSerializer(room , context={'request':request}).data,
        status=201 if created else 200
    )


@extend_schema(summary='Create a group chat' , request=CreateGroupSerializer , responses={201: RoomSerializer})
@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def create_group(request):
    # validate the group name and get the members from their usernames
    serializer = CreateGroupSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    name = serializer.validated_data['name']
    users = serializer.validated_data['members']

    # create a room for them
    room = Room.objects.create(name=name , is_dm=False , created_by=request.user)

    room.members.add(request.user , *users)

    room = Room.for_user(request.user).get(pk=room.pk)

    return Response(RoomSerializer(room , context={'request':request}).data , status=status.HTTP_201_CREATED)

