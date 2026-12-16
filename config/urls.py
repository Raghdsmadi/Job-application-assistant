from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from jobs import api, views
from profiles.views import profile_detail

router = DefaultRouter()
router.register("jobs", api.JobViewSet)
router.register("profile", api.ProfileViewSet, basename="profile")

urlpatterns = [
    path("", views.job_list, name="job_list"),
    path("jobs/new/", views.job_new, name="job_new"),
    path("jobs/find/", views.find_jobs, name="find_jobs"),
    path("jobs/<int:pk>/", views.job_detail, name="job_detail"),
    path("jobs/<int:pk>/fit-check/", views.job_fit_check, name="job_fit_check"),
    path("jobs/<int:pk>/cv/", views.job_generate_cv, name="job_generate_cv"),
    path("jobs/<int:pk>/cover-letter/", views.job_generate_letter, name="job_generate_letter"),
    path("jobs/<int:pk>/delete/", views.job_delete, name="job_delete"),
    path("documents/<int:pk>/download/", views.document_download, name="document_download"),
    path("profile/", profile_detail, name="profile_detail"),
    path("api/", include(router.urls)),
    path("admin/", admin.site.urls),
]
