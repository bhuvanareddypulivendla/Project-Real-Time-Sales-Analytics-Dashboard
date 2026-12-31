"""Forms for uploading sales datasets."""

from django import forms
from django.core.exceptions import ValidationError

from .models import UploadedDataset


class DatasetUploadForm(forms.ModelForm):
    """Validate uploaded CSV and Excel files before dataset processing."""

    MAX_UPLOAD_SIZE = 10 * 1024 * 1024
    ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".pdf"}

    class Meta:
        model = UploadedDataset
        fields = ["file"]
        widgets = {
            "file": forms.ClearableFileInput(
                attrs={
                    "class": "form-control",
                    "accept": ".csv,.xlsx,.pdf",
                }
            )
        }

    def clean_file(self):
        uploaded_file = self.cleaned_data["file"]
        name = uploaded_file.name.lower()

        if not any(name.endswith(extension) for extension in self.ALLOWED_EXTENSIONS):
            raise ValidationError(
                "Only CSV (.csv), Excel (.xlsx), and PDF (.pdf) files are allowed."
            )

        if uploaded_file.size > self.MAX_UPLOAD_SIZE:
            raise ValidationError("The uploaded file exceeds the 10 MB size limit.")

        return uploaded_file
