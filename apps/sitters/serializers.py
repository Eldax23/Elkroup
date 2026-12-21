from rest_framework import serializers

from apps.pets.models import Pet
from apps.users.serializers import UserSerializer
from .models import Governorate , SitterProfile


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
                  , 'available' , 'created_at' , 'updated_at')

    def validate_accepts(self , species):
        # without duplicates
        return sorted(set(species))


# the filters in the url of the sitters list
class SitterFilterSerializer(serializers.Serializer):
    governorate = serializers.ChoiceField(choices=Governorate.choices , required=False)
    species = serializers.ChoiceField(choices=Pet.Species.choices , required=False)
