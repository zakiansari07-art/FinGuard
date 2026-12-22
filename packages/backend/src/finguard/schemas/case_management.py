from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class VendorCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    gstin: str | None = Field(default=None, max_length=15)

    @field_validator("gstin")
    @classmethod
    def normalize_gstin(cls, value: str | None) -> str | None:
        return value.upper() if value else None


class VendorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    name: str
    gstin: str | None


class CaseCreate(BaseModel):
    vendor_id: UUID | None = None


class CaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    vendor_id: UUID | None
    status: str


class WorkspaceCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9][a-z0-9-]*$")


class MemberInvite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(pattern=r"^(admin|member|approver)$")


class MemberRoleUpdate(BaseModel):
    role: str = Field(pattern=r"^(admin|member|approver)$")


class MemberRead(BaseModel):
    user_id: UUID
    email: str
    display_name: str | None
    role: str
