from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import models
from django.utils import timezone

from apps.pets.models import Pet
from apps.users.models import User


# the server uses utc , but the days of a stay start and end at midnight in egypt
def today():
    return timezone.localdate(timezone=ZoneInfo('Africa/Cairo'))


class SittingRequestQuerySet(models.QuerySet):
    # fetch everything needed to show the requests , without extra queries for each one
    def with_details(self):
        return self.select_related('owner' , 'sitter').prefetch_related('booked_pets')

    # the requests that this user sent or received
    def of_user(self , user):
        return self.filter(models.Q(owner=user) | models.Q(sitter=user))

    # expired requests are still saved as pending , so they need to be separated by the date
    def with_status(self , status):
        Status = SittingRequest.Status
        if status == Status.PENDING:
            return self.filter(status=Status.PENDING , start_date__gte=today())
        if status == Status.EXPIRED:
            return self.filter(status=Status.PENDING , start_date__lt=today())
        return self.filter(status=status)

    # the requests that share at least one night with these dates
    # a stay can start on the same day another one ends
    def overlapping(self , start_date , end_date):
        return self.filter(start_date__lt=end_date , end_date__gt=start_date)

    # waiting for an answer , or accepted and didn't end yet
    def active(self):
        Status = SittingRequest.Status
        return self.filter(
            models.Q(status=Status.PENDING , start_date__gte=today())
            | models.Q(status=Status.ACCEPTED , end_date__gte=today())
        )


# an owner asks a sitter to take care of his pets for some nights
class SittingRequest(models.Model):
    MAX_NIGHTS = 90
    # how early a stay can be requested
    MAX_DAYS_AHEAD = 365

    class Status(models.TextChoices):
        PENDING = 'pending'
        ACCEPTED = 'accepted'
        DECLINED = 'declined'
        CANCELLED = 'cancelled'
        # the owner took his pets home before the last day
        ENDED = 'ended'
        # never saved , it's a pending request that wasn't answered before its start date passed
        EXPIRED = 'expired'

    class Side(models.TextChoices):
        OWNER = 'owner'
        SITTER = 'sitter'

    # null if he deleted his account , the request stays in the history of the other person (check signals.py)
    owner = models.ForeignKey(User , on_delete=models.SET_NULL , null=True , related_name='sent_sitting_requests')
    sitter = models.ForeignKey(User , on_delete=models.SET_NULL , null=True , related_name='received_sitting_requests')
    # only the pets that still exist , booked_pets has all of them
    pets = models.ManyToManyField(Pet , through='BookedPet' , related_name='sitting_requests')

    # the pets arrive on the first day and go home on the last one
    start_date = models.DateField()
    end_date = models.DateField()
    message = models.TextField(blank=True , max_length=1000)

    # saved when the request is sent , so it doesn't change when the sitter edits his price
    # both are in egyptian pounds , the nightly price is for each pet
    nightly_price = models.PositiveIntegerField()
    total_price = models.PositiveIntegerField()

    status = models.CharField(max_length=10 , choices=Status.choices , default=Status.PENDING)
    # who cancelled it , null if it wasn't cancelled
    cancelled_by = models.CharField(max_length=10 , choices=Side.choices , null=True , blank=True)
    # the day the stay was ended early , the original dates and price stay the same
    ended_on = models.DateField(null=True , blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SittingRequestQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(end_date__gt=models.F('start_date')) , name='stay_ends_after_it_starts')
        ]

    def __str__(self):
        return f"{self.owner} asked {self.sitter} ({self.start_date} to {self.end_date})"

    def add_pets(self , pets):
        BookedPet.objects.bulk_create(
            BookedPet(sitting_request=self , pet=pet , name=pet.name , species=pet.species) for pet in pets
        )

    @property
    def nights(self):
        return (self.end_date - self.start_date).days

    @property
    def current_status(self):
        if self.status == self.Status.PENDING and self.start_date < today():
            return self.Status.EXPIRED
        return self.status

    # the most pets that this sitter already accepted for a single night between these dates
    @classmethod
    def busiest_night(cls , sitter , start_date , end_date):
        stays = list(
            cls.objects.filter(sitter=sitter , status=cls.Status.ACCEPTED).overlapping(start_date , end_date)
            .annotate(pets_count=models.Count('pets')).values_list('start_date' , 'end_date' , 'pets_count')
        )
        nights = [start_date + timedelta(days=i) for i in range((end_date - start_date).days)]
        return max(sum(count for start , end , count in stays if start <= night < end) for night in nights)

    # are any of these pets already staying with a sitter between these dates
    @classmethod
    def already_booked(cls , pets , start_date , end_date):
        stays = cls.objects.filter(pets__in=pets , status=cls.Status.ACCEPTED)
        return stays.overlapping(start_date , end_date).exists()

    # a sitter needs the care sheet from the moment he accepts until the last day
    @classmethod
    def can_see_care_sheet(cls , user , pet):
        return cls.objects.filter(
            sitter=user , pets=pet , status=cls.Status.ACCEPTED , end_date__gte=today()
        ).exists()


# a pet in a sitting request
# its name and species are saved with it , so the history still shows them after the pet is deleted
class BookedPet(models.Model):
    sitting_request = models.ForeignKey(SittingRequest , on_delete=models.CASCADE , related_name='booked_pets')
    pet = models.ForeignKey(Pet , on_delete=models.SET_NULL , null=True , related_name='bookings')
    name = models.CharField(max_length=50)
    species = models.CharField(max_length=10 , choices=Pet.Species.choices)

    class Meta:
        ordering = ('id' ,)
        constraints = [
            models.UniqueConstraint(fields=['sitting_request' , 'pet'] , name='pet_booked_once_in_a_request')
        ]

    def __str__(self):
        return f"{self.name} ({self.species})"
