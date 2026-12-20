from django.contrib import admin

from .models import Pet , PetOwnership , PetPhoto

admin.site.register(PetOwnership)


@admin.register(Pet)
class PetAdmin(admin.ModelAdmin):
    # changing the owner from here wouldn't update the owner history
    def get_readonly_fields(self , request , obj=None):
        return ('owner' ,) if obj else ()


# photos can only be viewed or deleted , because uploading them from here would keep their location
@admin.register(PetPhoto)
class PetPhotoAdmin(admin.ModelAdmin):
    def has_add_permission(self , request):
        return False

    def has_change_permission(self , request , obj=None):
        return False
