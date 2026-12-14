from django.conf import settings
from django.contrib import messages
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from profiles.models import Profile

from .forms import CVForm, JobIntakeForm, LetterForm, TrackerForm
from .models import Job
from .services import intake, workflow
from .services.jobs import create_job


def owner_only(view):
    """Require a login only when REQUIRE_LOGIN is on (e.g. when deployed)."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if settings.REQUIRE_LOGIN and not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        return view(request, *args, **kwargs)

    return wrapper


@owner_only
def job_list(request):
    jobs = Job.objects.all()
    status = request.GET.get("status")
    if status:
        jobs = jobs.filter(status=status)
    counts = dict(Job.objects.values_list("status").annotate(n=Count("id")))
    return render(
        request,
        "jobs/job_list.html",
        {
            "jobs": jobs,
            "status": status,
            "statuses": [(value, label, counts.get(value, 0)) for value, label in Job.Status.choices],
            "profile": Profile.get_active(),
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
