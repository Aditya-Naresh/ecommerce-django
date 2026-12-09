"""Image field that uses Cloudinary when configured and local MEDIA storage otherwise."""

import cloudinary
from cloudinary.models import CloudinaryField
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import UploadedFile

LOCAL_PREFIX = "local/"


def cloudinary_configured() -> bool:
    cfg = cloudinary.config()
    return bool(cfg.api_key and cfg.api_secret)


class LocalImage(str):
    """A locally stored image; quacks like a CloudinaryResource for templates (``.url``)."""

    @property
    def path(self):
        return self[len(LOCAL_PREFIX):]

    @property
    def url(self):
        return default_storage.url(self.path)


class ImageField(CloudinaryField):
    def _wrap(self, value):
        if isinstance(value, str) and value.startswith(LOCAL_PREFIX):
            return LocalImage(value)
        return None

    def from_db_value(self, value, *args, **kwargs):
        if not value:
            return value
        return self._wrap(value) or super().from_db_value(value, *args, **kwargs)

    def to_python(self, value):
        return self._wrap(value) or super().to_python(value)

    def pre_save(self, model_instance, add):
        value = getattr(model_instance, self.attname)
        if isinstance(value, UploadedFile) and not cloudinary_configured():
            if hasattr(value, "seekable") and value.seekable():
                value.seek(0)
            name = default_storage.save(f"uploads/{model_instance._meta.model_name}/{value.name}", value)
            local = LocalImage(LOCAL_PREFIX + name)
            setattr(model_instance, self.attname, local)
            return str(local)
        return super().pre_save(model_instance, add)

    def get_prep_value(self, value):
        if isinstance(value, LocalImage):
            return str(value)
        return super().get_prep_value(value)
