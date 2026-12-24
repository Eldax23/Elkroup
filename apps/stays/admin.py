from django.contrib import admin , messages
from django.db import transaction

from .models import BookedPet , SittingRequest


# the pets are saved with their names when the request is sent , so they can only be viewed
class BookedPetInline(admin.TabularInline):
    model = BookedPet
    extra = 0
    can_delete = False

    def has_add_permission(self , request , obj=None):
        return False

    def has_change_permission(self , request , obj=None):
        return False


# the owner and the sitter are empty if they deleted their accounts
@admin.register(SittingRequest)
class SittingRequestAdmin(admin.ModelAdmin):
    list_display = ('__str__' , 'current_status' , 'disputed_at')
    list_filter = ('status' ,)
    # the status depends on the confirmations , so it's only changed by the action below
    readonly_fields = (
        'owner' , 'sitter' , 'current_status' , 'status' , 'cancelled_by'
        , 'owner_confirmed_handover_at' , 'sitter_confirmed_handover_at' , 'handed_over_at'
        , 'owner_confirmed_return_at' , 'sitter_confirmed_return_at' , 'returned_at'
        , 'disputed_by' , 'disputed_at' , 'dispute_reason'
    )
    inlines = (BookedPetInline ,)
    actions = ('close_disputes' ,)

    # requests are only sent from the api , because it checks the dates and the limits
    def has_add_permission(self , request):
        return False

    # only save what was edited , so it doesn't undo a confirmation or a report that was sent at the same time
    def save_model(self , request , obj , form , change):
        obj.save(update_fields=[*form.changed_data , 'updated_at'])

    @admin.action(description='Close the dispute and mark the stay as returned' , permissions=['change'])
    @transaction.atomic
    def close_disputes(self , request , queryset):
        # locked , because the owner or the sitter could be confirming the return at the same moment
        ids = list(queryset.values_list('pk' , flat=True))
        disputed = SittingRequest.objects.select_for_update(no_key=True).filter(pk__in=ids , status=SittingRequest.Status.DISPUTED)
        disputed = list(disputed.order_by('pk'))
        for sitting_request in disputed:
            sitting_request.close_dispute()
            sitting_request.save()
            # so the history of the stay shows which admin closed it
            self.log_change(request , sitting_request , 'closed the dispute')
        self.message_user(request , f'{len(disputed)} disputes were closed' , messages.SUCCESS)
