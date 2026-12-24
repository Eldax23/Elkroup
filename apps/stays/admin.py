from django.contrib import admin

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
    readonly_fields = ('owner' , 'sitter')
    inlines = (BookedPetInline ,)

    # requests are only sent from the api , because it checks the dates and the limits
    def has_add_permission(self , request):
        return False
