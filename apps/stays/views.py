from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema , extend_schema_view
from rest_framework import generics , status
from rest_framework.exceptions import PermissionDenied , ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.notifications.models import Notification
from apps.pets.models import Pet
from apps.sitters.models import SitterProfile
from apps.users.models import User
from .models import CheckIn , SittingRequest , today
from .pagination import CheckInPagination , SittingRequestPagination
from .serializers import (
    CheckInSerializer , DisputeSerializer , SendSittingRequestSerializer , SittingRequestFilterSerializer , SittingRequestSerializer
)
from .throttles import SendRequestThrottle , StayActionThrottle

Status = SittingRequest.Status
Side = SittingRequest.Side
Kind = Notification.Kind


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

    # only for sending
    def get_throttles(self):
        return [SendRequestThrottle()] if self.request.method == 'POST' else []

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
        sitting_request = serializer.save()
        Notification.send(sitting_request.sitter , Kind.REQUEST_RECEIVED , sitting_request , request.user)
        return Response(self.get_serializer(sitting_request).data , status=status.HTTP_201_CREATED)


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
    throttle_classes = [StayActionThrottle]
    # what the other side is told
    kind = None

    @transaction.atomic
    def post(self , request , pk):
        # locked , so accepting and cancelling at the same time can't both work
        sitting_requests = SittingRequest.objects.of_user(request.user).select_for_update(no_key=True)
        sitting_request = get_object_or_404(sitting_requests , pk=pk)
        self.change(sitting_request)
        sitting_request.save()
        Notification.send(sitting_request.other_side(request.user) , self.kind , sitting_request , request.user)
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
    kind = Kind.REQUEST_ACCEPTED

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
    kind = Kind.REQUEST_DECLINED

    def change(self , sitting_request):
        self.check_can_answer(sitting_request)
        sitting_request.status = Status.DECLINED


# the owner can cancel before or after the answer , the sitter can only cancel what he accepted
@extend_schema_view(
    post=extend_schema(summary='Cancel a sitting request , until the handover is confirmed' , request=None
                       , responses=SittingRequestSerializer),
)
class CancelSittingRequestView(SittingRequestActionView):
    kind = Kind.REQUEST_CANCELLED

    def change(self , sitting_request):
        current = sitting_request.current_status
        side = sitting_request.side_of(self.request.user)
        if current not in (Status.PENDING , Status.ACCEPTED):
            raise ValidationError({'detail': f"the request can't be cancelled , it's {current}"})
        if current == Status.PENDING and side == Side.SITTER:
            raise ValidationError({'detail': 'decline the request instead of cancelling it'})
        # the pets could be with the sitter , so he still needs their care sheet
        if sitting_request.handed_over_at:
            raise ValidationError({'detail': 'the handover was confirmed , reject it first if it didn\'t happen'})

        sitting_request.status = Status.CANCELLED
        sitting_request.cancelled_by = side


# each side confirms that the sitter took the pets , the stay starts after both do it
# or 24 hours after the first one , if the other doesn't reject it
@extend_schema_view(
    post=extend_schema(summary='Confirm that the pets were handed over to the sitter , from the start date' , request=None
                       , responses=SittingRequestSerializer),
)
class ConfirmHandoverView(SittingRequestActionView):
    kind = Kind.HANDOVER_CONFIRMED

    def change(self , sitting_request):
        side = sitting_request.side_of(self.request.user)
        if sitting_request.current_status != Status.ACCEPTED:
            raise ValidationError({'detail': f"the handover can't be confirmed , the request is {sitting_request.current_status}"})
        if sitting_request.start_date > today():
            raise ValidationError({'detail': "the stay didn't start yet"})
        if sitting_request.confirmed_handover(side):
            raise ValidationError({'detail': 'you already confirmed it'})

        sitting_request.confirm_handover(side)


# either side , so the one who confirmed by mistake can undo it too
# rejecting what the other side confirmed becomes a dispute if it's too late to confirm it again
@extend_schema_view(
    post=extend_schema(summary="Say that the handover didn't happen , before it's confirmed by both sides or 24 hours pass"
                       , request=None , responses=SittingRequestSerializer),
)
class RejectHandoverView(SittingRequestActionView):
    kind = Kind.HANDOVER_REJECTED

    def change(self , sitting_request):
        if sitting_request.current_status != Status.ACCEPTED or not sitting_request.handed_over_at:
            raise ValidationError({'detail': 'there is no handover waiting for a confirmation'})

        sitting_request.reject_handover(sitting_request.side_of(self.request.user))
        # it can also become a problem , or cancel the request
        others = {Status.DISPUTED: Kind.PROBLEM_REPORTED , Status.CANCELLED: Kind.REQUEST_CANCELLED}
        self.kind = others.get(sitting_request.status , self.kind)


