from django.contrib.auth import authenticate
from django.db import connection
from django.db.models import Count
from django.db.utils import OperationalError, ProgrammingError
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from assets.audit import AuditedModelViewSetMixin

from .models import AccessToken, Department, User
from .serializers import DepartmentSerializer, PersonSerializer, UserSerializer


@api_view(["POST"])
@authentication_classes([])  # a stale token in the client must not block logging in
@permission_classes([AllowAny])
def login(request):
    username = request.data.get("username", "")
    password = request.data.get("password", "")
    try:
        user = authenticate(request, username=username, password=password)
        if user is None or not user.is_active:
            return Response({"detail": "Invalid username or password."}, status=status.HTTP_400_BAD_REQUEST)
        token = AccessToken.objects.create(user=user)  # a fresh token per sign-in
    except (OperationalError, ProgrammingError):
        return Response(
            {"detail": "The database is temporarily unavailable. Please try again in a moment."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response({"token": token.key, "user": UserSerializer(user).data})


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    """Liveness plus a real database ping — `/api/survey/form/` does not touch the database."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except (OperationalError, ProgrammingError) as exc:
        return Response({"ok": False, "error": type(exc).__name__}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({"ok": True})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    return Response(UserSerializer(request.user).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout(request):
    # End only this session; other devices signed in to the same account stay signed in.
    if isinstance(request.auth, AccessToken):
        request.auth.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


class DepartmentViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = DepartmentSerializer
    audit_entity = "department"

    def get_queryset(self):
        return Department.objects.annotate(asset_count=Count("assets", distinct=True)).order_by("name")


class PersonViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PersonSerializer

    def get_queryset(self):
        return (
            User.objects.filter(is_active=True)
            .select_related("department")
            .annotate(asset_count=Count("assigned_assets", distinct=True))
            .order_by("first_name", "last_name", "username")
        )
