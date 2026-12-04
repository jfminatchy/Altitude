# SPDX-License-Identifier: AGPL-3.0-only
"""Dépôt des fichiers dans le stockage de Plane (S3 ou MinIO), via sa classe S3Storage."""

import io

from plane.settings.storage import S3Storage

# Durée de validité d'un lien de téléchargement (le fichier, lui, reste jusqu'à son expiration).
LINK_SECONDS = 15 * 60


def upload(key: str, content: bytes, content_type: str) -> bool:
    return S3Storage().upload_file(io.BytesIO(content), key, content_type=content_type, extra_args={})


def download_url(key: str, file_name: str, request=None) -> str | None:
    return S3Storage(request=request).generate_presigned_url(
        key, expiration=LINK_SECONDS, disposition="attachment", filename=file_name
    )


def delete(keys: list[str]) -> bool:
    if not keys:
        return True
    return S3Storage().delete_files(keys)
