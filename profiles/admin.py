from django.contrib import admin

from .models import Credential, Experience, ExperienceBullet, Fact, Language, Profile, RegionPreference, SkillGroup


class SkillGroupInline(admin.TabularInline):
    model = SkillGroup
    extra = 0


class CredentialInline(admin.TabularInline):
    model = Credential
    extra = 0


class LanguageInline(admin.TabularInline):
    model = Language
    extra = 0


class RegionInline(admin.TabularInline):
    model = RegionPreference
    extra = 0


class FactInline(admin.TabularInline):
    model = Fact
    extra = 0


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    inlines = [RegionInline, SkillGroupInline, CredentialInline, LanguageInline, FactInline]


class BulletInline(admin.TabularInline):
    model = ExperienceBullet
    extra = 0


@admin.register(Experience)
class ExperienceAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "start", "end", "confirmed")
    inlines = [BulletInline]
