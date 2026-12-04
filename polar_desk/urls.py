from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from desk.forms import StyledAuthenticationForm

admin.site.site_header = 'Polar Desk Administration'
admin.site.site_title = 'Polar Desk'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('login/', auth_views.LoginView.as_view(template_name='registration/login.html', authentication_form=StyledAuthenticationForm, redirect_authenticated_user=True), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('', include('desk.urls')),
]
