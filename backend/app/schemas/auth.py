from uuid import UUID

from pydantic import BaseModel, ConfigDict


class GoogleCallbackRequest(BaseModel):
    code: str
    # Where Google sent the visitor back to. Google checks it against the console's list.
    redirect_uri: str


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
