from rest_framework import serializers

from apps.users.serializers import UserSerializer
from .models import Pet , PetOwnership


class PetOwnershipSerializer(serializers.ModelSerializer):
    # null if the previous owner deleted his account
    owner = UserSerializer(read_only=True)

    class Meta:
        model = PetOwnership
        fields = ('owner' , 'started_at' , 'ended_at')


class PetSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    # all the owners of this pet , the current one is the last
    owners = PetOwnershipSerializer(source='ownerships' , many=True , read_only=True)

    class Meta:
        model = Pet
        fields = ('id' , 'owner' , 'name' , 'species' , 'breed' , 'sex' , 'birth_date' , 'about'
                  , 'vaccinated' , 'neutered' , 'good_with_kids' , 'good_with_cats' , 'good_with_dogs'
                  , 'owners' , 'created_at')
