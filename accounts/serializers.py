from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User


class RegisterSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "phone_number")
        read_only_fields = ("id",)

    def create(self, validated_data):
        return User.objects.create_user(password=None, **validated_data)


class LoginSerializer(serializers.Serializer):
    phone_number = serializers.CharField()

    def validate(self, attrs):
        user = User.objects.filter(phone_number=attrs.get("phone_number"), is_active=True).first()
        if not user:
            raise serializers.ValidationError("User with this phone number not found")
        attrs["user"] = user
        return attrs


class LoginCodeVerifySerializer(serializers.Serializer):
    phone_number = serializers.CharField()
    code = serializers.CharField(min_length=6, max_length=6)


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()

    @staticmethod
    def for_user(user):
        refresh = RefreshToken.for_user(user)
        return {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        }
