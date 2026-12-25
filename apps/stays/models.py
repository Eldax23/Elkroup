from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import models
from django.utils import timezone

from apps.pets.models import Pet
from apps.users.models import User
from config.files import delete_unused_files
from config.storage import PrivateStorage

CAIRO = ZoneInfo('Africa/Cairo')


# the server uses utc , but the days of a stay start and end at midnight in egypt
def today():
    return timezone.localdate(timezone=CAIRO)


# if nobody confirms the handover by the end of the day after the start date , the stay was missed
def first_day_not_missed():
    return today() - timedelta(days=1)


# the conditions of the statuses that depend on the time
def not_expired():
    return models.Q(start_date__gte=today())


def not_missed():
    return models.Q(handed_over_at__isnull=False) | models.Q(start_date__gte=first_day_not_missed())


def not_returned(now):
    return models.Q(returned_at=None) | models.Q(returned_at__gt=now)


class SittingRequestQuerySet(models.QuerySet):
    # fetch everything needed to show the requests , without extra queries for each one
    def with_details(self):
        return self.select_related('owner' , 'sitter').prefetch_related('booked_pets')

    # the requests that this user sent or received
    def of_user(self , user):
        return self.filter(models.Q(owner=user) | models.Q(sitter=user))

    # some statuses are never saved , they depend on the time (check current_status , it has the same rules)
    def with_status(self , status):
        Status = SittingRequest.Status
        if status in (Status.PENDING , Status.EXPIRED):
            pending = self.filter(status=Status.PENDING)
            return pending.filter(not_expired()) if status == Status.PENDING else pending.exclude(not_expired())
        if status not in (Status.ACCEPTED , Status.MISSED , Status.IN_PROGRESS , Status.RETURNED):
            return self.filter(status=status)

        now = timezone.now()
        accepted = self.filter(status=Status.ACCEPTED)
        if status == Status.RETURNED:
            return accepted.filter(returned_at__lte=now)
        accepted = accepted.filter(not_returned(now))
        if status == Status.IN_PROGRESS:
            return accepted.filter(handed_over_at__lte=now)
        if status == Status.MISSED:
            return accepted.exclude(not_missed())
        return accepted.filter(not_missed()).exclude(handed_over_at__isnull=False , handed_over_at__lte=now)

    # the requests that share at least one night with these dates
    # a stay can start on the same day another one ends
    def overlapping(self , start_date , end_date):
        return self.filter(start_date__lt=end_date , end_date__gt=start_date)

    # the pets are with the sitter , or will be
    # the owner knows that they are back home , so his confirmation is enough to free the nights
    def booked(self):
        Status = SittingRequest.Status
        return self.filter(
            models.Q(status=Status.DISPUTED) | (models.Q(status=Status.ACCEPTED) & not_returned(timezone.now()) & not_missed())
            , owner_confirmed_return_at=None
        )

    # like overlapping , but a pet that is late is still with the sitter tonight (check busy_until)
    # only makes sense for the booked ones
    def taking_nights(self , start_date , end_date):
        still_there = models.Q(end_date__gt=start_date)
        if start_date <= today():
            still_there |= models.Q(handed_over_at__isnull=False)
        return self.filter(still_there , start_date__lt=end_date)

    # waiting for something , like an answer , the pets to come back or an admin
    def active(self):
        Status = SittingRequest.Status
        return self.filter(
            (models.Q(status=Status.PENDING) & not_expired())
            | (models.Q(status=Status.ACCEPTED) & not_returned(timezone.now()) & not_missed())
            | models.Q(status=Status.DISPUTED)
        )


