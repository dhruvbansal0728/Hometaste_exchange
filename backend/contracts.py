from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Money = Annotated[int, Field(strict=True, ge=0, le=100_000_000)]
Rate = Annotated[int, Field(strict=True, ge=0, le=10000)]
Score = Annotated[int, Field(strict=True, ge=1, le=5)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Target(Input):
    id: Text


class Payment(Target):
    outcome: Literal["SUCCESS", "FAILURE", "DELAYED", "UNKNOWN"]


class Resolution(Target):
    outcome: Literal["SUCCESS", "FAILURE"]


class Rating(Input):
    taste: Score
    portion: Score
    value: Score
    packaging: Score
    fulfilment: Score


class Support(Input):
    message: Text
