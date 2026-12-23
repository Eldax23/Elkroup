from django.contrib.postgres.fields import ArrayField
from django.core.validators import MaxValueValidator , MinValueValidator
from django.db import models

from apps.pets.models import Pet
from apps.users.models import User


class Governorate(models.TextChoices):
    ALEXANDRIA = 'alexandria'
    ASWAN = 'aswan'
    ASYUT = 'asyut'
    BEHEIRA = 'beheira'
    BENI_SUEF = 'beni_suef'
    CAIRO = 'cairo'
    DAKAHLIA = 'dakahlia'
    DAMIETTA = 'damietta'
    FAIYUM = 'faiyum'
    GHARBIA = 'gharbia'
    GIZA = 'giza'
    ISMAILIA = 'ismailia'
    KAFR_EL_SHEIKH = 'kafr_el_sheikh'
    LUXOR = 'luxor'
    MATROUH = 'matrouh'
    MINYA = 'minya'
    MONUFIA = 'monufia'
    NEW_VALLEY = 'new_valley'
    NORTH_SINAI = 'north_sinai'
    PORT_SAID = 'port_said'
    QALYUBIA = 'qalyubia'
    QENA = 'qena'
    RED_SEA = 'red_sea'
    SHARQIA = 'sharqia'
    SOHAG = 'sohag'
    SOUTH_SINAI = 'south_sinai'
    SUEZ = 'suez'


class SitterQuerySet(models.QuerySet):
    # fetch the user and his pets , without extra queries for each sitter
    def with_details(self):
        return self.select_related('user').prefetch_related('user__pets')

    # the sitters that can be found by other users
    def listed(self):
        return self.filter(available=True , nightly_price__isnull=False , user__is_active=True , user__email_verified=True)


# in egyptian pounds , anything higher is probably a typo
MAX_NIGHTLY_PRICE = 100_000


# what an owner needs to know before leaving his pet with somebody
class SitterProfile(models.Model):
    class HomeType(models.TextChoices):
        APARTMENT = 'apartment'
        HOUSE = 'house'
        OTHER = 'other'

    user = models.OneToOneField(User , on_delete=models.CASCADE , related_name='sitter_profile')
    # only the general area is public , never the address
    governorate = models.CharField(max_length=20 , choices=Governorate.choices)
    area = models.CharField(max_length=50 , blank=True)

    home_type = models.CharField(max_length=10 , choices=HomeType.choices)
    # null means that the sitter didn't say
    has_outdoor_space = models.BooleanField(null=True , blank=True)
    has_kids = models.BooleanField(null=True , blank=True)
    has_smokers = models.BooleanField(null=True , blank=True)
    # the animals at home that aren't added as pets in the app
    other_animals = models.CharField(max_length=200 , blank=True)

    experience_years = models.PositiveSmallIntegerField(default=0 , validators=[MaxValueValidator(80)])
    experience = models.TextField(blank=True , max_length=2000)

    # the kinds of pets he can take care of , and how many of them at the same time
    accepts = ArrayField(models.CharField(max_length=10 , choices=Pet.Species.choices))
    max_pets = models.PositiveSmallIntegerField(default=1 , validators=[MinValueValidator(1) , MaxValueValidator(20)])

    # the price of one night for each pet , in egyptian pounds
    # only null for the profiles created before the prices were added , they aren't listed until they set one
    nightly_price = models.PositiveIntegerField(null=True , blank=True , validators=[MinValueValidator(1) , MaxValueValidator(MAX_NIGHTLY_PRICE)])

    # turned off when the sitter doesn't want new requests
    available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SitterQuerySet.as_manager()

    def __str__(self):
        return f"sitter {self.user}"
