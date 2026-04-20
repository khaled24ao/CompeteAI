"""Request and response validation models using Pydantic v2."""
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional, List, Dict, Any
from datetime import datetime


class AnalysisRequest(BaseModel):
    """Schema for competitor analysis request (v2)."""
    company: str = Field(..., min_length=1, max_length=100, description="Company name to analyze")
    competitors: List[str] = Field(
        ...,
        min_items=1,
        max_items=5,
        description="List of competitor company names (1-5)"
    )
    industry: Optional[str] = Field(None, max_length=100, description="Optional industry sector")

    @field_validator("company")
    @classmethod
    def validate_company(cls, v: str) -> str:
        """Ensure company name is not just whitespace."""
        if v and v.strip():
            return v.strip()
        raise ValueError("Company name cannot be empty")

    @field_validator("competitors")
    @classmethod
    def validate_competitors(cls, v: List[str]) -> List[str]:
        """Validate and clean competitor names."""
        if not v:
            raise ValueError("At least one competitor is required")

        cleaned = []
        for name in v:
            if not name or not name.strip():
                raise ValueError("Competitor names cannot be empty")
            cleaned.append(name.strip())

        # Remove duplicates while preserving order
        seen = set()
        unique = []
        for name in cleaned:
            if name.lower() not in seen:
                seen.add(name.lower())
                unique.append(name)

        return unique

    @model_validator(mode='after')
    def validate_company_not_in_competitors(self) -> "AnalysisRequest":
        """Ensure company name is not listed as its own competitor."""
        company = self.company.lower()
        competitors = self.competitors
        if company and any(company == comp.lower() for comp in competitors):
            raise ValueError("Company cannot be listed as its own competitor")
        return self


class StatusResponse(BaseModel):
    """Schema for service status response."""
    status: str = "ok"
    groq: bool
    search: bool
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class AnalysisResponse(BaseModel):
    """Schema for analysis response (v2)."""
    company: str
    competitors: List[str]
    industry: Optional[str] = None
    analysis: Dict[str, Any]
    metadata: Dict[str, Any]
    generated_at: datetime = Field(default_factory=datetime.utcnow)


class ErrorResponse(BaseModel):
    """Schema for error responses."""
    success: bool = False
    error: str
    details: Optional[Dict[str, Any]] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
