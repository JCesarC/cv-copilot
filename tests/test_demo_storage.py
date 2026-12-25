"""The upload of the demo files, without calling AWS."""

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import boto3
import pytest
from botocore.config import Config

from copilot.demo.storage import LINK_SECONDS, PublishError, S3Files


class Uploads:
    """An S3 client that signs links as the real one does, and keeps what is uploaded."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.types: list[str] = []
        self._signer = boto3.client(
            "s3",
            region_name="us-east-1",
            aws_access_key_id="test",
            aws_secret_access_key="test",
            config=Config(signature_version="s3v4"),
        )

    def upload_file(self, path: str, bucket: str, key: str, ExtraArgs: dict[str, str]) -> None:
        self.files[f"{bucket}/{key}"] = Path(path).read_bytes()
        self.types.append(ExtraArgs["ContentType"])

    def generate_presigned_url(self, *args: object, **kwargs: object) -> str:
        return str(self._signer.generate_presigned_url(*args, **kwargs))


def test_a_file_is_uploaded_and_linked_for_a_limited_time(tmp_path: Path) -> None:
    path = tmp_path / "cv.pdf"
    path.write_bytes(b"%PDF")
    client = Uploads()

    link = S3Files("demo-bucket", client).publish(path)

    assert client.files == {"demo-bucket/cv.pdf": b"%PDF"}
    assert client.types == ["application/pdf"]
    query = parse_qs(urlsplit(link).query)
    assert query["X-Amz-Expires"] == [str(LINK_SECONDS)]
    assert "X-Amz-Signature" in query


def test_a_failed_upload_is_an_error_that_can_be_shown(tmp_path: Path) -> None:
    with pytest.raises(PublishError, match=r"missing\.pdf could not be uploaded"):
        S3Files("demo-bucket", Uploads()).publish(tmp_path / "missing.pdf")
