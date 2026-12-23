from django.urls import path
from . import views

urlpatterns = [
    path('sitting-requests/' , views.SittingRequestListView.as_view() , name='sitting-requests'),
    path('sitting-requests/<int:pk>/' , views.SittingRequestDetailView.as_view() , name='sitting-request-detail'),
    path('sitting-requests/<int:pk>/accept/' , views.AcceptSittingRequestView.as_view() , name='accept-sitting-request'),
    path('sitting-requests/<int:pk>/decline/' , views.DeclineSittingRequestView.as_view() , name='decline-sitting-request'),
    path('sitting-requests/<int:pk>/cancel/' , views.CancelSittingRequestView.as_view() , name='cancel-sitting-request'),
    path('sitting-requests/<int:pk>/end/' , views.EndSittingRequestView.as_view() , name='end-sitting-request'),
]
