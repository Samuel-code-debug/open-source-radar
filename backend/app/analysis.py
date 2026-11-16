"""Optional AI analysis contract. No remote service is called by the MVP."""
from typing import Protocol
from pydantic import BaseModel, Field

class AnalysisResult(BaseModel):
    functional_value: float | None = Field(None,ge=0,le=100)
    innovation: float | None = Field(None,ge=0,le=100)
    evidence: list[str] = []
    provider: str
    model_version: str

class Analyzer(Protocol):
    def analyze(self, repository: dict, readme: str) -> AnalysisResult: ...
