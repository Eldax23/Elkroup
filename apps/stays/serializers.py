from datetime import timedelta

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework.reverse import reverse

from apps.pets.models import Pet
from apps.sitters.models import SitterProfile
from apps.users.serializers import UserSerializer
from config.images import clean_photo
from .models import BookedPet , CheckIn , SittingRequest , today


class BookedPetSerializer(serializers.ModelSerializer):
    # null if the pet was deleted
    id = serializers.IntegerField(source='pet_id' , read_only=True , allow_null=True)

    class Meta:
        model = BookedPet
        fields = ('id' , 'name' , 'species')


class SittingRequestSerializer(serializers.ModelSerializer):
    # null if he deleted his account
    owner = UserSerializer(read_only=True , allow_null=True)
    sitter = UserSerializer(read_only=True , allow_null=True)
    pets = BookedPetSerializer(source='booked_pets' , many=True , read_only=True)
    nights = serializers.IntegerField(read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = SittingRequest
        fields = ('id' , 'owner' , 'sitter' , 'pets' , 'start_date' , 'end_date' , 'nights' , 'message'
                  , 'nightly_price' , 'total_price' , 'status' , 'cancelled_by'
                  , 'owner_confirmed_handover_at' , 'sitter_confirmed_handover_at' , 'handed_over_at'
                  , 'owner_confirmed_return_at' , 'sitter_confirmed_return_at' , 'returned_at'
                  , 'disputed_by' , 'disputed_at' , 'dispute_reason' , 'created_at' , 'updated_at')
        read_only_fields = fields

    @extend_schema_field(serializers.ChoiceField(choices=SittingRequest.Status.choices))
    def get_status(self , sitting_request):
        return sitting_request.current_status


# what the owner sends , it has to be used inside a transaction because it locks the pets
class SendSittingRequestSerializer(serializers.Serializer):
    sitter = serializers.CharField(max_length=150 , help_text='the username of the sitter')
    pets = serializers.ListField(
        child=serializers.IntegerField(min_value=1 , max_value=2 ** 63 - 1) , allow_empty=False , max_length=20
        , help_text='the ids of your pets'
    )
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    message = serializers.CharField(max_length=1000 , required=False , allow_blank=True)

    def validate_sitter(self , username):
        if username == self.context['request'].user.username:
            raise serializers.ValidationError("you can't be your own sitter")
        profile = SitterProfile.objects.listed().select_related('user').filter(user__username=username).first()
        if profile is None:
            raise serializers.ValidationError("this sitter isn't available")
        return profile

    def validate_pets(self , ids):
        # locked until the request is saved , so they can't be deleted or sent twice in the meantime
        pets = Pet.objects.select_for_update(no_key=True).filter(owner=self.context['request'].user , pk__in=ids)
        pets = list(pets.order_by('pk'))
        if len(pets) != len(set(ids)):
            raise serializers.ValidationError('you can only choose your own pets')
        return pets

    def validate_start_date(self , date):
        if date < today():
            raise serializers.ValidationError("the start date can't be in the past")
        if date > today() + timedelta(days=SittingRequest.MAX_DAYS_AHEAD):
            raise serializers.ValidationError(f"the start date can't be more than {SittingRequest.MAX_DAYS_AHEAD} days away")
        return date

    def validate(self , data):
        profile , pets , dates = data['sitter'] , data['pets'] , (data['start_date'] , data['end_date'])
        nights = (dates[1] - dates[0]).days
        if nights < 1:
            raise serializers.ValidationError({'end_date': ['the end date must be after the start date']})
        if nights > SittingRequest.MAX_NIGHTS:
            raise serializers.ValidationError({'end_date': [f"a stay can't be longer than {SittingRequest.MAX_NIGHTS} nights"]})

        refused = sorted({pet.species for pet in pets} - set(profile.accepts))
        if refused:
            raise serializers.ValidationError({'pets': [f"this sitter doesn't take: {' , '.join(refused)}"]})
        # checked again when the sitter accepts
        if SittingRequest.busiest_night(profile.user , *dates) + len(pets) > profile.max_pets:
            raise serializers.ValidationError({'pets': ["the sitter doesn't have enough space on these dates"]})
        if SittingRequest.already_booked(pets , *dates):
            raise serializers.ValidationError({'pets': ['one of your pets is already booked on these dates']})
        # the owner can ask many sitters at the same time , but not the same one twice
        # active includes the stays that the owner already confirmed their return , but these can be booked again
        sent = SittingRequest.objects.filter(sitter=profile.user , pets__in=pets , owner_confirmed_return_at=None)
        if sent.overlapping(*dates).active().exists():
            raise serializers.ValidationError('you already sent this sitter a request on these dates')
        return data

    def create(self , data):
        profile , pets = data['sitter'] , data['pets']
        nights = (data['end_date'] - data['start_date']).days
        sitting_request = SittingRequest.objects.create(
            owner=self.context['request'].user , sitter=profile.user , message=data.get('message' , '')
            , start_date=data['start_date'] , end_date=data['end_date']
            , nightly_price=profile.nightly_price , total_price=profile.nightly_price * nights * len(pets)
        )
        sitting_request.add_pets(pets)
        return sitting_request


class DisputeSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=2000 , help_text='what happened , for the admin and the other side')


# the photo is private , so its link opens a view that checks the user instead of the file itself
class CheckInPhotoField(serializers.ImageField):
    def to_representation(self , photo):
        return reverse('check-in-photo' , args=[photo.instance.sitting_request_id , photo.instance.pk]
                       , request=self.context.get('request'))


class CheckInSerializer(serializers.ModelSerializer):
    photo = CheckInPhotoField(help_text='the link needs the same `Authorization` header as the other endpoints')

    class Meta:
        model = CheckIn
        fields = ('id' , 'day' , 'photo' , 'note' , 'created_at')
        read_only_fields = ('day' ,)

    def validate_photo(self , photo):
        return clean_photo(photo)


# the filters in the url of the requests list
class SittingRequestFilterSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=SittingRequest.Side.choices , required=False
                                   , help_text='`owner` for the requests you sent , `sitter` for the ones you received')
    status = serializers.ChoiceField(choices=SittingRequest.Status.choices , required=False)
