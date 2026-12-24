from django.urls import path
from . import views


urlpatterns = [
    # auth
    path('auth/register/' , views.RegisterView.as_view() , name='register'),
    path('auth/login/' , views.LoginView.as_view() , name = 'login'),
    path('auth/refresh/' , views.RefreshTokenView.as_view() , name = 'refresh_token'),
    path('auth/logout/' , views.logout_view),
    path('auth/verify-email/' , views.verify_email , name='verify-email'),
    path('auth/verify-email/resend/' , views.resend_verification_email , name='resend-verification-email'),
    path('auth/password-reset/' , views.password_reset , name='password-reset'),
    path('auth/password-reset/confirm/' , views.password_reset_confirm , name='password-reset-confirm'),
    # profiles
    path('users/' , views.UserSearchView.as_view() , name='user-search'),
    path('users/myprofile/' , views.MyProfileView.as_view() , name = 'my_profile'),
    path('users/<str:username>/' , views.UserProfileView.as_view() , name ='profile'),
    # following
    path('users/<str:username>/follow/' , views.follow_toggle , name='follow'),
    path('users/<str:username>/followers/' , views.followers_list , name='followers'),
    path('users/<str:username>/following/' , views.following_list , name='following'),

]