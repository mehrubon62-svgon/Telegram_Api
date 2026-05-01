from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import LoginVerifyView, LoginView, RegisterView

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("login/verify/", LoginVerifyView.as_view(), name="login_verify"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
]
