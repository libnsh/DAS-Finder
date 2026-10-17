"""Strict schemas for optional local LLM review."""
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class DASReview(BaseModel):
    """Advisory DAS review returned by the local Qwen model."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    is_das: bool

    recommended_status: Literal[
        "FULL_STATEMENT_FOUND",
        "POSSIBLE_STATEMENT",
        "NO_STATEMENT_FOUND",
        "UNDETERMINED",
    ]

    evidence_text: str = Field(
        default="",
        max_length=4000,
        description=(
            "Exact supporting quotation copied from the supplied article "
            "passage. Required for a positive DAS determination."
        ),
    )

    reason: str = Field(
        min_length=10,
        max_length=600,
        description=(
            "Concise explanation based only on the supplied article passage."
        ),
    )

    confidence: Literal["HIGH", "MEDIUM", "LOW"]

    @model_validator(mode="after")
    def validate_internal_consistency(self):
        """Reject internally inconsistent model recommendations."""

        positive_statuses = {
            "FULL_STATEMENT_FOUND",
            "POSSIBLE_STATEMENT",
        }

        negative_statuses = {
            "NO_STATEMENT_FOUND",
            "UNDETERMINED",
        }

        if self.is_das and self.recommended_status not in positive_statuses:
            raise ValueError(
                "is_das=True requires FULL_STATEMENT_FOUND or "
                "POSSIBLE_STATEMENT."
            )

        if not self.is_das and self.recommended_status not in negative_statuses:
            raise ValueError(
                "is_das=False requires NO_STATEMENT_FOUND or UNDETERMINED."
            )

        if self.is_das and not self.evidence_text:
            raise ValueError(
                "A positive DAS determination requires non-empty "
                "evidence_text."
            )

        if (
            self.recommended_status == "FULL_STATEMENT_FOUND"
            and self.confidence == "LOW"
        ):
            raise ValueError(
                "FULL_STATEMENT_FOUND cannot be recommended with LOW "
                "confidence."
            )

        if (
            self.recommended_status == "NO_STATEMENT_FOUND"
            and self.evidence_text
        ):
            raise ValueError(
                "NO_STATEMENT_FOUND must not include positive evidence_text."
            )

        if self.recommended_status == "UNDETERMINED":
            if self.confidence == "HIGH":
                raise ValueError(
                    "UNDETERMINED cannot be returned with HIGH confidence."
                )

        return self
