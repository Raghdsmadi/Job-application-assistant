from django.shortcuts import render

from jobs.views import owner_only

from .models import Profile


@owner_only
def profile_detail(request):
    profile = Profile.get_active()
    return render(
        request,
        "profiles/profile_detail.html",
        {"profile": profile, "unconfirmed": profile.unconfirmed_facts() if profile else []},
    )
