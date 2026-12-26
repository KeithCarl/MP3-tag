"""Changes that work out new tags for each file separately."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field

TextField = Literal[
    "title", "artist", "album_artist", "album", "genre", "composer", "comment"
]
TextFields = Annotated[list[TextField], Field(min_length=1)]


class FilenameAction(BaseModel):
    type: Literal["filename"]
    pattern: str


class CaseAction(BaseModel):
    type: Literal["case"]
    fields: TextFields
    mode: Literal["title", "sentence", "upper", "lower"]


class ReplaceAction(BaseModel):
    type: Literal["replace"]
    fields: TextFields
    find: str = Field(min_length=1)
    replace: str = ""
    match_case: bool = False


class TrimAction(BaseModel):
    type: Literal["trim"]
    fields: TextFields


class NumberAction(BaseModel):
    type: Literal["number"]
    start: int = Field(default=1, ge=0, le=999)
    pad: bool = False
    total: bool = False


Action = Annotated[
    FilenameAction | CaseAction | ReplaceAction | TrimAction | NumberAction,
    Field(discriminator="type"),
]


class TransformRequest(BaseModel):
    file_ids: list[str]  # in the order shown, which NumberAction follows
    action: Action
    backup: bool = True
    # Set these when sending only some of the files, so that numbering is still right
    offset: int = Field(default=0, ge=0)
    total_files: int | None = Field(default=None, ge=1)
