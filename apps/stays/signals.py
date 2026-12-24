from django.db.models.signals import post_delete , pre_delete
from django.dispatch import receiver
from django.utils import timezone

from apps.users.models import User
from .models import SittingRequest


# the other person can't wait for somebody who isn't here anymore
# if a side already confirmed the return or reported a problem , it finishes normally
@receiver(pre_delete , sender=User)
def stop_active_requests(instance , **kwargs):
    Status = SittingRequest.Status
    now = timezone.now()
    active = SittingRequest.objects.active().exclude(status=Status.DISPUTED).filter(
        owner_confirmed_return_at=None , sitter_confirmed_return_at=None
    )
    for side in SittingRequest.Side:
        stays = active.filter(**{side.value: instance})
        # the pets could be with the sitter , so an admin has to check
        stays.filter(handed_over_at__isnull=False).update(
            status=Status.DISPUTED , disputed_by=side , disputed_at=now , returned_at=None , updated_at=now
            , dispute_reason=f'The {side.value} deleted their account during the stay.'
        )
        stays.filter(handed_over_at=None).update(status=Status.CANCELLED , cancelled_by=side , updated_at=now)


# the history is kept for the other person , so it's not needed after both of them are gone
# except the problems that an admin didn't check yet
@receiver(post_delete , sender=User)
def delete_unseen_requests(**kwargs):
    SittingRequest.objects.filter(owner=None , sitter=None).exclude(status=SittingRequest.Status.DISPUTED).delete()
