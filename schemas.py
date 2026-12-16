from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints, field_validator

from models import RideStatus, Role

Name = Annotated[
    str,
    StringConstraints(
        min_length=1,
        max_length=100,
        pattern=r"^[^\x00-\x1f\x7f-\x9f]*[^\s\x00-\x1f\x7f-\x9f][^\x00-\x1f\x7f-\x9f]*$",
    ),
    AfterValidator(str.strip),
]


Email = Annotated[EmailStr, Field(max_length=254)]
Identifier = Annotated[int, Field(gt=0, le=2**63 - 1)]
BasePrice = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]
KilometerPrice = Annotated[int, Field(strict=True, ge=1, le=1_000_000)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=250)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OutputModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterRequest(InputModel):
    name: Name
    email: Email
    password: SecretStr = Field(min_length=15, max_length=128)


class LoginRequest(InputModel):
    email: Email
    password: SecretStr = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class UserResponse(OutputModel):
    id: int
    name: str
    email: str
    role: Role


class DriverResponse(UserResponse):
    is_online: bool


class ProfileUpdate(InputModel):
    name: Name


class AvailabilityUpdate(InputModel):
    is_online: bool = Field(strict=True)


class TariffCreate(InputModel):
    name: Name
    base_price: BasePrice
    price_per_km: KilometerPrice


class TariffUpdate(InputModel):
    name: Name | None = None
    base_price: BasePrice = 0
    price_per_km: KilometerPrice = 1
    is_active: bool = Field(default=True, strict=True)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("Название тарифа не может быть null")
        return value


class TariffResponse(OutputModel):
    id: int
    name: str
    base_price: int
    price_per_km: int
    is_active: bool


class EstimateRequest(InputModel):
    tariff_id: Identifier = Field(strict=True)
    pickup_address: Address
    destination_address: Address


class EstimateResponse(BaseModel):
    tariff_id: int
    distance_km: int
    price: int


class RideCreate(EstimateRequest):
    expected_price: int = Field(strict=True, ge=0, le=201_000_000)


class AvailableRideResponse(OutputModel):
    id: int
    tariff_id: int
    distance_km: int
    price: int


class RideResponse(AvailableRideResponse):
    passenger_id: int
    driver_id: int | None
    pickup_address: str
    destination_address: str
    status: RideStatus


class ReviewCreate(InputModel):
    rating: int = Field(strict=True, ge=1, le=5)
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class ReviewResponse(OutputModel):
    id: int
    ride_id: int
    rating: int
    comment: str
