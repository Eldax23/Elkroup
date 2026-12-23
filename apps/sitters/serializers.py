from rest_framework import serializers

from apps.pets.models import Pet
from apps.users.serializers import UserSerializer
from .models import MAX_NIGHTLY_PRICE , Governorate , SitterProfile


class SitterPetSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pet
        fields = ('id' , 'name' , 'species')


class SitterProfileSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    # the pets that the sitter has at home
    pets = SitterPetSerializer(source='user.pets' , many=True , read_only=True)
    accepts = serializers.ListField(child=serializers.ChoiceField(choices=Pet.Species.choices) , allow_empty=False)

    class Meta:
        model = SitterProfile
        fields = ('user' , 'governorate' , 'area' , 'home_type' , 'has_outdoor_space' , 'has_kids' , 'has_smokers'
                  , 'pets' , 'other_animals' , 'experience_years' , 'experience' , 'accepts' , 'max_pets'
                  , 'nightly_price' , 'available' , 'created_at' , 'updated_at')
        extra_kwargs = {'nightly_price': {'required': True}}

    def validate_accepts(self , species):
        # without duplicates
        return sorted(set(species))

    # old profiles can have no price , but it can't be removed
    def validate_nightly_price(self , price):
        if price is None:
            raise serializers.ValidationError('the price is required')
        return price


# the filters in the url of the sitters list
class SitterFilterSerializer(serializers.Serializer):
    governorate = serializers.ChoiceField(choices=Governorate.choices , required=False)
    species = serializers.ChoiceField(choices=Pet.Species.choices , required=False)
    max_price = serializers.IntegerField(min_value=1 , max_value=MAX_NIGHTLY_PRICE , required=False)
