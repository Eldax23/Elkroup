from django.db import IntegrityError , transaction
from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from config.images import clean_photo
from .models import User



# two requests can pass the validation with the same username or email at the same time
# the database only accepts one of them , so validate the other one again to get the normal error
class UniqueUserMixin:
    def save(self , **kwargs):
        try:
            with transaction.atomic():
                return super().save(**kwargs)
        except IntegrityError:
            self.run_validation(self.initial_data)
            raise


class RegisterSerializer(UniqueUserMixin , serializers.ModelSerializer):
    password = serializers.CharField(write_only=True , validators = [validate_password])
    class Meta:
        model = User
        fields = ('username' , 'email' , 'password')

    def create(self, validated_data):
        # here we must hash the password
        return User.objects.create_user(**validated_data)

    

class UpdateProfileSerializer(UniqueUserMixin , serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('username' , 'bio' , 'profile_pic')

    def validate_profile_pic(self , image):
        return clean_photo(image) if image else image


# public info of a user (what other users can see)
class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id' , 'username' , 'bio' , 'profile_pic'
                  , 'created_at')


# user info with the follow details , these are calculated in the query (check with_follow_info in models.py)
class ProfileSerializer(UserSerializer):
    followers_count = serializers.ReadOnlyField()
    following_count = serializers.ReadOnlyField()
    # determines if the current user follows this user or not
    is_following = serializers.ReadOnlyField()

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ('followers_count' , 'following_count' , 'is_following')


# info of the currently logged in user , he is the only one who can see his email
class MyProfileSerializer(UserSerializer):
    followers_count = serializers.IntegerField(source='followers.count' , read_only=True)
    following_count = serializers.IntegerField(source='following.count' , read_only=True)

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ('email' , 'followers_count' , 'following_count')
        