from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Profile(Contract):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=200)
    role: str = Field(min_length=2, max_length=100)
    skills: list[str] = Field(min_length=1, max_length=30)
    experience_years: float = Field(ge=0, le=60)
    locations: list[str] = Field(min_length=1, max_length=10)
    verified: Literal[True]

    @field_validator("verified", mode="before")
    @classmethod
    def explicit_verification(cls, value):
        if value is not True:
            raise ValueError("Explicit verification is required")
        return value

    @field_validator("email")
    @classmethod
    def email_valid(cls, value):
        if "@" not in value or "\n" in value or "\r" in value:
            raise ValueError("Enter a valid email address")
        return value.strip()

    @field_validator("skills", "locations")
    @classmethod
    def bounded_items(cls, values):
        result = list(dict.fromkeys(v.strip() for v in values if v.strip()))
        if not result or any(len(v) > 80 for v in result):
            raise ValueError("Use nonempty values of at most 80 characters")
        return result


class RunRequest(Contract):
    profile: Profile
    architecture: Literal["sequential", "parallel"] = "parallel"
    source: Literal["fixtures", "greenhouse"] = "fixtures"
    board: str = Field(default="", max_length=80)


class Job(Contract):
    id: str
    title: str
    company: str
    location: str
    skills: list[str]
    min_experience: float | None = Field(default=None, ge=0)
    description: str = Field(max_length=20000)
    source: str
    url: str
    company_url: str = ""
    synthetic: bool = True


class JobBatch(Contract):
    jobs: list[Job]


class Match(Contract):
    job_id: str
    score: float = Field(ge=0, le=100)
    eligibility: Literal["eligible", "ineligible", "unknown"]
    matched_skills: list[str]
    missing_skills: list[str]
    reasons: list[str]
    evidence_refs: list[str]
    evidence_coverage: int | None = Field(default=None, ge=0, le=100)
    mandatory_checks: list[str] = Field(default_factory=list)


class MatchBatch(Contract):
    matches: list[Match]


class Draft(Contract):
    job_id: str
    candidate_name: str
    candidate_email: str
    answer: str = Field(min_length=1, max_length=4000)
    evidence_refs: list[str]
    destination: Literal["careerpilot-mock-portal"] = "careerpilot-mock-portal"


class ArtifactRef(Contract):
    id: str
    version: int = Field(ge=1)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class AgentRequest(Contract):
    run_id: str
    operation: Literal["rank", "draft"]
    inputs: list[ArtifactRef]
    job_id: str | None = None


class AgentResult(Contract):
    output: ArtifactRef
    framework: Literal["CrewAI"] = "CrewAI"
    inference: Literal["fixture", "model"]


class Application(Contract):
    id: str
    run_id: str
    job_id: str
    status: Literal["awaiting_approval", "approved", "submitted"]
    draft: Draft
    payload_hash: str
    version: int = Field(ge=1)
    receipt: str | None = None
    approved_hash: str | None = None

    @model_validator(mode="after")
    def submission_evidence(self):
        if self.status == "submitted" and not (self.receipt and self.approved_hash == self.payload_hash):
            raise ValueError("Submitted state requires receipt and exact-payload approval")
        return self


class ApprovalRequest(Contract):
    payload_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    version: int = Field(ge=1)


class EditRequest(Contract):
    answer: str = Field(min_length=1, max_length=4000)
    version: int = Field(ge=1)


class CareerPilotReport(Contract):
    schema_version: Literal["1.0"] = "1.0"
    run_id: str
    status: str
    inference: str
    matches: list[Match]
    applications: list[Application]
    events: list[dict]
    limitations: list[str]
