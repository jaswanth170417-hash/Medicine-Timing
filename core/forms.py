from django import forms

class PhotoField(forms.ImageField):
    def clean(self, data, initial=None):
        photo = super().clean(data, initial)
        if photo and (photo.size > 5 * 1024 * 1024 or photo.image.format not in {"JPEG", "PNG", "WEBP"}):
            raise forms.ValidationError("Use a JPEG, PNG or WebP image up to 5 MB.")
        return photo

def store_photo(bucket, user, photo):
    from io import BytesIO
    from django.core.files.base import ContentFile
    from PIL import Image, ImageOps
    from core.storage import save

    image = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
    image.thumbnail((1600, 1600))
    output = BytesIO()
    image.save(output, "JPEG", quality=88)
    return save(bucket, user.pk, ContentFile(output.getvalue()), "jpg", "image/jpeg")
