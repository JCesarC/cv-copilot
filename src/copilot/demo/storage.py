"""The CVs of the demo in a private S3 bucket, handed out as links that expire.

Only for the demo: a CV starts with the contact details, and in the demo they are fictional.
"""

from pathlib import Path
from typing import Any

BUCKET_VARIABLE = "COPILOT_DEMO_BUCKET"
LINK_SECONDS = 3600

_CONTENT_TYPES = {".pdf": "application/pdf", ".md": "text/markdown; charset=utf-8"}


class PublishError(RuntimeError):
    """A file could not be uploaded."""


class S3Files:
    def __init__(self, bucket: str, client: Any = None) -> None:
        self._bucket = bucket
        self._client = client or _create_client()

    def publish(self, path: Path) -> str:
        """Upload a file under its name and return a link to it."""
        from boto3.exceptions import Boto3Error
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            self._client.upload_file(
                str(path),
                self._bucket,
                path.name,
                ExtraArgs={"ContentType": _CONTENT_TYPES[path.suffix]},
            )
            link: str = self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": path.name},
                ExpiresIn=LINK_SECONDS,
            )
        except (BotoCoreError, ClientError, Boto3Error, OSError) as error:
            raise PublishError(
                f"the CV is stored, but {path.name} could not be uploaded: {error}"
            ) from error
        return link


def _create_client() -> Any:
    # An optional dependency (the `demo` extra): a local install does not need the AWS SDK.
    import boto3
    from botocore.config import Config

    region = boto3.session.Session().region_name
    return boto3.client(
        "s3",
        # The address of the region: the global one redirects a new bucket, and the signature of
        # the link does not survive the redirect.
        endpoint_url=f"https://s3.{region}.amazonaws.com" if region else None,
        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
    )
