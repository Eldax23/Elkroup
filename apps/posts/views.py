from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema , extend_schema_view , inline_serializer
from rest_framework import generics , serializers , status , permissions
from rest_framework.response import Response
from rest_framework.decorators import api_view , permission_classes
from .serializers import PostSerializer , CreatePostSerializer , CommentSerializer
from .models import Post , Like , Comment


from apps.pets.models import Pet
from apps.users.models import User
from .permissions import IsOwner
from .pagination import FeedPagination

# Create your views here.

# --------------------------- Feed -----------------------------------


# Feedview (get the posts of the people you're currently following)
@extend_schema_view(
    get=extend_schema(summary='List the posts of the users you follow'),
)
class FeedView(generics.ListAPIView):
    serializer_class = PostSerializer
    pagination_class = FeedPagination
    def get_queryset(self):
        # get the currently logged in user
        user = self.request.user

        # get the posts of the people that our user follows
        return Post.objects.filter(author__followers__follower=user).with_details(user)


# DiscoverView (get all posts whether u follow them or not)
@extend_schema_view(
    get=extend_schema(summary='List the posts of everyone'),
)
class DiscoverView(generics.ListAPIView):
    serializer_class = PostSerializer
    pagination_class = FeedPagination
    def get_queryset(self):
        return Post.objects.with_details(self.request.user)



# --------------------------- POSTS -----------------------------------

@extend_schema_view(
    get=extend_schema(summary='List all the posts'),
    post=extend_schema(
        summary='Create a post , with an optional image and one of your pets',
        request={'multipart/form-data': CreatePostSerializer},
        responses={201: PostSerializer},
    ),
)
class PostListCreateAPIView(generics.ListCreateAPIView):
    pagination_class = FeedPagination
    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CreatePostSerializer
        
        return PostSerializer
   
    def get_queryset(self):
        return Post.objects.with_details(self.request.user)
    
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # adding 'author' since its not included in the CreatePostSerializer
        # and setting it to the current user
        post = serializer.save(author=self.request.user)
        # fetch it again with the likes , comments count
        post = Post.objects.with_details(request.user).get(pk=post.pk)
        return Response(PostSerializer(post , context={'request': request}).data , status.HTTP_201_CREATED)
    
    def perform_create(self, serializer):
        serializer.save(author=self.request.user)



# allows the currently logged in user to delete , edit his own post
@extend_schema_view(
    get=extend_schema(summary='Get a post'),
    put=extend_schema(summary='Edit your post' , request={'multipart/form-data': PostSerializer}),
    patch=extend_schema(summary='Edit some fields of your post' , request={'multipart/form-data': PostSerializer}),
    delete=extend_schema(summary='Delete your post'),
)
class PostDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PostSerializer
    def get_queryset(self):
        return Post.objects.with_details(self.request.user)

    def get_permissions(self):
        if self.request.method in ('PUT' , 'PATCH' , 'DELETE'):
            return [permissions.IsAuthenticated() , IsOwner()]

        return [permissions.IsAuthenticated()]


# get the posts of a specific user based on his username
@extend_schema_view(
    get=extend_schema(summary='List the posts of a user'),
)
class UserPostsView(generics.ListAPIView):
    serializer_class = PostSerializer
    pagination_class = FeedPagination
    def get_queryset(self):
        user = get_object_or_404(User , username=self.kwargs['username'])
        return Post.objects.filter(author=user).with_details(self.request.user)
    


# all the posts about a specific pet
@extend_schema_view(
    get=extend_schema(summary='List the posts about a pet'),
)
class PetPostsView(generics.ListAPIView):
    serializer_class = PostSerializer
    pagination_class = FeedPagination
    def get_queryset(self):
        pet = get_object_or_404(Pet , pk=self.kwargs['pk'])
        return Post.objects.filter(pet=pet).with_details(self.request.user)




# --------------------------- LIKES/COMMENTS -----------------------------------

@extend_schema(
    summary='Like or unlike a post',
    request=None,
    responses=inline_serializer('Liked' , {'liked': serializers.BooleanField() , 'likes_count': serializers.IntegerField()}),
)
@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
@transaction.atomic
def like_toggle(request , pk):
    post = get_object_or_404(Post , pk=pk)

    # duplicate requests from the same user wait for each other
    User.lock(request.user)

    # check if there is an instance of the user liking this post
    like = Like.objects.filter(user=request.user , post=post).first()

    # meaning he already liked this post and wants to remove it
    if like:
        like.delete()
        return Response({"liked": False , "likes_count": post.likes.count()} , status=status.HTTP_200_OK)
    
    # he didn't like this post and wants to like
    Like.objects.create(user=request.user , post=post)
    return Response({"liked": True , "likes_count": post.likes.count()} , status=status.HTTP_200_OK)



# this view is responsible for creating comments
# get the comments on a specific post
@extend_schema_view(
    get=extend_schema(summary='List the comments of a post with their replies'),
    post=extend_schema(summary='Comment on a post , or reply to a comment with its id as the parent'),
)
class CommentListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = CommentSerializer
    def get_queryset(self):
        # replies are fetched with their authors to avoid a query for each comment
        replies = Comment.objects.select_related('author').order_by('created_at')
        return Comment.objects.filter(post_id=self.kwargs['pk'] , parent=None).select_related('author').prefetch_related(
            Prefetch('replies' , queryset=replies)
        ).order_by('created_at')
    
    def perform_create(self, serializer):
        # just checking if the post actually exists before creating a comment
        post = get_object_or_404(Post , pk=self.kwargs['pk'])
        serializer.save(author=self.request.user , post=post)
        


# this view is responsible for viewing/editing/removing specific comments based on pk
@extend_schema_view(
    get=extend_schema(summary='Get a comment'),
    put=extend_schema(summary='Edit your comment'),
    patch=extend_schema(summary='Edit some fields of your comment'),
    delete=extend_schema(summary='Delete your comment'),
)
class CommentDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Comment.objects.all()
    serializer_class = CommentSerializer

    def get_permissions(self):
        if self.request.method in ('PUT' , 'PATCH' , 'DELETE'):
            return [permissions.IsAuthenticated() , IsOwner()]
        
        return [permissions.IsAuthenticated()]
