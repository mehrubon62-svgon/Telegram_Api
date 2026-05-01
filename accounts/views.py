import random
from datetime import timedelta

from django.utils import timezone
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import LoginCode, User
from .serializers import LoginCodeVerifySerializer, LoginSerializer, RegisterSerializer, TokenPairSerializer

REGISTER_EXAMPLE = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    required=["phone_number"],
    properties={
        "phone_number": openapi.Schema(type=openapi.TYPE_STRING, example="+992900000001"),
    },
)

LOGIN_EXAMPLE = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    required=["phone_number"],
    properties={
        "phone_number": openapi.Schema(type=openapi.TYPE_STRING, example="+992900000001"),
    },
)

LOGIN_VERIFY_EXAMPLE = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    required=["phone_number", "code"],
    properties={
        "phone_number": openapi.Schema(type=openapi.TYPE_STRING, example="+992900000001"),
        "code": openapi.Schema(type=openapi.TYPE_STRING, example="482913"),
    },
)


class RegisterView(generics.CreateAPIView):
    """Регистрация пользователя по номеру телефона и паролю."""
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]

    @swagger_auto_schema(request_body=REGISTER_EXAMPLE, responses={201: "User registered"})
    def create(self, request, *args, **kwargs):
        """Создает пользователя только по номеру телефона."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response({"user": RegisterSerializer(user).data}, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    """Первый шаг входа: запрос одноразового кода по номеру телефона."""
    permission_classes = [permissions.AllowAny]

    @swagger_auto_schema(request_body=LOGIN_EXAMPLE, responses={200: "One-time verification code"})
    def post(self, request):
        """Проверяет номер телефона и выдает одноразовый код для второго шага входа."""
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]

        LoginCode.objects.filter(user=user, is_used=False).update(is_used=True)
        code_value = f"{random.randint(0, 999999):06d}"
        login_code = LoginCode.objects.create(
            user=user,
            code=code_value,
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        return Response(
            {
                "detail": "Verification code generated",
                "phone_number": user.phone_number,
                "code": login_code.code,
                "expires_in_seconds": 300,
            }
        )


class LoginVerifyView(APIView):
    """Подтверждение входа кодом и выдача JWT токенов."""
    permission_classes = [permissions.AllowAny]

    @swagger_auto_schema(request_body=LOGIN_VERIFY_EXAMPLE, responses={200: "JWT tokens"})
    def post(self, request):
        """Проверяет код из login и выдает access/refresh токены."""
        serializer = LoginCodeVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        phone_number = serializer.validated_data["phone_number"]
        code = serializer.validated_data["code"]
        user = User.objects.filter(phone_number=phone_number).first()
        if not user:
            return Response({"detail": "Invalid phone number or code"}, status=status.HTTP_400_BAD_REQUEST)

        login_code = LoginCode.objects.filter(user=user, is_used=False).first()
        if not login_code:
            return Response({"detail": "No active code. Run login first."}, status=status.HTTP_400_BAD_REQUEST)

        if login_code.expires_at < timezone.now():
            login_code.is_used = True
            login_code.save(update_fields=["is_used"])
            return Response({"detail": "Code expired. Run login again."}, status=status.HTTP_400_BAD_REQUEST)

        if login_code.code != code:
            login_code.attempts += 1
            if login_code.attempts >= 5:
                login_code.is_used = True
            login_code.save(update_fields=["attempts", "is_used"])
            return Response({"detail": "Invalid phone number or code"}, status=status.HTTP_400_BAD_REQUEST)

        login_code.is_used = True
        login_code.save(update_fields=["is_used"])
        return Response({"tokens": TokenPairSerializer.for_user(user)})
