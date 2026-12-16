from django import forms

from .models import Job
from .services.cv_docx import TEMPLATES


class JobIntakeForm(forms.Form):
    url = forms.URLField(required=False, label="Job link", assume_scheme="https")
    description = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"rows": 14}), label="Job post text"
    )
    title = forms.CharField(required=False, max_length=200)
    company = forms.CharField(required=False, max_length=200)
    location = forms.CharField(required=False, max_length=200)

    def clean(self):
        data = super().clean()
        if not data.get("url") and not data.get("description", "").strip():
            raise forms.ValidationError("Paste the job text or a link to the post.")
        return data


class TrackerForm(forms.ModelForm):
    class Meta:
        model = Job
        fields = ["title", "company", "location", "region", "url", "status", "date_applied", "notes", "description"]
        widgets = {
            "date_applied": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 4}),
            "description": forms.Textarea(attrs={"rows": 10}),
        }


class CVForm(forms.Form):
    template = forms.ChoiceField(choices=list(TEMPLATES.items()), initial="two_column")


class LetterForm(forms.Form):
    kind = forms.ChoiceField(choices=[("letter", "Cover letter"), ("email", "Application email")])
