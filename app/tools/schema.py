"""Parameter schemas for the two write tools.

One definition per tool is used for BOTH the JSON schema handed to the model
and the request validation, so the model and the backend can never disagree
about the accepted values.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SOURCE_RECORDING = "recording"
SOURCE_NOTES = "notes"
SOURCES = (SOURCE_RECORDING, SOURCE_NOTES)

NOTES_TEXT_MIN = 20
NOTES_TEXT_MAX = 5000


class LeadAssessParams(BaseModel):
    """Parameters of sai_start_lead_assess."""

    model_config = ConfigDict(extra="forbid")

    lead_id: Annotated[str, Field(min_length=36, max_length=36)]

    @classmethod
    def parameter_schema(cls) -> dict:
        return {
            "type": "object",
            "properties": {
                "lead_id": {
                    "type": "string",
                    "description": "要发起 AI 初判的线索 ID（UUID）",
                    "minLength": 36,
                    "maxLength": 36,
                }
            },
            "required": ["lead_id"],
            "additionalProperties": False,
        }


class VisitMinutesParams(BaseModel):
    """Parameters of sai_start_visit_minutes."""

    model_config = ConfigDict(extra="forbid")

    visit_id: Annotated[str, Field(min_length=36, max_length=36)]
    source: Literal["recording", "notes"]
    notes_text: Annotated[str, Field(min_length=NOTES_TEXT_MIN, max_length=NOTES_TEXT_MAX)] | None = None

    @model_validator(mode="after")
    def _notes_text_rules(self) -> VisitMinutesParams:
        if self.source == SOURCE_NOTES:
            if self.notes_text is None or not self.notes_text.strip():
                raise ValueError("source=notes 时必须提供 notes_text 手写要点")
        elif self.notes_text is not None:
            # source=recording takes the recording as the material, so a stray
            # notes_text is dropped here. The service reports it as an ignored
            # argument instead of failing the call.
            self.notes_text = None
        return self

    @classmethod
    def parameter_schema(cls) -> dict:
        return {
            "type": "object",
            "properties": {
                "visit_id": {
                    "type": "string",
                    "description": "要起草纪要的拜访 ID（UUID）",
                    "minLength": 36,
                    "maxLength": 36,
                },
                "source": {
                    "type": "string",
                    "enum": list(SOURCES),
                    "description": "纪要素材来源：recording=拜访录音，notes=手写要点",
                },
                "notes_text": {
                    "type": "string",
                    "minLength": NOTES_TEXT_MIN,
                    "maxLength": NOTES_TEXT_MAX,
                    "description": (
                        "source=notes 时必填的手写要点，20–5000 字；source=recording 时忽略"
                    ),
                },
            },
            "required": ["visit_id", "source"],
            "additionalProperties": False,
        }
