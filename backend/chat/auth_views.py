from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.middleware.csrf import get_token
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class CredentialsSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(min_length=1, max_length=128, trim_whitespace=False, write_only=True)


class RegistrationSerializer(CredentialsSerializer):
    password = serializers.CharField(min_length=8, max_length=128, trim_whitespace=False, write_only=True)

    def validate_password(self, value):
        try:
            validate_password(value)
        except ValidationError as exc:
            raise serializers.ValidationError("Choose a stronger password that is not commonly used.") from exc
        return value


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


@method_decorator(csrf_protect, name="dispatch")
class RegistrationView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"error": "Enter a valid email and a password with at least 8 characters."}, status=status.HTTP_400_BAD_REQUEST)
        email = serializer.validated_data["email"].strip().lower()
        if User.objects.filter(username__iexact=email).exists():
            return Response({"error": "An account with this email already exists."}, status=status.HTTP_409_CONFLICT)
        user = User.objects.create_user(username=email, email=email, password=serializer.validated_data["password"])
        login(request, user)
        return Response({"authenticated": True, "user": {"email": user.email}}, status=status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = CredentialsSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"error": "Enter a valid email and password."}, status=status.HTTP_400_BAD_REQUEST)
        email = serializer.validated_data["email"].strip().lower()
        user = authenticate(request, username=email, password=serializer.validated_data["password"])
        if user is None:
            return Response({"error": "Email or password is incorrect."}, status=status.HTTP_401_UNAUTHORIZED)
        login(request, user)
        return Response({"authenticated": True, "user": {"email": user.email}})


class CurrentUserView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if not request.user.is_authenticated:
            return Response({"authenticated": False}, status=status.HTTP_200_OK)
        return Response({"authenticated": True, "user": {"email": request.user.email}})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response({"authenticated": False})
