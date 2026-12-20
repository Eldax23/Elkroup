from rest_framework import permissions


# everyone can see a pet , but only its owner can change it
class IsOwnerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self , request , view , obj):
        return request.method in permissions.SAFE_METHODS or obj.owner_id == request.user.pk
