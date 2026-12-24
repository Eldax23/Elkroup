from django.db import models

# Create your models here.
from django.contrib.auth.models import AbstractUser , UserManager as DefaultUserManager
from django.db.models.functions import Coalesce

from config.files import delete_unused_files


# counts the rows of a model that point to the current object through the given field
# each count is a separate subquery , so they don't multiply each other
def count_rows(model , field):
    rows = model.objects.filter(**{field: models.OuterRef('pk')}).order_by().values(field)
    count = rows.annotate(total=models.Count('pk')).values('total')
    return Coalesce(models.Subquery(count) , 0)


class UserManager(DefaultUserManager):
    use_in_migrations = False

    # used for logging in , so it works however the user types his email
    def get_by_natural_key(self , email):
        return super().get_by_natural_key(email.lower())


class User(AbstractUser):
    email = models.EmailField(unique=True)
    # set after the user opens the link that was sent to his email
    email_verified = models.BooleanField(default=False)
    bio = models.TextField(blank=True)
    profile_pic = models.ImageField(upload_to='profiles/' , blank=True  , null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD =  'email'
    REQUIRED_FIELDS = ['username']

    objects = UserManager()

    def save(self , *args , **kwargs):
        # Ali@gmail.com and ali@gmail.com are the same inbox , so they can't be two accounts
        self.email = self.email.lower()
        super().save(*args , **kwargs)

    # an admin can turn off logging in with a password , so a reset shouldn't turn it back on
    @property
    def can_reset_password(self):
        return self.is_active and self.has_usable_password()

    # adds the follow info of each user , from the point of view of the current user
    @classmethod
    def with_follow_info(cls , current_user):
        my_follows = Follow.objects.filter(follower=current_user , following=models.OuterRef('pk'))
        return cls.objects.annotate(
            followers_count=count_rows(Follow , 'following'),
            following_count=count_rows(Follow , 'follower'),
            is_following=models.Exists(my_follows)
        )

    # makes other requests that lock any of these users wait until the current transaction ends
    # always locked in the same order , so two requests can't wait for each other forever
    @classmethod
    def lock(cls , *users):
        rows = cls.objects.select_for_update(no_key=True).filter(pk__in=[user.pk for user in users])
        list(rows.order_by('pk').values_list('pk'))


delete_unused_files(User , 'profile_pic')

# each User uploads -> many posts (one to many)



# follow table has 2 columns
# 1- the follower which is a user (linked to the user table)
# 2- the following which is also a user (linked to the user table)

class Follow(models.Model):
    follower = models.ForeignKey(User , on_delete=models.CASCADE , related_name="following")
    following = models.ForeignKey(User , on_delete=models.CASCADE , related_name="followers")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # a user can only follow another user once
        constraints = [
            models.UniqueConstraint(fields=['follower' , 'following'] , name='unique_follow')
        ]

    def __str__(self):
        return f"{self.follower.username} follows {self.following.username}"


