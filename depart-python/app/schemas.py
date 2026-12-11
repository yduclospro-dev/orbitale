"""Modèles Pydantic : ils doivent refléter ton contrat OpenAPI (components/schemas).
extra="forbid" refuse tout champ que le contrat ne prévoit pas."""

from typing import Annotated, Literal
from uuid import UUID

from email_validator import validate_email
from pydantic import AfterValidator, AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema


def _iso_texte(v):
    """Pydantic accepterait un nombre comme timestamp Unix : on exige une date ISO 8601 en texte."""
    if not isinstance(v, str):
        raise ValueError("Date ISO 8601 attendue (ex. 2027-03-19T20:00:00Z)")
    return v


IsoDateTime = Annotated[AwareDatetime, BeforeValidator(_iso_texte)]


def _email(value: str) -> str:
    return validate_email(value, check_deliverability=False, test_environment=True).normalized


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Exemple complet : la création d'un événement
class EventCreate(Strict):
    title: Annotated[str, StringConstraints(min_length=3, max_length=120)]
    description: Annotated[str, Field(max_length=2000)] | None = None
    venue: Annotated[str, StringConstraints(min_length=2, max_length=120)]
    startsAt: IsoDateTime  # date ISO 8601 avec fuseau horaire
    capacity: Annotated[int, Field(ge=1, le=100_000, strict=True)]
    price: Annotated[int, Field(ge=0, strict=True)]  # en centimes
    status: Literal["draft", "published"] = "draft"


class EventPatch(Strict):
    model_config = ConfigDict(json_schema_extra={"minProperties": 1})

    title: Annotated[str, Field(min_length=3, max_length=120)] | SkipJsonSchema[None] = None
    description: Annotated[str, Field(max_length=2000)] | None = None
    venue: Annotated[str, Field(min_length=2, max_length=120)] | SkipJsonSchema[None] = None
    startsAt: IsoDateTime | SkipJsonSchema[None] = None
    capacity: Annotated[int, Field(ge=1, le=100_000, strict=True)] | SkipJsonSchema[None] = None
    price: Annotated[int, Field(ge=0, strict=True)] | SkipJsonSchema[None] = None
    status: Literal["draft", "published", "cancelled"] | SkipJsonSchema[None] = None

    @field_validator("title", "venue", "startsAt", "capacity", "price", "status", mode="before")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("Ce champ ne peut pas être null")
        return value

    @model_validator(mode="after")
    def require_field(self):
        if not self.model_fields_set:
            raise ValueError("Au moins un champ doit être fourni")
        return self


class PriceV2(Strict):
    amount: Annotated[int, Field(ge=0, strict=True)]
    currency: Literal["EUR"]


class EventCreateV2(Strict):
    name: Annotated[str, StringConstraints(min_length=3, max_length=120)]
    description: Annotated[str, Field(max_length=2000)] | None = None
    venue: Annotated[str, StringConstraints(min_length=2, max_length=120)]
    startsAt: IsoDateTime
    capacity: Annotated[int, Field(ge=1, le=100_000, strict=True)]
    price: PriceV2
    status: Literal["draft", "published"] = "draft"


class EventPatchV2(Strict):
    model_config = ConfigDict(json_schema_extra={"minProperties": 1})

    name: Annotated[str, Field(min_length=3, max_length=120)] | SkipJsonSchema[None] = None
    description: Annotated[str, Field(max_length=2000)] | None = None
    venue: Annotated[str, Field(min_length=2, max_length=120)] | SkipJsonSchema[None] = None
    startsAt: IsoDateTime | SkipJsonSchema[None] = None
    capacity: Annotated[int, Field(ge=1, le=100_000, strict=True)] | SkipJsonSchema[None] = None
    price: PriceV2 | SkipJsonSchema[None] = None
    status: Literal["draft", "published", "cancelled"] | SkipJsonSchema[None] = None

    @field_validator("name", "venue", "startsAt", "capacity", "price", "status", mode="before")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("Ce champ ne peut pas être null")
        return value

    @model_validator(mode="after")
    def require_field(self):
        if not self.model_fields_set:
            raise ValueError("Au moins un champ doit être fourni")
        return self


class OrderCreate(Strict):
    eventId: UUID
    quantity: Annotated[int, Field(ge=1, le=10, strict=True)]
    buyerEmail: Annotated[str, Field(json_schema_extra={"format": "email"}), AfterValidator(_email)]


class OrderPatch(Strict):
    status: Literal["cancelled"]
