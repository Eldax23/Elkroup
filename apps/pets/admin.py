from django.contrib import admin

from .models import Pet , PetOwnership , PetPhoto

admin.site.register([Pet , PetOwnership , PetPhoto])
