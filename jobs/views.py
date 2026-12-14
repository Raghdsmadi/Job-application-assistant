from django.conf import settings
from django.contrib import messages
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.db.models import Count
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from profiles.models import Profile

from .forms import CVForm, JobIntakeForm, LetterForm, TrackerForm
from . import regions
from .models import GeneratedDocument, Job
from .services import intake, workflow
from .services.jobs import create_job


def owner_only(view):
    """Require a login only when REQUIRE_LOGIN is on (e.g. when deployed)."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if settings.REQUIRE_LOGIN and not (request.user.is_authenticated and request.user.is_staff):
            return redirect_to_login(request.get_full_path())
        return view(request, *args, **kwargs)

    return wrapper


@owner_only
def job_list(request):
    """The tracker, split into Dubai / Europe / Jordan / other tabs."""
    region = request.GET.get("region", "")
    status = request.GET.get("status", "")
    in_region = Job.objects.filter(region=region) if region else Job.objects.all()
    jobs = in_region.filter(status=status) if status else in_region
    region_counts = dict(Job.objects.values_list("region").annotate(n=Count("id")))
    status_counts = dict(in_region.values_list("status").annotate(n=Count("id")))
    profile = Profile.get_active()
    return render(
        request,
        "jobs/job_list.html",
        {
            "jobs": jobs,
            "region": region,
            "status": status,
            "regions": [(value, label, region_counts.get(value, 0)) for value, label in regions.CHOICES],
            "total": sum(region_counts.values()),
            "statuses": [(value, label, status_counts.get(value, 0)) for value, label in Job.Status.choices],
            "preference": profile.region_preference(region) if profile and region else None,
            "profile": profile,
        },
    )


@owner_only
def job_new(request):
    form = JobIntakeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            job = create_job(**form.cleaned_data)
        except intake.FetchError as exc:
            form.add_error("url", str(exc))
        else:
            if Profile.get_active():
                _, llm_error = workflow.run_fit_check(job)
                if llm_error:
                    messages.warning(request, f"Used the rules-only fit check: {llm_error}")
            return redirect("job_detail", pk=job.pk)
    return render(request, "jobs/job_new.html", {"form": form})


@owner_only
def job_detail(request, pk):
    job = get_object_or_404(Job, pk=pk)
    form = TrackerForm(request.POST or None, instance=job)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saved.")
        return redirect("job_detail", pk=job.pk)
    return render(
        request,
        "jobs/job_detail.html",
        {
            "job": job,
            "form": form,
            "check": job.latest_fit_check,
            "preference": profile.region_preference(job.region) if (profile := Profile.get_active()) else None,
            "documents": job.documents.all(),
            "cv_form": CVForm(),
            "letter_form": LetterForm(),
        },
    )


@owner_only
@require_POST
def job_fit_check(request, pk):
    job = get_object_or_404(Job, pk=pk)
    try:
        _, llm_error = workflow.run_fit_check(job)
    except workflow.NoProfile as exc:
        messages.error(request, str(exc))
    else:
        if llm_error:
            messages.warning(request, f"Used the rules-only fit check: {llm_error}")
    return redirect("job_detail", pk=pk)


@owner_only
@require_POST
def job_generate_cv(request, pk):
    job = get_object_or_404(Job, pk=pk)
    form = CVForm(request.POST)
    if form.is_valid():
        try:
            workflow.generate_cv(job, form.cleaned_data["template"])
            messages.success(request, "CV generated. Check the items under it before sending.")
        except workflow.NoProfile as exc:
            messages.error(request, str(exc))
    return redirect("job_detail", pk=pk)


@owner_only
@require_POST
def job_generate_letter(request, pk):
    job = get_object_or_404(Job, pk=pk)
    form = LetterForm(request.POST)
    if form.is_valid():
        try:
            workflow.generate_cover_letter(job, form.cleaned_data["kind"])
            messages.success(request, "Draft ready. Edit it before you send it.")
        except workflow.NoProfile as exc:
            messages.error(request, str(exc))
    return redirect("job_detail", pk=pk)


@owner_only
@require_POST
def job_delete(request, pk):
    job = get_object_or_404(Job, pk=pk)
    job.delete()
    messages.success(request, f"Deleted {job}.")
    return redirect("job_list")


@owner_only
def document_download(request, pk):
    doc = get_object_or_404(GeneratedDocument, pk=pk)
    try:
        handle = doc.file.open("rb")
    except FileNotFoundError as exc:
        raise Http404("File missing") from exc
    return FileResponse(handle, as_attachment=True, filename=doc.filename)
