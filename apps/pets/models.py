from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models , transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from apps.users.models import User


def not_in_the_future(date):
    # the server uses utc , so it can already be tomorrow for the user
    if date > timezone.localdate() + timedelta(days=1):
        raise ValidationError("the date can't be in the future")


phone_validator = RegexValidator(r'^\+?[\d ()-]{3,20}$' , 'enter a valid phone number')


class PetQuerySet(models.QuerySet):
    # fetch everything needed to show the pets , without extra queries for each one
    def with_details(self):
        return self.select_related('owner').prefetch_related('photos' , 'ownerships__owner')


class Pet(models.Model):
    class Species(models.TextChoices):
        CAT = 'cat'
        DOG = 'dog'
        BIRD = 'bird'
        RABBIT = 'rabbit'
        HAMSTER = 'hamster'
        FISH = 'fish'
        TURTLE = 'turtle'
        OTHER = 'other'

    class Sex(models.TextChoices):
        MALE = 'male'
        FEMALE = 'female'
        UNKNOWN = 'unknown'

    # the current owner , the previous ones are in the PetOwnership table
    owner = models.ForeignKey(User , on_delete=models.CASCADE , related_name='pets')
    name = models.CharField(max_length=50)
    species = models.CharField(max_length=10 , choices=Species.choices)
    breed = models.CharField(max_length=50 , blank=True)
    sex = models.CharField(max_length=10 , choices=Sex.choices , default=Sex.UNKNOWN)
    # could be an estimate , since many pets are rescued
    birth_date = models.DateField(null=True , blank=True , validators=[not_in_the_future])

    # personality , habits , anything people should know about the pet
    about = models.TextField(blank=True , max_length=2000)

    # null means that the owner didn't say
    vaccinated = models.BooleanField(null=True , blank=True)
    neutered = models.BooleanField(null=True , blank=True)
    good_with_kids = models.BooleanField(null=True , blank=True)
    good_with_cats = models.BooleanField(null=True , blank=True)
    good_with_dogs = models.BooleanField(null=True , blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    objects = PetQuerySet.as_manager()

    def __str__(self):
        return f"{self.name} ({self.species})"

    def save(self , *args , **kwargs):
        # the history of a new pet starts with the user who added it
        is_new = self._state.adding
        with transaction.atomic():
            super().save(*args , **kwargs)
            if is_new:
                self.ownerships.create(owner=self.owner)


# the owners of a pet over time , so the history stays with the pet when it gets adopted
class PetOwnership(models.Model):
    pet = models.ForeignKey(Pet , on_delete=models.CASCADE , related_name='ownerships')
    # the history is kept even if a previous owner deletes his account
    owner = models.ForeignKey(User , on_delete=models.SET_NULL , null=True , related_name='pet_ownerships')
    started_at = models.DateTimeField(default=timezone.now)
    # null for the current owner
    ended_at = models.DateTimeField(null=True , blank=True)

    class Meta:
        ordering = ('started_at' , 'id')
        # a pet can only have one current owner
        constraints = [
            models.UniqueConstraint(fields=['pet'] , condition=models.Q(ended_at=None) , name='one_current_owner')
        ]

    def __str__(self):
        return f"{self.owner} owned pet {self.pet_id}"


class PetPhoto(models.Model):
    # max number of photos for each pet
    LIMIT = 10

    pet = models.ForeignKey(Pet , on_delete=models.CASCADE , related_name='photos')
    image = models.ImageField(upload_to='pets/')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # the first photo is the main one
        ordering = ('created_at' , 'id')

    def __str__(self):
        return f"photo {self.pk} of pet {self.pet_id}"


# also runs when the pet itself gets deleted , so its photos don't stay on the disk
@receiver(post_delete , sender=PetPhoto)
def delete_photo_file(instance , **kwargs):
    storage , name = instance.image.storage , instance.image.name
    transaction.on_commit(lambda: storage.delete(name))


# instructions for whoever takes care of the pet
# it has private info (phone numbers , medicine ...) so it's never included with the pet itself
class CareSheet(models.Model):
    pet = models.OneToOneField(Pet , on_delete=models.CASCADE , related_name='care_sheet')
    food = models.TextField(blank=True , max_length=2000)
    medicine = models.TextField(blank=True , max_length=2000)
    routine = models.TextField(blank=True , max_length=2000)
    notes = models.TextField(blank=True , max_length=2000)
    vet_name = models.CharField(max_length=100 , blank=True)
    vet_phone = models.CharField(max_length=20 , blank=True , validators=[phone_validator])
    emergency_name = models.CharField(max_length=100 , blank=True)
    emergency_phone = models.CharField(max_length=20 , blank=True , validators=[phone_validator])
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"care sheet of pet {self.pet_id}"
