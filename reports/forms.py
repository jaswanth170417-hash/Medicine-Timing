from io import BytesIO
from pathlib import Path
from django import forms
from PIL import Image, UnidentifiedImageError

class ReportUploadForm(forms.Form):
    title = forms.CharField(max_length=120, label="Report title")
    file = forms.FileField(label="PDF or image", help_text="PDF, JPG or PNG. Maximum 5 MB.", widget=forms.ClearableFileInput(attrs={"accept":".pdf,.jpg,.jpeg,.png"}))

    def clean_file(self):
        file = self.cleaned_data["file"]
        if not file.size or file.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Choose a nonempty file smaller than 5 MB.")
        data = file.read()
        suffix = Path(file.name).suffix.lower()
        if suffix == ".pdf" and data.startswith(b"%PDF-") and b"%%EOF" in data[-2048:]:
            file.safe_type = "application/pdf"
        elif suffix in {".jpg", ".jpeg", ".png"}:
            try:
                image = Image.open(BytesIO(data))
                if image.width * image.height > 25000000:
                    raise ValueError()
                image.verify()
                if image.format not in {"JPEG", "PNG"}:
                    raise ValueError()
                file.safe_type = "image/png" if image.format == "PNG" else "image/jpeg"
            except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
                raise forms.ValidationError("Choose a valid JPG or PNG image.")
        else:
            raise forms.ValidationError("Choose a valid PDF, JPG or PNG report.")
        file.seek(0)
        return file
