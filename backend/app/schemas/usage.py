from typing import Literal

from pydantic import BaseModel


class StageUsage(BaseModel):
    stage_name: Literal["query_generation", "evaluation", "decision"]
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cached_tokens: int = 0
    cost_usd: float
    call_count: int


class ModelUsageSummary(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cached_tokens: int = 0
    cost_usd: float
    call_count: int


class LoopUsage(BaseModel):
    loop_number: int
    stages: list[StageUsage]
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    total_cost_usd: float


class SearchUsage(BaseModel):
    loops: list[LoopUsage]
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    total_cost_usd: float
    per_model: dict[str, ModelUsageSummary]
