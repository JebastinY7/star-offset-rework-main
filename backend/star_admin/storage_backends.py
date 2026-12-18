
from storages.backends.s3 import S3Storage
from django.conf import settings


class PrivateArtworkStorage(S3Storage):
    def __init__(self, **kwargs):
        super().__init__(
            bucket_name=settings.R2_PRIVATE_BUCKET,
            location="artwork",
            endpoint_url=settings.R2_ENDPOINT_URL,
            access_key=settings.R2_ACCESS_KEY_ID,
            secret_key=settings.R2_SECRET_ACCESS_KEY,
            region_name="auto",
            default_acl=None,
            querystring_auth=True,
            querystring_expire=3600,
            file_overwrite=False,
            addressing_style="path",
            signature_version="s3v4",
            **kwargs,
        )
