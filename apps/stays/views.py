from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema , extend_schema_view
from rest_framework import generics , status
from rest_framework.exceptions import PermissionDenied , ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.pets.models import Pet
from apps.sitters.models import SitterProfile
from apps.users.models import User
from .models import SittingRequest , today
from .pagination import SittingRequestPagination
from .serializers import SendSittingRequestSerializer , SittingRequestFilterSerializer , SittingRequestSerializer

Status = SittingRequest.Status
Side = SittingRequest.Side


# list the requests you sent or received , or send a new one , ex: /sitting-requests/?role=sitter&status=pending
@extend_schema_view(
    get=extend_schema(summary='List the sitting requests you sent or received , newest first'
                      , parameters=[SittingRequestFilterSerializer]),
    post=extend_schema(summary='Ask a sitter to take care of your pets'
                       , request=SendSittingRequestSerializer , responses={201: SittingRequestSerializer}),
)
class SittingRequestListView(generics.ListCreateAPIView):
    serializer_class = SittingRequestSerializer
    pagination_class = SittingRequestPagination

    def get_queryset(self):
        filters = SittingRequestFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        sitting_requests = SittingRequest.objects.of_user(self.request.user).with_details()

        if 'role' in filters.validated_data:
            sitting_requests = sitting_requests.filter(**{filters.validated_data['role']: self.request.user})
        if 'status' in filters.validated_data:
            sitting_requests = sitting_requests.with_status(filters.validated_data['status'])
        return sitting_requests

    @transaction.atomic
    def create(self , request , *args , **kwargs):
        if not request.user.email_verified:
            raise PermissionDenied('verify your email before sending a request')

        serializer = SendSittingRequestSerializer(data=request.data , context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        return Response(self.get_serializer(serializer.save()).data , status=status.HTTP_201_CREATED)


# only the owner and the sitter can see it
@extend_schema_view(
    get=extend_schema(summary='Get a sitting request that you sent or received'),
)
class SittingRequestDetailView(generics.RetrieveAPIView):
    serializer_class = SittingRequestSerializer

    def get_queryset(self):
        return SittingRequest.objects.of_user(self.request.user).with_details()


# the base of the actions that change the status of a request
class SittingRequestActionView(APIView):
    @transaction.atomic
    def post(self , request , pk):
        # locked , so accepting and cancelling at the same time can't both work
        sitting_requests = SittingRequest.objects.of_user(request.user).select_for_update(no_key=True)
        sitting_request = get_object_or_404(sitting_requests , pk=pk)
        self.change(sitting_request)
        sitting_request.save()
        data = SittingRequestSerializer(sitting_request , context={'request': request}).data
        return Response(data)

    def change(self , sitting_request):
        raise NotImplementedError

    def check_can_answer(self , sitting_request):
        if sitting_request.sitter_id != self.request.user.pk:
            raise PermissionDenied('only the sitter can answer the request')
        if sitting_request.current_status != Status.PENDING:
            raise ValidationError({'detail': f'the request is already {sitting_request.current_status}'})


@extend_schema_view(
    post=extend_schema(summary='Accept a sitting request that you received' , request=None , responses=SittingRequestSerializer),
)
class AcceptSittingRequestView(SittingRequestActionView):
    def change(self , sitting_request):
        self.check_can_answer(sitting_request)
        if not sitting_request.owner.is_active:
            raise ValidationError({'detail': "the owner's account isn't active"})

        # the requests of the same sitter are accepted one by one , so he can't go over his limit
        # the pets are locked too , because another sitter could be accepting them at the same moment
        User.lock(sitting_request.sitter)
        pets = Pet.objects.select_for_update(no_key=True).filter(sitting_requests=sitting_request)
        pets = list(pets.order_by('pk'))
        dates = (sitting_request.start_date , sitting_request.end_date)

        profile = SitterProfile.objects.filter(user=sitting_request.sitter).first()
        if profile is None:
            raise ValidationError({'detail': "you don't have a sitter profile"})
        if SittingRequest.busiest_night(sitting_request.sitter , *dates) + len(pets) > profile.max_pets:
            raise ValidationError({'detail': 'this is more pets than you can take on these dates'})
        if SittingRequest.already_booked(pets , *dates):
            raise ValidationError({'detail': 'one of the pets is already booked on these dates'})

        sitting_request.status = Status.ACCEPTED


@extend_schema_view(
    post=extend_schema(summary='Decline a sitting request that you received' , request=None , responses=SittingRequestSerializer),
)
class DeclineSittingRequestView(SittingRequestActionView):
    def change(self , sitting_request):
        self.check_can_answer(sitting_request)
        sitting_request.status = Status.DECLINED


# the owner can cancel before or after the answer , the sitter can only cancel what he accepted
@extend_schema_view(
    post=extend_schema(summary='Cancel a sitting request , until the end of its start date' , request=None
                       , responses=SittingRequestSerializer),
)
class CancelSittingRequestView(SittingRequestActionView):
    def change(self , sitting_request):
        current = sitting_request.current_status
        is_owner = sitting_request.owner_id == self.request.user.pk
        if current not in (Status.PENDING , Status.ACCEPTED):
            raise ValidationError({'detail': f'the request is already {current}'})
        if current == Status.PENDING and not is_owner:
            raise ValidationError({'detail': 'decline the request instead of cancelling it'})
        if sitting_request.start_date < today():
            raise ValidationError({'detail': 'the stay already started'})

        sitting_request.status = Status.CANCELLED
        sitting_request.cancelled_by = Side.OWNER if is_owner else Side.SITTER


# cancelling only works until the start date , after that the owner can end the stay
# it frees the remaining nights , and the sitter can't see the care sheet anymore
@extend_schema_view(
    post=extend_schema(summary='End a stay early , after your pets are back home' , request=None
                       , responses=SittingRequestSerializer),
)
class EndSittingRequestView(SittingRequestActionView):
    def change(self , sitting_request):
        if sitting_request.owner_id != self.request.user.pk:
            raise PermissionDenied('only the owner can end the stay')
        if sitting_request.status != Status.ACCEPTED:
            raise ValidationError({'detail': f"the request is {sitting_request.current_status} , only accepted ones can be ended"})
        if sitting_request.start_date >= today():
            raise ValidationError({'detail': 'cancel the request instead of ending it'})
        if sitting_request.end_date < today():
            raise ValidationError({'detail': 'the stay is already over'})

        sitting_request.status = Status.ENDED
        sitting_request.ended_on = today()
