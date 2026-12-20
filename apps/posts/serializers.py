from rest_framework import serializers
from .models import Post , Comment
from apps.users.serializers import UserSerializer
from config.images import clean_photo

# used for both creating and updating posts
class PostImageMixin:
    def validate_image(self , image):
        return clean_photo(image) if image else image


# main post serializer responsible for showing/updating posts
class PostSerializer(PostImageMixin , serializers.ModelSerializer):
    # we already have author_id but we need author object 
    author = UserSerializer(read_only=True)
    # these are calculated in the query itself (check with_details in models.py)
    likes_count = serializers.ReadOnlyField()
    comments_count = serializers.ReadOnlyField()

    # determines if current user liked this post or not
    is_liked = serializers.ReadOnlyField()

    # determine if the current user is the owner of the post or not
    is_owner = serializers.SerializerMethodField()


    def get_is_owner(self , obj):
        request = self.context.get('request')
        return request.user == obj.author


    class Meta:
        model = Post
        fields = ('id','author','content','image','likes_count','comments_count' , 'is_liked' , 'is_owner' , 'created_at')
        read_only_fields = ('id','author','created_at')



# post serializer for creating new posts
class CreatePostSerializer(PostImageMixin , serializers.ModelSerializer):
    class Meta:
        model = Post
        fields = ('id' , 'content' , 'image')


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

    def get_replies(self , obj):
        # only get replies for top-level comments
        if obj.parent_id is None:
            return CommentSerializer(obj.replies.all() , many=True , context=self.context).data
        
        return []




