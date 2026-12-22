from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class ArtifactKind(str, Enum):
    PRODUCT_XLSX = "product_xlsx"
    PRODUCT_PDF = "product_pdf"
    SEARCH_RESULTS = "search_results"
    REPO_SNAPSHOT = "repo_snapshot"
    SECURITY_REPORT = "security_report"
    INDEXED_TEXT = "indexed_text"
    SUMMARY_DRAFT = "summary_draft"
    VALIDATION_REPORT = "validation_report"
    DELIVERY_MANIFEST = "delivery_manifest"


class ArtifactStatus(str, Enum):
    DRAFT = "draft"
    VERIFIED = "verified"
    REJECTED = "rejected"


@dataclass(frozen=True)
class Artifact:
    id: str
    content_hash: str
    kind: ArtifactKind
    producer_task_id: str
    inputs: tuple[str, ...]
    path: Path
    meta: dict
    status: ArtifactStatus
    created_at: str
