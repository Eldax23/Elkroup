"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path , include
from django.views.generic import TemplateView
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView , SpectacularSwaggerView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('chat-test/', TemplateView.as_view(template_name='chat_tester.html'), name='chat-test'),
    # opened from the links in the emails , until the frontend has its own pages
    path('verify-email', TemplateView.as_view(template_name='verify_email.html'), name='verify-email-page'),
    path('reset-password', TemplateView.as_view(template_name='reset_password.html'), name='reset-password-page'),
    path('requests/<int:pk>', TemplateView.as_view(template_name='request.html'), name='request-page'),
    # the api docs
    path('api/schema/' , SpectacularAPIView.as_view() , name='schema'),
    path('api/docs/' , SpectacularSwaggerView.as_view(url_name='schema') , name='docs'),
    path('api/' , include('apps.users.urls')),
    path('api/' , include('apps.posts.urls')),
    path('api/' , include('apps.chat.urls')),
    path('api/' , include('apps.pets.urls')),
    path('api/' , include('apps.sitters.urls')),
    path('api/' , include('apps.stays.urls')),
    path('api/' , include('apps.notifications.urls'))
]

# serve the uploaded files (only works when DEBUG is True)
urlpatterns += static(settings.MEDIA_URL , document_root=settings.MEDIA_ROOT)
