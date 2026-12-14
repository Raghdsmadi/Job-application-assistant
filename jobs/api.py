from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from profiles.models import Profile
from profiles.serializers import ProfileSerializer

from .models import Job
from .serializers import (
    DocumentSerializer,
    FitCheckSerializer,
    GenerateCVSerializer,
    GenerateLetterSerializer,
    JobIntakeSerializer,
    JobSerializer,
)
from .services import intake, workflow
from .services.jobs import create_job


class JobViewSet(viewsets.ModelViewSet):
    """Jobs and their tracker fields. POST takes a URL and/or pasted text."""

    queryset = Job.objects.all()
    serializer_class = JobSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        for field in ("status", "verdict", "region"):
            if value := self.request.query_params.get(field):
                qs = qs.filter(**{field: value})
        return qs

    def create(self, request, *args, **kwargs):
        intake_data = JobIntakeSerializer(data=request.data)
        intake_data.is_valid(raise_exception=True)
        data = dict(intake_data.validated_data)
        run_check = data.pop("run_fit_check")
        try:
            job = create_job(**data)
        except intake.FetchError as exc:
            return Response({"url": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        if run_check and Profile.get_active():
            workflow.run_fit_check(job)
        return Response(JobSerializer(job, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="fit-check")
    def fit_check(self, request, pk=None):
        job = self.get_object()
        try:
            check, llm_error = workflow.run_fit_check(job)
        except workflow.NoProfile as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        body = FitCheckSerializer(check).data
        body["llm_error"] = llm_error
        return Response(body, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="cv")
    def generate_cv(self, request, pk=None):
        job = self.get_object()
        params = GenerateCVSerializer(data=request.data)
        params.is_valid(raise_exception=True)
        try:
            doc = workflow.generate_cv(job, params.validated_data["template"])
        except workflow.NoProfile as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(DocumentSerializer(doc, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="cover-letter")
    def generate_letter(self, request, pk=None):
        job = self.get_object()
        params = GenerateLetterSerializer(data=request.data)
        params.is_valid(raise_exception=True)
        try:
            doc = workflow.generate_cover_letter(job, params.validated_data["kind"])
        except workflow.NoProfile as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(DocumentSerializer(doc, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def documents(self, request, pk=None):
        job = self.get_object()
        return Response(DocumentSerializer(job.documents.all(), many=True, context={"request": request}).data)


class ProfileViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Read-only view of the profile; edit it in the admin."""

    serializer_class = ProfileSerializer

    def get_queryset(self):
        return Profile.objects.order_by("id")[:1]
