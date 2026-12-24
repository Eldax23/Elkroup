from drf_spectacular.utils import OpenApiParameter , extend_schema , extend_schema_view , inline_serializer
from rest_framework import generics , serializers , status , permissions
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenBlacklistSerializer
from rest_framework_simplejwt.views import TokenObtainPairView , TokenRefreshView
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.response import Response
from rest_framework.decorators import api_view , authentication_classes , permission_classes , throttle_classes
from django.db import transaction
from django.shortcuts import get_object_or_404
# Create your views here.


from .models import User , Follow

from .emails import send_password_reset_email , send_verification_email
from .serializers import DetailSerializer , PasswordResetConfirmSerializer , PasswordResetSerializer , RefreshSerializer , RegisteredSerializer , VerifyEmailSerializer , RegisterSerializer , UpdateProfileSerializer , MyProfileSerializer , ProfileSerializer
from .throttles import (
    AccountLoginThrottle , EmailResetThrottle , ResendVerificationThrottle , SenderAccountLoginThrottle
    , SenderEmailResetThrottle , SenderLoginThrottle , SenderResetThrottle
)








# this serializer is only for registering users to the system
@extend_schema_view(
    post=extend_schema(summary='Create an account' , responses={201: RegisteredSerializer}),
)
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


@extend_schema_view(
    post=extend_schema(summary='Login and get the access and refresh tokens , at most 10 failed attempts an hour'),
)
class LoginView(TokenObtainPairView):
    throttle_classes = [SenderAccountLoginThrottle , SenderLoginThrottle , AccountLoginThrottle]
    throttles = ()

    def get_throttles(self):
        # kept to give back the attempts that shouldn't be counted
        self.throttles = super().get_throttles()
        return self.throttles

    def give_back(self):
        for throttle in self.throttles:
            throttle.give_back()

    def post(self , request , *args , **kwargs):
        response = super().post(request , *args , **kwargs)
        self.give_back()
        return response

    def handle_exception(self , exc):
        # only wrong passwords are counted
        # the blocked attempts aren't , otherwise one sender could use up the limit of the whole account
        if not isinstance(exc , AuthenticationFailed):
            self.give_back()
        return super().handle_exception(exc)


@extend_schema_view(
    post=extend_schema(summary='Get a new access token with your refresh token'),
)
class RefreshTokenView(TokenRefreshView):
    serializer_class = RefreshSerializer


@extend_schema(summary='Send a new verification link to your email , at most 3 times an hour' , request=None , responses=DetailSerializer)
@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
@throttle_classes([ResendVerificationThrottle])
def resend_verification_email(request):
    if request.user.email_verified:
        return Response({'detail': 'your email is already verified'} , status=status.HTTP_400_BAD_REQUEST)

    send_verification_email(request.user)
    return Response({'detail': 'a new link was sent to your email'})


# opened from the link in the email , so it doesn't need a token
@extend_schema(
    summary='Verify your email with the uid and token from the link',
    request=VerifyEmailSerializer,
    responses=inline_serializer('EmailVerified' , {'email_verified': serializers.BooleanField()}),
)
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


# for users who forgot their password , so it doesn't need a token
@extend_schema(
    summary='Send a link to choose a new password , at most 3 times an hour for each email',
    request=PasswordResetSerializer,
    responses=DetailSerializer,
)
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
@throttle_classes([SenderEmailResetThrottle , SenderResetThrottle])
def password_reset(request):
    serializer = PasswordResetSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = User.objects.filter(email=serializer.validated_data['email']).first()
    if user and user.can_reset_password and EmailResetThrottle().allow_request(request , None):
        send_password_reset_email(user)
    # the same answer if nothing was sent
    return Response({'detail': 'if this email has an account , a link was sent to it'})


@extend_schema(
    summary='Choose a new password with the uid and token from the link',
    request=PasswordResetConfirmSerializer,
    responses=DetailSerializer,
)
@api_view(['POST'])
@authentication_classes([])
@permission_classes([permissions.AllowAny])
def password_reset_confirm(request):
    serializer = PasswordResetConfirmSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.validated_data['user']
    # the old tokens stop working by themselves (check CHECK_REVOKE_TOKEN in settings.py)
    user.set_password(serializer.validated_data['password'])
    # the link was opened from the inbox , so the email is verified too
    user.email_verified = True
    user.save(update_fields=['password' , 'email_verified'])
    return Response({'detail': 'your password was changed , login with the new one'})


@extend_schema(
    summary='Logout by blocking your refresh token',
    request=TokenBlacklistSerializer,
    responses=inline_serializer('LoggedOut' , {'message': serializers.CharField()}),
)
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

@extend_schema_view(
    get=extend_schema(summary='Get your own profile'),
    put=extend_schema(summary='Update your profile' , request={'multipart/form-data': UpdateProfileSerializer}),
    patch=extend_schema(summary='Update some fields of your profile' , request={'multipart/form-data': UpdateProfileSerializer}),
)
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
@extend_schema_view(
    get=extend_schema(
        summary='Search for users by username , the first 20 matches',
        parameters=[OpenApiParameter('search' , str)],
    ),
)
class UserSearchView(generics.ListAPIView):
    serializer_class = ProfileSerializer

    def get_queryset(self):
        search = self.request.query_params.get('search' , '').strip()
        users = User.with_follow_info(self.request.user)
        if not search:
            return users.none()

        # only the first 20 matches are returned
        return users.filter(username__icontains=search).order_by('username')[:20]


@extend_schema_view(
    get=extend_schema(summary='Get the profile of a user'),
)
class UserProfileView(generics.RetrieveAPIView):
    serializer_class = ProfileSerializer
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = 'username'

    def get_queryset(self):
        return User.with_follow_info(self.request.user)



@extend_schema(
    summary='Follow or unfollow a user',
    request=None,
    responses=inline_serializer('Following' , {'following': serializers.BooleanField()}),
)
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
@extend_schema(summary='List the followers of a user' , responses=ProfileSerializer(many=True))
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def followers_list(request , username):
    user = get_object_or_404(User , username=username)
    # go to the follow table and fetch all the people that are following this user
    followers = User.with_follow_info(request.user).filter(pk__in=user.followers.values('follower'))
    serializer = ProfileSerializer(followers , many=True, context={'request':request})
    return Response(serializer.data)


@extend_schema(summary='List who a user is following' , responses=ProfileSerializer(many=True))
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def following_list(request , username):
    user = get_object_or_404(User , username=username)
    following = User.with_follow_info(request.user).filter(pk__in=user.following.values('following'))
    serializer = ProfileSerializer(following,many=True, context={'request':request})
    return Response(serializer.data)
