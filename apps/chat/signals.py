from django.db.models.signals import post_delete , post_save , pre_save
from django.dispatch import receiver

from apps.users.models import User
from config.live import send_live , user_group


# the token is only checked when a websocket is opened , so the open ones have to be closed
def close_connections(user_id):
    send_live(user_group(user_id) , {'type': 'logged_out'})


@receiver(pre_save , sender=User)
def remember_old_login(instance , update_fields , **kwargs):
    instance._old_login = None
    if instance.pk and (update_fields is None or {'is_active' , 'password'} & set(update_fields)):
        instance._old_login = User.objects.filter(pk=instance.pk).values_list('is_active' , 'password').first()


# when the user gets banned , or his password changes
@receiver(post_save , sender=User)
def close_after_save(instance , **kwargs):
    if instance._old_login is None:
        return
    was_active , old_password = instance._old_login
    if (was_active and not instance.is_active) or old_password != instance.password:
        close_connections(instance.pk)


@receiver(post_delete , sender=User)
def close_after_delete(instance , **kwargs):
    close_connections(instance.pk)