# an owner asks a sitter to take care of his pets for some nights
class SittingRequest(models.Model):
    MAX_NIGHTS = 90
    # how early a stay can be requested
    MAX_DAYS_AHEAD = 365
    # when only one side confirms , it counts as confirmed after this time unless the other one objects
    HANDOVER_WAIT = timedelta(hours=24)
    RETURN_WAIT = timedelta(hours=48)

    class Status(models.TextChoices):
        PENDING = 'pending'
        ACCEPTED = 'accepted'
        DECLINED = 'declined'
        CANCELLED = 'cancelled'
        # someone reported a problem , it waits for an admin
        DISPUTED = 'disputed'

        # the ones below are never saved , they depend on the time (check current_status)
        # a pending request that wasn't answered before its start date passed
        EXPIRED = 'expired'
        # an accepted one that nobody confirmed its handover
        MISSED = 'missed'
        # the pets are with the sitter , until the return is confirmed
        IN_PROGRESS = 'in_progress'
        RETURNED = 'returned'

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

    status = models.CharField(max_length=20 , choices=Status.choices , default=Status.PENDING)
    # who cancelled it , null if it wasn't cancelled
    cancelled_by = models.CharField(max_length=10 , choices=Side.choices , null=True , blank=True)

    # when each side confirmed that the sitter took the pets
    owner_confirmed_handover_at = models.DateTimeField(null=True , blank=True)
    sitter_confirmed_handover_at = models.DateTimeField(null=True , blank=True)
    # when it counts as confirmed , in the future while the other side can still object
    handed_over_at = models.DateTimeField(null=True , blank=True)

    # the same for the return
    owner_confirmed_return_at = models.DateTimeField(null=True , blank=True)
    sitter_confirmed_return_at = models.DateTimeField(null=True , blank=True)
    returned_at = models.DateTimeField(null=True , blank=True)

    # kept after the admin closes it
    disputed_by = models.CharField(max_length=10 , choices=Side.choices , null=True , blank=True)
    disputed_at = models.DateTimeField(null=True , blank=True)
    dispute_reason = models.TextField(blank=True , max_length=2000)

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

    # the same rules as with_status in the queryset
    @property
    def current_status(self):
        Status = self.Status
        if self.status == Status.PENDING and self.start_date < today():
            return Status.EXPIRED
        if self.status != Status.ACCEPTED:
            return self.status

        now = timezone.now()
        if self.returned_at and self.returned_at <= now:
            return Status.RETURNED
        if self.handed_over_at is None:
            return Status.MISSED if self.start_date < first_day_not_missed() else Status.ACCEPTED
        return Status.IN_PROGRESS if self.handed_over_at <= now else Status.ACCEPTED

    # the day when the nights of a booked stay are free again
    @property
    def busy_until(self):
        tomorrow = today() + timedelta(days=1)
        return max(self.end_date , tomorrow) if self.handed_over_at else self.end_date

    def side_of(self , user):
        return self.Side.OWNER if self.owner_id == user.pk else self.Side.SITTER

    # null if he deleted his account
    def other_side(self , user):
        return self.sitter if self.side_of(user) == self.Side.OWNER else self.owner

    def confirmed_handover(self , side):
        return getattr(self , f'{side.value}_confirmed_handover_at')

    def confirmed_return(self , side):
        return getattr(self , f'{side.value}_confirmed_return_at')

    def confirm_handover(self , side):
        now = timezone.now()
        setattr(self , f'{side.value}_confirmed_handover_at' , now)
        both = self.owner_confirmed_handover_at and self.sitter_confirmed_handover_at
        self.handed_over_at = now if both else now + self.HANDOVER_WAIT

    def reject_handover(self , side):
        other = self.Side.SITTER if side == self.Side.OWNER else self.Side.OWNER
        # the check-ins show that the pets are with the sitter , so an admin has to look at them
        if self.check_ins.exists():
            self.dispute(side , 'The handover was rejected after a check-in was sent.')
            return
        # it's too late to confirm it again , and they don't agree about where the pets are
        if self.start_date < first_day_not_missed() and self.confirmed_handover(other) and not self.returned_at:
            self.dispute(side , 'The handover was rejected after its last day.')
            return

        # the pets are already back home , and their nights could be booked again , so it can't start over
        if self.returned_at:
            self.status , self.cancelled_by = self.Status.CANCELLED , side
        self.owner_confirmed_handover_at = self.sitter_confirmed_handover_at = self.handed_over_at = None
        self.owner_confirmed_return_at = self.sitter_confirmed_return_at = self.returned_at = None

    def confirm_return(self , side):
        now = timezone.now()
        # he can't confirm the return of pets that weren't handed over
        if self.status == self.Status.ACCEPTED and self.handed_over_at > now and not self.confirmed_handover(side):
            self.confirm_handover(side)

        setattr(self , f'{side.value}_confirmed_return_at' , now)
        # a disputed stay is only closed by an admin , but its confirmations are still saved
        if self.status != self.Status.DISPUTED:
            both = self.owner_confirmed_return_at and self.sitter_confirmed_return_at
            self.returned_at = now if both else now + self.RETURN_WAIT

    def dispute(self , side , reason):
        self.status = self.Status.DISPUTED
        self.disputed_by , self.disputed_at , self.dispute_reason = side , timezone.now() , reason
        self.returned_at = None

    # it becomes a returned stay , the dispute itself is kept
    def close_dispute(self):
        self.status = self.Status.ACCEPTED
        self.returned_at = timezone.now()

    # the sitter can send check-ins from the first handover confirmation until the owner confirms the return
    # his own confirmation isn't enough , because it could be a mistake and the pets are still with him
    # they still work during a dispute , because that's when they matter the most
    @property
    def can_check_in(self):
        if self.owner_confirmed_return_at or not self.handed_over_at:
            return False
        return self.current_status in (self.Status.ACCEPTED , self.Status.IN_PROGRESS , self.Status.DISPUTED)

    # the full days that the pets spent with the sitter without a check-in
    # the days of the handover and the return don't need one , and today isn't missed until it ends
    def missed_check_ins(self):
        handovers = [time for time in (self.owner_confirmed_handover_at , self.sitter_confirmed_handover_at) if time]
        # it didn't start , or it's an old stay from before the confirmations
        if not self.handed_over_at or not handovers:
            return []

        # nobody has to send them after a problem is reported , but he still can
        ends = (self.owner_confirmed_return_at , self.sitter_confirmed_return_at , self.returned_at , self.disputed_at)
        # the last day is the limit , because a late confirmation doesn't mean that the pets were late
        last = min([today() , self.end_date] + [timezone.localdate(time , CAIRO) for time in ends if time])
        first = timezone.localdate(min(handovers) , CAIRO) + timedelta(days=1)
        sent = set(self.check_ins.values_list('day' , flat=True))
        days = [first + timedelta(days=i) for i in range((last - first).days)]
        return [day for day in days if day not in sent]

    # the most pets that this sitter already accepted for a single night between these dates
    @classmethod
    def busiest_night(cls , sitter , start_date , end_date):
        stays = [
            (stay.start_date , stay.busy_until , stay.pets_count)
            for stay in cls.objects.filter(sitter=sitter).booked().taking_nights(start_date , end_date)
            .annotate(pets_count=models.Count('pets'))
        ]
        nights = [start_date + timedelta(days=i) for i in range((end_date - start_date).days)]
        return max(sum(count for start , end , count in stays if start <= night < end) for night in nights)

    # are any of these pets already staying with a sitter between these dates
    @classmethod
    def already_booked(cls , pets , start_date , end_date):
        return cls.objects.filter(pets__in=pets).booked().taking_nights(start_date , end_date).exists()

    # a sitter needs the care sheet from the moment he accepts until the pet is back home , even if it's late
    @classmethod
    def can_see_care_sheet(cls , user , pet):
        return cls.objects.filter(sitter=user , pets=pet).booked().exists()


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


# a photo and a note that the sitter sends during the stay , so the owner knows that the pets are fine
# they are the record of the stay , so they can't be edited or deleted
class CheckIn(models.Model):
    # max number of check-ins for each day of a stay
    DAILY_LIMIT = 10

    sitting_request = models.ForeignKey(SittingRequest , on_delete=models.CASCADE , related_name='check_ins')
    # the day in egypt when it was sent
    day = models.DateField(default=today)
    # shows the home of the sitter , so it doesn't have a public link
    photo = models.ImageField(upload_to='check_ins/' , storage=PrivateStorage())
    note = models.TextField(blank=True , max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"check-in {self.pk} of stay {self.sitting_request_id} ({self.day})"


# only happens when the stay itself is deleted
delete_unused_files(CheckIn , 'photo')
