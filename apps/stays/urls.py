from django.urls import path
from . import views

urlpatterns = [
    path('sitting-requests/' , views.SittingRequestListView.as_view() , name='sitting-requests'),
    path('sitting-requests/<int:pk>/' , views.SittingRequestDetailView.as_view() , name='sitting-request-detail'),
    path('sitting-requests/<int:pk>/accept/' , views.AcceptSittingRequestView.as_view() , name='accept-sitting-request'),
    path('sitting-requests/<int:pk>/decline/' , views.DeclineSittingRequestView.as_view() , name='decline-sitting-request'),
    path('sitting-requests/<int:pk>/cancel/' , views.CancelSittingRequestView.as_view() , name='cancel-sitting-request'),
    path('sitting-requests/<int:pk>/handover/confirm/' , views.ConfirmHandoverView.as_view() , name='confirm-handover'),
    path('sitting-requests/<int:pk>/handover/reject/' , views.RejectHandoverView.as_view() , name='reject-handover'),
    path('sitting-requests/<int:pk>/return/confirm/' , views.ConfirmReturnView.as_view() , name='confirm-return'),
    path('sitting-requests/<int:pk>/dispute/' , views.DisputeView.as_view() , name='dispute-sitting-request'),
    path('sitting-requests/<int:pk>/check-ins/' , views.CheckInListView.as_view() , name='check-ins'),
    path('sitting-requests/<int:pk>/check-ins/<int:check_in_id>/photo/' , views.CheckInPhotoView.as_view() , name='check-in-photo'),
]
