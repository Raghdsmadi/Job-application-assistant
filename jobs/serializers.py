from django.urls import reverse
from rest_framework import serializers

from .models import FitCheck, GeneratedDocument, Job
from .services.cv_docx import TEMPLATES


class FitCheckSerializer(serializers.ModelSerializer):
    class Meta:
        model = FitCheck
        fields = [
            "id", "verdict", "method", "score", "hard_blockers", "concerns",
            "strengths", "missing_skills", "summary", "created_at",
        ]


class DocumentSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = GeneratedDocument
        fields = ["id", "kind", "template", "download_url", "text", "to_confirm", "created_at"]

    def get_download_url(self, obj):
        url = reverse("document_download", args=[obj.pk])
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url


class JobSerializer(serializers.ModelSerializer):
    latest_fit_check = FitCheckSerializer(read_only=True)
    cv_version = serializers.CharField(read_only=True)

    class Meta:
        model = Job
        fields = [
            "id", "title", "company", "location", "region", "url", "description", "verdict", "status",
            "date_applied", "notes", "cv_version", "latest_fit_check", "created_at", "updated_at",
        ]
        read_only_fields = ["verdict", "created_at", "updated_at"]


class JobIntakeSerializer(serializers.Serializer):
    url = serializers.URLField(required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    title = serializers.CharField(required=False, allow_blank=True)
    company = serializers.CharField(required=False, allow_blank=True)
    location = serializers.CharField(required=False, allow_blank=True)
    run_fit_check = serializers.BooleanField(default=True)

    def validate(self, data):
        if not data.get("url") and not data.get("description", "").strip():
            raise serializers.ValidationError("Provide the job text or a URL.")
        return data


class GenerateCVSerializer(serializers.Serializer):
    template = serializers.ChoiceField(choices=list(TEMPLATES), default="two_column")


class GenerateLetterSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["letter", "email"], default="letter")
