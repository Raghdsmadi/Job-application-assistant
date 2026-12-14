from django.contrib import admin

from .models import FitCheck, GeneratedDocument, Job


class FitCheckInline(admin.TabularInline):
    model = FitCheck
    extra = 0
    readonly_fields = ("verdict", "method", "score", "created_at")
    fields = readonly_fields


class DocumentInline(admin.TabularInline):
    model = GeneratedDocument
    extra = 0
    fields = ("kind", "template", "file", "created_at")
    readonly_fields = ("created_at",)


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "location", "verdict", "status", "date_applied")
    list_filter = ("status", "verdict")
    search_fields = ("title", "company", "description")
    inlines = [FitCheckInline, DocumentInline]
