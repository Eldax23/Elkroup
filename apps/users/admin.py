from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DefaultUserAdmin

from .models import User


# the default one from django hashes the passwords
@admin.register(User)
class UserAdmin(DefaultUserAdmin):
    fieldsets = DefaultUserAdmin.fieldsets + (('Profile' , {'fields': ('bio' , 'profile_pic' , 'email_verified')}) ,)
    add_fieldsets = (
        (None , {'fields': ('username' , 'email' , 'password1' , 'password2')}),
    )
    # uploading a picture from here would keep its location
    readonly_fields = ('profile_pic' ,)
