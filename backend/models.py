from pydantic import BaseModel, Field
from typing import List, Optional


class ToolCreate(BaseModel):
    name: str
    vendor: str
    vendor_id: Optional[str] = None
    use_case_category: str
    use_case_description: str = ""
    data_inputs: List[str] = Field(default_factory=list)
    decision_impact: str = ""
    human_oversight_level: str = ""
    vendor_maturity: str = ""
    prohibited_practices: List[str] = Field(default_factory=list)
    user_population: str = ""
    business_unit: str = ""


class ApprovalDecision(BaseModel):
    decision: str  # approve | decline | request_changes
    conditions: List[str] = Field(default_factory=list)
    checklist: List[dict] = Field(default_factory=list)
    notes: str = ""


class VendorCreate(BaseModel):
    name: str
    website: str = ""
    answers: dict = Field(default_factory=dict)
    notes: str = ""


class IncidentCreate(BaseModel):
    tool_id: Optional[str] = None
    type: str
    severity: str
    description: str
    title: str = ""


class IncidentResponseUpdate(BaseModel):
    action: str
    status: str = "investigating"


class ReviewComplete(BaseModel):
    still_in_use: bool = True
    use_case_changed: bool = False
    vendor_material_updates: bool = False
    data_handling_unchanged: bool = True
    notes: str = ""


class InviteCreate(BaseModel):
    email: str
    role: str


class ArticleUpdate(BaseModel):
    article_id: str
    documented: bool


class NistUpdate(BaseModel):
    function: str
    status: str  # outstanding | in_progress | documented


class OrgUpdate(BaseModel):
    name: Optional[str] = None
    industry: Optional[str] = None
    review_frequency_days: Optional[int] = None