# can be before the last day or after it
# when the owner confirms , the nights are free again and the sitter can't see the care sheet anymore
@extend_schema_view(
    post=extend_schema(summary='Confirm that the pets are back home , the stay is over after both sides do it or 48 hours pass'
                       , request=None , responses=SittingRequestSerializer),
)
class ConfirmReturnView(SittingRequestActionView):
    kind = Kind.RETURN_CONFIRMED

    def change(self , sitting_request):
        current = sitting_request.current_status
        # the pets can come back while the handover still waits for the other side
        handed_over = current == Status.ACCEPTED and sitting_request.handed_over_at
        if current not in (Status.IN_PROGRESS , Status.DISPUTED) and not handed_over:
            raise ValidationError({'detail': f"the return can't be confirmed , the request is {current}"})
        side = sitting_request.side_of(self.request.user)
        if sitting_request.confirmed_return(side):
            raise ValidationError({'detail': 'you already confirmed it'})

        sitting_request.confirm_return(side)


# the stay stops here until an admin closes it
@extend_schema_view(
    post=extend_schema(summary='Report a problem after the handover , before the return is confirmed by both sides or 48 hours pass'
                       , request=DisputeSerializer , responses=SittingRequestSerializer),
)
class DisputeView(SittingRequestActionView):
    kind = Kind.PROBLEM_REPORTED

    def change(self , sitting_request):
        current = sitting_request.current_status
        # the pets can already be with the sitter while the handover waits for the other side
        handed_over = current == Status.ACCEPTED and sitting_request.handed_over_at
        if current != Status.IN_PROGRESS and not handed_over:
            raise ValidationError({'detail': f"only a stay in progress can be reported , this one is {current}"})
        serializer = DisputeSerializer(data=self.request.data)
        serializer.is_valid(raise_exception=True)

        sitting_request.dispute(sitting_request.side_of(self.request.user) , serializer.validated_data['reason'])


# the sitter sends them , and both sides can see them
@extend_schema_view(
    get=extend_schema(summary='List the check-ins of a stay , newest first , with the days that were missed'),
    post=extend_schema(summary='Send a check-in while the pets are with you , at most 10 a day'
                       , request={'multipart/form-data': CheckInSerializer}),
)
class CheckInListView(generics.ListCreateAPIView):
    serializer_class = CheckInSerializer
    pagination_class = CheckInPagination

    def get_stay(self , stays):
        return get_object_or_404(stays.of_user(self.request.user) , pk=self.kwargs['pk'])

    def get_queryset(self):
        return CheckIn.objects.filter(sitting_request=self.kwargs['pk'])

    def list(self , request , *args , **kwargs):
        stay = self.get_stay(SittingRequest.objects)
        response = super().list(request , *args , **kwargs)
        response.data['missed_days'] = stay.missed_check_ins()
        return response

    def check_can_send(self , stay):
        if stay.sitter_id != self.request.user.pk:
            raise PermissionDenied('only the sitter can send check-ins')
        if not stay.can_check_in:
            raise ValidationError({'detail': 'check-ins can only be sent while the pets are with you'})
        if stay.check_ins.filter(day=today()).count() >= CheckIn.DAILY_LIMIT:
            raise ValidationError({'detail': f"you can't send more than {CheckIn.DAILY_LIMIT} check-ins a day"})

    # checked before reading the photo too , because cleaning a large one is slow
    def create(self , request , *args , **kwargs):
        self.check_can_send(self.get_stay(SittingRequest.objects))
        return super().create(request , *args , **kwargs)

    @transaction.atomic
    def perform_create(self , serializer):
        # locked , so it can't be sent while the return is being confirmed , or pass the limit
        stay = self.get_stay(SittingRequest.objects.select_for_update(no_key=True))
        self.check_can_send(stay)
        serializer.save(sitting_request=stay)
        Notification.send(stay.owner , Kind.CHECK_IN_SENT , stay , self.request.user)


# also used by the admin pages , the caller has to check who is asking
def check_in_photo_response(check_in):
    # the photos are always saved with one of these extensions : jpeg , png or webp
    file_type = check_in.photo.name.rsplit('.' , 1)[-1]
    response = FileResponse(check_in.photo.open() , content_type=f'image/{file_type}')
    # so a proxy doesn't keep a copy and show it to someone else
    response['Cache-Control'] = 'private'
    return response


class CheckInPhotoView(APIView):
    # the client can ask for an image , and rest framework would refuse because it only knows json
    def perform_content_negotiation(self , request , force=False):
        return super().perform_content_negotiation(request , force=True)

    @extend_schema(summary='Get the photo of a check-in , only for the owner and the sitter'
                   , responses={(200 , 'image/*'): OpenApiTypes.BINARY})
    def get(self , request , pk , check_in_id):
        stays = SittingRequest.objects.of_user(request.user)
        return check_in_photo_response(get_object_or_404(CheckIn , pk=check_in_id , sitting_request=pk , sitting_request__in=stays))
