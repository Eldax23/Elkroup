from django.db.models import Q
from django.db.models.signals import post_delete , pre_delete
from django.dispatch import receiver
from django.utils import timezone

from apps.users.models import User
from .models import SittingRequest


# the other person can't wait for somebody who isn't here anymore
@receiver(pre_delete , sender=User)
def cancel_active_requests(instance , **kwargs):
    # if a side already confirmed the return or reported a problem , it finishes normally
    active = SittingRequest.objects.active().exclude(status=SittingRequest.Status.DISPUTED).filter(
        owner_confirmed_return_at=None , sitter_confirmed_return_at=None
    )
    for side in SittingRequest.Side:
        active.filter(**{side.value: instance}).update(
            status=SittingRequest.Status.CANCELLED , cancelled_by=side , updated_at=timezone.now()
        )


# the history is kept for the other person , so it's not needed after both of them are gone
@receiver(post_delete , sender=User)
def delete_unseen_requests(**kwargs):
    SittingRequest.objects.filter(Q(owner=None) & Q(sitter=None)).delete()
