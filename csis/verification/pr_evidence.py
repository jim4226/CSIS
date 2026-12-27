"""Optional evidence contract for the offline PR graders."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ..contracts import Artifact, GraderResult
from .graders import GraderRegistry, make_default_pr_registry


class PREvidence(BaseModel):
    """A completed test run and the claims used by the existing mock graders."""

    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    tests_run: int = Field(gt=0)
    tests_failed: int = Field(ge=0)
    tests_pass: bool
    lint_clean: bool
    type_clean: bool
    coverage_delta: float = Field(ge=-1, le=1)
    perf_ratio: float = Field(gt=0)

    @model_validator(mode="after")
    def check_test_counts(self) -> PREvidence:
        if self.tests_failed > self.tests_run or self.tests_pass != (self.tests_failed == 0):
            raise ValueError("Test counts disagree with each other or with tests_pass")
        return self


def evidence_grader(artifact: Artifact) -> GraderResult:
    """Validate the claims independently of the policy thresholds."""
    if artifact.kind != "patch":
        return GraderResult(grader="pr_evidence", passed=False, detail="Expected a patch artifact")
    try:
        PREvidence.model_validate(artifact.extra)
    except ValidationError as exc:
        issues = []
        for error in exc.errors(include_input=False, include_url=False):
            field = error["loc"][0] if error["loc"] else "test counts"
            if error["type"] == "extra_forbidden":
                field = "unknown field"
            issues.append(f"{field} ({error['type']})")
        return GraderResult(grader="pr_evidence", passed=False, detail=", ".join(issues))
    return GraderResult(grader="pr_evidence", passed=True, detail="Complete, consistent claims")


def make_strict_pr_registry() -> GraderRegistry:
    """Retain all six mock checks and also require well-formed evidence."""
    registry = make_default_pr_registry()
    registry.pin("pr_evidence", evidence_grader)
    return registry
