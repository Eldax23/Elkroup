from django.contrib import admin

# Register your models here.

from .models import User


# uploading a picture from here would keep its location
@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    readonly_fields = ('profile_pic' ,)
