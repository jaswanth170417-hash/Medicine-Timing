from io import BytesIO

from django import forms
from PIL import Image, ImageOps, UnidentifiedImageError

PHOTO_FORMATS = ("JPEG", "PNG", "WEBP")


class PhotoField(forms.ImageField):
    def to_python(self, data):
        # Avoid Django ImageField's unrestricted decoder autodetection. The
        # actual format, not the filename or MIME header, controls acceptance.
        photo = forms.FileField.to_python(self, data)
        if photo is None:
            return None
        if photo.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Use a photograph up to 5 MB.")
        try:
            stream = photo.file
            stream.seek(0)
            image = Image.open(stream, formats=PHOTO_FORMATS)
            if image.width * image.height > 25_000_000:
                raise forms.ValidationError("Choose a photograph up to 25 megapixels.")
            image.verify()
            photo.image = image
            photo.content_type = Image.MIME.get(image.format)
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise forms.ValidationError("Use a valid JPEG, PNG or WebP image.") from None
        finally:
            photo.seek(0)
        return photo


def store_photo(bucket, user, photo):
    from django.core.files.base import ContentFile
    from core.storage import save

    photo.seek(0)
    with Image.open(photo, formats=PHOTO_FORMATS) as decoded:
        image = ImageOps.exif_transpose(decoded).convert("RGB")
    image.thumbnail((1600, 1600))
    output = BytesIO()
    image.save(output, "JPEG", quality=88)
    return save(bucket, user.pk, ContentFile(output.getvalue()), "jpg", "image/jpeg")
