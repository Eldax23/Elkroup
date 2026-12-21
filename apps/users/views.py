from rest_framework import generics , status , permissions
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework.response import Response
from rest_framework.decorators import api_view , authentication_classes , permission_classes , throttle_classes
from rest_framework.throttling import UserRateThrottle
from django.db import transaction
from django.shortcuts import get_object_or_404
# Create your views here.


from .models import User , Follow

from .emails import send_verification_email
from .serializers import VerifyEmailSerializer , RegisterSerializer , UpdateProfileSerializer , MyProfileSerializer , ProfileSerializer








# this serializer is only for registering users to the system
class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    # a new user doesn't have a token yet , and an expired one is ignored
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        send_verification_email(user)
        # get the referesh token and access token for the current user
        refresh = RefreshToken.for_user(user)
        access = refresh.access_token
        return Response({
            # serialize the current user and return it in the response.
            'user': MyProfileSerializer(user , context={'request': request}).data,
            'tokens': {
                'refresh': f"{refresh}",
                'access': f"{access}"
            }
        } , status=status.HTTP_201_CREATED)


class ResendVerificationThrottle(UserRateThrottle):
    rate = '3/hour'


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
@throttle_classes([ResendVerificationThrottle])
def resend_verification_email(request):
    if request.user.email_verified:
        return Response({'detail': 'your email is already verified'} , status=status.HTTP_400_BAD_REQUEST)

    send_verification_email(request.user)
    return Response({'detail': 'a new link was sent to your email'})


# opened from the link in the email , so it doesn't need a token
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
def verify_email(request):
    serializer = VerifyEmailSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.validated_data['user']
    user.email_verified = True
    user.save(update_fields=['email_verified'])
    return Response({'email_verified': True})


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def logout_view(request):
    try:
        # obtain the token from the request
        refresh_token = request.data['refresh']

        # create a RefreshToken Object from it
        token = RefreshToken(refresh_token)

        # block the token 
        token.blacklist()
        return Response({"message": "Logged out successfully."} , status=status.HTTP_200_OK)
    except(KeyError , TokenError):
        return Response({'message': "Invalid Token"} , status=status.HTTP_400_BAD_REQUEST)







# later after registering the user u can update the profile
class UpdateProfileView(generics.UpdateAPIView):
    queryset = User.objects.all()
    serializer_class = UpdateProfileSerializer
    lookup_field = 'pk'



# this is when the user goes to his profile , he can either 
# 1- update his profile
# 2- just check his profile details 
# it depends on the request type

class MyProfileView(generics.RetrieveUpdateAPIView):
    def get_serializer_class(self):
        # we check the request type
        if self.request.method in ('PUT' , 'PATCH'):
            # if its an update request then we use the appropriate serializer
            return UpdateProfileSerializer
        
        # otherwise since its not an update request we just want the details
        return MyProfileSerializer
    

    # we override the get_object method to automatically detect the 
    # currently logged in user and get the instance which we will 
    # do all the work on


    def get_object(self):
        return self.request.user



# search for users by their username , ex: /users/?search=ali
class UserSearchView(generics.ListAPIView):
    serializer_class = ProfileSerializer

    def get_queryset(self):
        search = self.request.query_params.get('search' , '').strip()
        users = User.with_follow_info(self.request.user)
        if not search:
            return users.none()

        # only the first 20 matches are returned
        return users.filter(username__icontains=search).order_by('username')[:20]


class UserProfileView(generics.RetrieveAPIView):
    serializer_class = ProfileSerializer
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = 'username'

    def get_queryset(self):
        return User.with_follow_info(self.request.user)



@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
# this request is initiaited from the currently logged in user
# the username of the person to follow
# this is a toggle ,  meaning if he was already following he will unfollow and the opposite
@transaction.atomic
def follow_toggle(request , username):
    person_to_follow = get_object_or_404(User , username=username)
    
    # meaning he tried to follow himself
    if person_to_follow == request.user:
        return Response({"detail": "you can't follow yourself"} , status=status.HTTP_400_BAD_REQUEST)
    
    # duplicate requests from the same user wait for each other
    User.lock(request.user)

    # check if he is already following
    follow = Follow.objects.filter(follower=request.user ,
         following=person_to_follow).first()
    
    if follow:
        # if he is following , unfollow.
        follow.delete()
        return Response({'following': False})
    

    # otherwise he wants to follow the person   
    Follow.objects.create(follower=request.user , following=person_to_follow)
    return Response({'following': True})


# get list of followers of that user
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def followers_list(request , username):
    user = get_object_or_404(User , username=username)
    # go to the follow table and fetch all the people that are following this user
    followers = User.with_follow_info(request.user).filter(pk__in=user.followers.values('follower'))
    serializer = ProfileSerializer(followers , many=True, context={'request':request})
    return Response(serializer.data)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def following_list(request , username):
    user = get_object_or_404(User , username=username)
    following = User.with_follow_info(request.user).filter(pk__in=user.following.values('following'))
    serializer = ProfileSerializer(following,many=True, context={'request':request})
    return Response(serializer.data)
