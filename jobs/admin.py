from django.contrib import admin

from .models import DiscoveryRun, FitCheck, GeneratedDocument, Job, SearchQuery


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
    list_display = ("title", "company", "location", "region", "source", "verdict", "status", "date_applied")
    list_filter = ("status", "verdict", "region", "source")
    search_fields = ("title", "company", "description")
    inlines = [FitCheckInline, DocumentInline]


@admin.register(SearchQuery)
class SearchQueryAdmin(admin.ModelAdmin):
    list_display = ("region", "keywords", "location", "enabled")
    list_editable = ("keywords", "location", "enabled")
    list_display_links = ("region",)


@admin.register(DiscoveryRun)
class DiscoveryRunAdmin(admin.ModelAdmin):
    list_display = ("started_at", "found", "added", "matches")
    readonly_fields = ("started_at", "found", "added", "matches", "errors")
