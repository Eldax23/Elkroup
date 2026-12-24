import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models.signals import post_delete , post_save , pre_save
from django.dispatch import receiver

from apps.users.models import User

logger = logging.getLogger(__name__)


# every connection of this user is in this group , whatever the room is
def user_group(user_id):
    return f'user__{user_id}'


# the token is only checked when the chat is opened , so the open chats have to be closed
def close_chats(user_id):
    def send():
        try:
            async_to_sync(get_channel_layer().group_send)(user_group(user_id) , {'type': 'logged_out'})
        except Exception:
            # the change itself is already saved , so it shouldn't fail because redis is down
            logger.exception('could not close the chats of user %s' , user_id)

    transaction.on_commit(send)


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
        close_chats(instance.pk)


@receiver(post_delete , sender=User)
def close_after_delete(instance , **kwargs):
    close_chats(instance.pk)
