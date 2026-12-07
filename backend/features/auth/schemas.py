from pydantic import BaseModel, Field


class Phone(BaseModel):
    phone: str = Field(pattern=r'^\+[1-9]\d{7,14}$')


class Verification(Phone):
    code: str = Field(pattern=r'^\d{4,10}$')


class GoogleSignIn(BaseModel):
    id_token: str = Field(min_length=1, max_length=16384)


class Token(BaseModel):
    access_token: str
    token_type: str = 'bearer'
    expires_in: int
