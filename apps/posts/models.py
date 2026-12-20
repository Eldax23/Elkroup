from django.db import models
from django.db.models.functions import Coalesce
from apps.pets.models import Pet
from apps.users.models import User
from config.files import delete_unused_files

# Create your models here.

# counts the likes or comments of a post in a separate subquery , so they don't multiply each other
def count_rows(model):
    rows = model.objects.filter(post=models.OuterRef('pk')).order_by().values('post')
    count = rows.annotate(total=models.Count('pk')).values('total')
    return Coalesce(models.Subquery(count) , 0)


class PostQuerySet(models.QuerySet):
    # fetch everything needed to show the posts to this user in a single query
    # (author , pet , likes count , comments count , whether he liked the post or not)
    def with_details(self , user):
        likes = Like.objects.filter(post=models.OuterRef('pk') , user=user)
        return self.select_related('author' , 'pet').annotate(
            likes_count=count_rows(Like),
            comments_count=count_rows(Comment),
            is_liked=models.Exists(likes)
        )


class Post(models.Model):
    author = models.ForeignKey(User , on_delete=models.CASCADE)
    content = models.TextField()
    image = models.ImageField(upload_to='posts_pics/' , blank=True)
    # the pet that this post is about , the post stays if the pet gets deleted
    pet = models.ForeignKey(Pet , on_delete=models.SET_NULL , null=True , blank=True , related_name='posts')
    created_at = models.DateTimeField(auto_now_add=True)

    objects = PostQuerySet.as_manager()

    def __str__(self):
        return f"author: {self.author} posted {self.content}"


delete_unused_files(Post , 'image')



# user -> likes (one to many)
# for each like there is: somebody who liked the post (USER)
# and the post itself (POST)
class Like(models.Model):
    user = models.ForeignKey(User , on_delete=models.CASCADE , related_name='likes')
    post = models.ForeignKey(Post , on_delete=models.CASCADE , related_name='likes')

    class Meta:
        # a user can only like a post once
        constraints = [
            models.UniqueConstraint(fields=['user' , 'post'] , name='unique_like')
        ]

    def __str__(self):
        return f"{self.user.username} liked {self.post.pk}"

# user -> many comments (one to many)
# same thing for comment but there is the comment content itself
# and the date it was created
class Comment(models.Model):
    content = models.TextField()
    author = models.ForeignKey(User , on_delete=models.CASCADE , related_name='comments')
    post = models.ForeignKey(Post , on_delete=models.CASCADE , related_name='comments')
    created_at = models.DateTimeField(auto_now_add=True)

    # the parent denotes the top-level comment (if parent = Null) then its a top-level comment.
    parent = models.ForeignKey('self' , null=True , blank=True , on_delete=models.CASCADE
                               , related_name='replies')

    def __str__(self):
        return f"{self.author.username} commented on post {self.post_id}"

