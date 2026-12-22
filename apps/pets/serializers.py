from rest_framework import serializers

from apps.users.serializers import UserSerializer
from config.images import clean_photo
from .models import CareSheet , Pet , PetOwnership , PetPhoto


class PetPhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = PetPhoto
        fields = ('id' , 'image' , 'created_at')

    def validate_image(self , image):
        return clean_photo(image)


class PetOwnershipSerializer(serializers.ModelSerializer):
    # null if the previous owner deleted his account
    owner = UserSerializer(read_only=True , allow_null=True)

    class Meta:
        model = PetOwnership
        fields = ('owner' , 'started_at' , 'ended_at')


class PetSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    photos = PetPhotoSerializer(many=True , read_only=True)
    # all the owners of this pet , the current one is the last
    owners = PetOwnershipSerializer(source='ownerships' , many=True , read_only=True)

    class Meta:
        model = Pet
        fields = ('id' , 'owner' , 'name' , 'species' , 'breed' , 'sex' , 'birth_date' , 'about'
                  , 'vaccinated' , 'neutered' , 'good_with_kids' , 'good_with_cats' , 'good_with_dogs'
                  , 'photos' , 'owners' , 'created_at')


class CareSheetSerializer(serializers.ModelSerializer):
    class Meta:
        model = CareSheet
        fields = ('food' , 'medicine' , 'routine' , 'notes' , 'vet_name' , 'vet_phone'
                  , 'emergency_name' , 'emergency_phone' , 'updated_at')
