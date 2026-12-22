from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from .models import Post , Comment
from apps.pets.models import Pet
from apps.users.serializers import UserSerializer
from config.images import clean_photo
from config.serializers import ValidateAgainMixin

# the basic info of the pet that a post is about
class PostPetSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pet
        fields = ('id' , 'name' , 'species')


# used for both creating and updating posts
class WritePostMixin(ValidateAgainMixin , serializers.Serializer):
    pet_id = serializers.PrimaryKeyRelatedField(source='pet' , queryset=Pet.objects.all()
                                                , write_only=True , required=False , allow_null=True)

    def validate_pet_id(self , pet):
        # the pet could have a new owner now , but its old posts can still be edited
        if pet is None or (self.instance and self.instance.pet_id == pet.pk):
            return pet

        if pet.owner_id != self.context['request'].user.pk:
            raise serializers.ValidationError('you can only post about your own pets')

        return pet

    def validate_image(self , image):
        return clean_photo(image) if image else image


# main post serializer responsible for showing/updating posts
class PostSerializer(WritePostMixin , serializers.ModelSerializer):
    # we already have author_id but we need author object 
    author = UserSerializer(read_only=True)
    # null if the post isn't about a pet
    pet = PostPetSerializer(read_only=True , allow_null=True)
    # these are calculated in the query itself (check with_details in models.py)
    likes_count = serializers.IntegerField(read_only=True)
    comments_count = serializers.IntegerField(read_only=True)

    # determines if current user liked this post or not
    is_liked = serializers.BooleanField(read_only=True)

    # determine if the current user is the owner of the post or not
    is_owner = serializers.SerializerMethodField()


    def get_is_owner(self , obj) -> bool:
        request = self.context.get('request')
        return request.user == obj.author


    class Meta:
        model = Post
        fields = ('id','author','content','image','pet','pet_id','likes_count','comments_count' , 'is_liked' , 'is_owner' , 'created_at')
        read_only_fields = ('id','author','created_at')



# post serializer for creating new posts
class CreatePostSerializer(WritePostMixin , serializers.ModelSerializer):
    class Meta:
        model = Post
        fields = ('id' , 'content' , 'image' , 'pet_id')


class CommentSerializer(serializers.ModelSerializer):
    author = UserSerializer(read_only=True)
    replies = serializers.SerializerMethodField()
    class Meta:
        model = Comment
        fields = ('id',  'author' , 'content' , 'replies' , 'parent' , 'created_at')
        read_only_fields = ('id' , 'author' , 'created_at')

    def validate_parent(self , parent):
        # a comment can't be moved under another comment after creating it
        if self.instance is not None:
            return self.instance.parent

        if parent is None:
            return None

        if parent.post_id != self.context['view'].kwargs['pk']:
            raise serializers.ValidationError('the parent comment belongs to another post')

        # replies are only one level deep , so replying to a reply goes under the same top-level comment
        return parent.parent or parent

    # the api docs can't guess that the replies are comments too
    @extend_schema_field({'type': 'array' , 'items': {'$ref': '#/components/schemas/Comment'}})
    def get_replies(self , obj):
        # only get replies for top-level comments
        if obj.parent_id is None:
            return CommentSerializer(obj.replies.all() , many=True , context=self.context).data
        
        return []




