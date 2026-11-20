"""The committed OpenAPI document matches the code."""

from __future__ import annotations

from cue_api.openapi import OUTPUT, render


def test_committed_openapi_document_is_current():
    assert OUTPUT.read_text("utf-8") == render(), "run: python -m cue_api.openapi"


def test_every_operation_documents_the_error_shape():
    import json

    paths = json.loads(render())["paths"]
    assert "/api/jobs/{job_id}/frames/{n}" in paths
    for path, operations in paths.items():
        for method, operation in operations.items():
            assert "404" in operation["responses"], f"{method} {path}"
