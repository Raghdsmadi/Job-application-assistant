from rest_framework import serializers

from .models import Credential, Experience, ExperienceBullet, Fact, Language, Profile, RegionPreference, SkillGroup


class SkillGroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = SkillGroup
        fields = ["id", "name", "skills", "confirmed"]


class BulletSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExperienceBullet
        fields = ["id", "text", "keywords", "confirmed"]


class ExperienceSerializer(serializers.ModelSerializer):
    bullets = BulletSerializer(many=True, read_only=True)

    class Meta:
        model = Experience
        fields = ["id", "title", "company", "location", "start", "end", "description", "confirmed", "bullets"]


class CredentialSerializer(serializers.ModelSerializer):
    class Meta:
        model = Credential
        fields = ["id", "kind", "name", "issuer", "date", "details", "confirmed"]


class LanguageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Language
        fields = ["id", "name", "level", "confirmed"]


class FactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Fact
        fields = ["id", "key", "value", "confirmed"]


class RegionPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = RegionPreference
        fields = ["id", "region", "needs_visa", "salary_min", "salary_max", "currency", "period", "notes", "confirmed"]


class ProfileSerializer(serializers.ModelSerializer):
    regions = RegionPreferenceSerializer(many=True, read_only=True)
    skill_groups = SkillGroupSerializer(many=True, read_only=True)
    experiences = ExperienceSerializer(many=True, read_only=True)
    credentials = CredentialSerializer(many=True, read_only=True)
    languages = LanguageSerializer(many=True, read_only=True)
    facts = FactSerializer(many=True, read_only=True)
    unconfirmed = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        exclude = []
        read_only_fields = ["updated_at"]

    def get_unconfirmed(self, obj):
        return obj.unconfirmed_facts()
