from uuid import UUID

from pydantic import BaseModel, ConfigDict


class GoogleCallbackRequest(BaseModel):
    code: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    name: str
    avatar_url: str | None


class GoogleCallbackResponse(BaseModel):
    access_token: str
    user: UserOut


class AccessTokenResponse(BaseModel):
    access_token: str
