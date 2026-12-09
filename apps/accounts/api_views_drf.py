from django.contrib.auth import get_user_model, logout, update_session_auth_hash
from django.db import transaction
from rest_framework import generics, permissions, status
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.views import APIView

from .api_serializers import (
    GoogleOAuthSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    ProfileSerializer,
    RegisterSerializer,
)
from .forms import generate_internal_username
from .models import Profile
from .oauth import (
    GoogleOAuthConfigurationError,
    GoogleOAuthError,
    verify_google_access_token,
    verify_google_id_token,
)

User = get_user_model()


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            ProfileSerializer(user.profile, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        token, _ = Token.objects.get_or_create(user=serializer.validated_data['user'])
        return Response({'token': token.key})


class GoogleOAuthView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = GoogleOAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        id_token = serializer.validated_data['id_token']
        access_token = serializer.validated_data['access_token']
        location = serializer.validated_data['location']

        try:
            if id_token:
                identity = verify_google_id_token(id_token)
            else:
                identity = verify_google_access_token(access_token)
        except GoogleOAuthConfigurationError as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except GoogleOAuthError as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            user = (
                User.objects.filter(email__iexact=identity.email)
                .order_by('pk')
                .first()
            )
            created = False
            if user is not None:
                if not user.is_active:
                    return Response(
                        {'detail': 'Akun ini tidak aktif.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                profile, _ = Profile.objects.get_or_create(user=user)
            else:
                created = True
                user = User(
                    username=generate_internal_username(identity.full_name),
                    first_name=identity.full_name[:150],
                    email=identity.email,
                )
                user.set_unusable_password()
                user.save()
                profile, _ = Profile.objects.get_or_create(user=user)
                profile.display_name = identity.full_name[:60]
                profile.full_name = identity.full_name[:120]
                if location:
                    profile.location = location[:80]
                profile.save()

            token, _ = Token.objects.get_or_create(user=user)

        return Response(
            {
                'token': token.key,
                'created': created,
                'profile': ProfileSerializer(profile, context={'request': request}).data,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProfileView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ProfileSerializer

    def get_object(self):
        profile, _ = Profile.objects.get_or_create(user=self.request.user)
        self.check_object_permissions(self.request, profile)
        return profile


class PasswordChangeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(
            data=request.data, context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])
        update_session_auth_hash(request._request, user)
        return Response({'detail': 'Password berhasil diubah.'})
