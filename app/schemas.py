import json
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

# Heuristic lore firewall (rules 1 and 2). Extend as players find gaps.
BANNED = re.compile(
    r"\b(phones?|guns?|pistols?|rifles?|internet|cars?|electricity|computers?|"
    r"spells?|fireballs?|resurrect\w*|wizards?)\b", re.I)


class Strict(BaseModel):
    model_config = ConfigDict(extra="ignore")  # extra fields are dropped


class ItemChange(Strict):
    item_id: str
    delta: StrictInt


class PlayerTurn(Strict):
    # all five keys are required; the nullable ones may be null
    dialogue: str = Field(min_length=1)
    reputation_delta: StrictInt
    item_change: Optional[ItemChange]
    new_rumor: Optional[str]
    location_hint: Optional[str]
    secret_told: bool = False  # optional: true when this reply confides the secret
    trade: Optional[dict] = None  # a proposed deal; checked separately so a bad one is only ignored

    @field_validator("dialogue")
    @classmethod
    def clean_dialogue(cls, v):
        if BANNED.search(v):
            raise ValueError("breaks lore")
        return v[:280]

    @field_validator("reputation_delta")
    @classmethod
    def clamp(cls, v):
        return max(-5, min(5, v))


class TradeLine(Strict):
    item_id: str
    qty: StrictInt


class Trade(Strict):
    side: Literal["buy", "sell"]
    items: list[TradeLine] = Field(min_length=1, max_length=8)


class PriceChange(Strict):
    item_id: str
    new_price: StrictInt


class TickEvent(Strict):
    npc_id: str
    action_type: Literal["price_change", "rumor", "move", "feud", "discovery"]
    target_location_id: str
    summary: str = Field(min_length=1)
    price_change: Optional[PriceChange] = None

    @field_validator("summary")
    @classmethod
    def clean(cls, v):
        if BANNED.search(v):
            raise ValueError("breaks lore")
        return v[:140]


class TickUpdate(Strict):
    # events are validated one by one so a bad one does not sink the tick
    events: list[dict] = Field(min_length=1)


class SummaryUpdate(Strict):
    summary: str = Field(min_length=1, max_length=900)


def parse(model, text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip()).strip()
    return model.model_validate(json.loads(text))
