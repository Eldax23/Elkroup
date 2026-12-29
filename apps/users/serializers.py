from django.contrib.auth.hashers import check_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers
from rest_framework.validators import UniqueValidator
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from django.contrib.auth.password_validation import validate_password
from config.images import clean_photo
from config.serializers import ValidateAgainMixin
from .emails import email_verification_token
from .models import User



# changed to lowercase before checking if it's already used
class LowercaseEmailField(serializers.EmailField):
    def to_internal_value(self , data):
        return super().to_internal_value(data).lower()


class RegisterSerializer(ValidateAgainMixin , serializers.ModelSerializer):
    email = LowercaseEmailField(max_length=254 , validators=[UniqueValidator(User.objects.all())])
    password = serializers.CharField(write_only=True , validators = [validate_password])
    class Meta:
        model = User
        fields = ('username' , 'email' , 'password')

    def create(self, validated_data):
        # here we must hash the password
        return User.objects.create_user(**validated_data)

    

# the same checks as any other endpoint , so a refresh token stops working after the password changes
class RefreshSerializer(TokenRefreshSerializer):
    def validate(self , data):
        JWTAuthentication().get_user(self.token_class(data['refresh']))
        return super().validate(data)


# the base of the links that are sent by email
class EmailLinkSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    token_generator = None

    def validate(self , data):
        try:
            pk = urlsafe_base64_decode(data['uid']).decode()
            user = User.objects.get(pk=int(pk))
        except (ValueError , OverflowError , User.DoesNotExist):
            user = None

        # the same error for everything , so it doesn't tell which users exist
        if user is None or not self.token_generator.check_token(user , data['token']):
            raise serializers.ValidationError('the link is invalid or expired')

        data['user'] = user
        return data


class VerifyEmailSerializer(EmailLinkSerializer):
    token_generator = email_verification_token


class PasswordResetSerializer(serializers.Serializer):
    email = LowercaseEmailField(max_length=254)


class PasswordResetConfirmSerializer(EmailLinkSerializer):
    token_generator = default_token_generator
    password = serializers.CharField(write_only=True , max_length=128)

    def validate(self , data):
        data = super().validate(data)
        if not data['user'].can_reset_password:
            raise serializers.ValidationError('the link is invalid or expired')
        try:
            # it can't be similar to the username or the email
            validate_password(data['password'] , data['user'])
        except DjangoValidationError as error:
            raise serializers.ValidationError({'password': error.messages})
        # maybe he is changing it because someone else knows it
        # user.check_password can save the password again , which would stop the link from working
        if check_password(data['password'] , data['user'].password):
            raise serializers.ValidationError({'password': ['this is already your password , choose a different one']})
        return data


class UpdateProfileSerializer(ValidateAgainMixin , serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('username' , 'bio' , 'profile_pic')

    def validate_profile_pic(self , image):
        return clean_photo(image) if image else image

    def update(self , user , validated_data):
        for field , value in validated_data.items():
            setattr(user , field , value)
        # only save what was edited , so it doesn't undo a change from another request (like verifying the email)
        user.save(update_fields=list(validated_data))
        return user


# public info of a user (what other users can see)
class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id' , 'username' , 'bio' , 'profile_pic'
                  , 'email_verified' , 'created_at')
        # it shows that the user owns a real email , without showing the email itself
        read_only_fields = ('email_verified' ,)


# user info with the follow details , these are calculated in the query (check with_follow_info in models.py)
class ProfileSerializer(UserSerializer):
    followers_count = serializers.IntegerField(read_only=True)
    following_count = serializers.IntegerField(read_only=True)
    # determines if the current user follows this user or not
    is_following = serializers.BooleanField(read_only=True)

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ('followers_count' , 'following_count' , 'is_following')


# info of the currently logged in user , he is the only one who can see his email
class MyProfileSerializer(UserSerializer):
    followers_count = serializers.IntegerField(source='followers.count' , read_only=True)
    following_count = serializers.IntegerField(source='following.count' , read_only=True)

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ('email' , 'followers_count' , 'following_count')


# the responses below are only described for the api docs
class TokensSerializer(serializers.Serializer):
    refresh = serializers.CharField()
    access = serializers.CharField()


class RegisteredSerializer(serializers.Serializer):
    user = MyProfileSerializer()
    tokens = TokensSerializer()


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()
