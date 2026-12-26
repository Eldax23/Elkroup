from django.db.models.signals import post_delete , pre_delete
from django.dispatch import receiver
from django.utils import timezone

from apps.notifications.models import Notification
from apps.users.models import User
from .models import SittingRequest


# the other person can't wait for somebody who isn't here anymore
# if a side already confirmed the return or reported a problem , it finishes normally
@receiver(pre_delete , sender=User)
def stop_active_requests(instance , **kwargs):
    Status , Kind = SittingRequest.Status , Notification.Kind
    now = timezone.now()
    # wait for the actions that are being saved , and stop new ones until the account is deleted
    # otherwise a stay could change in the middle , or its new notification could point to a deleted user
    list(SittingRequest.objects.of_user(instance).select_for_update(no_key=True).order_by('pk').values_list('pk'))
    active = SittingRequest.objects.active().exclude(status=Status.DISPUTED).filter(
        owner_confirmed_return_at=None , sitter_confirmed_return_at=None
    )
    # what the other side is told after the account is deleted
    instance._stopped_requests = []

    def remember(stays , kind):
        instance._stopped_requests += [(pk , kind) for pk in stays.values_list('pk' , flat=True)]

    for side in SittingRequest.Side:
        stays = active.filter(**{side.value: instance})
        # the pets could be with the sitter , so an admin has to check
        handed_over , waiting = stays.filter(handed_over_at__isnull=False) , stays.filter(handed_over_at=None)
        remember(handed_over , Kind.PROBLEM_REPORTED)
        remember(waiting , Kind.REQUEST_CANCELLED)
        handed_over.update(
            status=Status.DISPUTED , disputed_by=side , disputed_at=now , returned_at=None , updated_at=now
            , dispute_reason=f'The {side.value} deleted their account during the stay.'
        )
        waiting.update(status=Status.CANCELLED , cancelled_by=side , updated_at=now)


# not sent before the deletion , because the other person could be getting deleted with him
@receiver(post_delete , sender=User)
def tell_the_other_side(instance , **kwargs):
    kinds = dict(instance._stopped_requests)
    for sitting_request in SittingRequest.objects.filter(pk__in=kinds).select_related('owner' , 'sitter'):
        Notification.send(sitting_request.owner or sitting_request.sitter , kinds[sitting_request.pk] , sitting_request)


# the history is kept for the other person , so it's not needed after both of them are gone
# except the problems that an admin didn't check yet
@receiver(post_delete , sender=User)
def delete_unseen_requests(**kwargs):
    SittingRequest.objects.filter(owner=None , sitter=None).exclude(status=SittingRequest.Status.DISPUTED).delete()
