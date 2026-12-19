"""Pydantic mirrors of frontend/src/api/types.ts.

Field names are identical to the TypeScript contract on purpose — the
frontend's `Job`/`Recipe` are the source of truth, and this file is the
backend half of that contract.
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field

StageId = Literal["transcribe", "frames", "strands", "recipe"]
StageStatus = Literal["pending", "active", "done", "error"]
JobStatus = Literal["running", "done", "error"]


class PipelineStage(BaseModel):
    id: StageId
    label: str
    status: StageStatus
    progress: float = Field(ge=0, le=1)
    detail: Optional[str] = None


class TranscriptLine(BaseModel):
    t: float
    text: str


class CueFrame(BaseModel):
    url: str
    label: str
    timeSec: float


class RecipeStep(BaseModel):
    id: str
    index: int
    timeSec: float
    text: str
    dadiSaid: Optional[str] = None
    measure: Optional[str] = None
    cueFrame: Optional[CueFrame] = None
    confidence: float = Field(ge=0, le=1)
    needsCheck: bool
    confirmed: bool = False
    edited: Optional[bool] = None


class Ingredient(BaseModel):
    amount: str
    unit: Optional[str] = None
    name: str
    note: Optional[str] = None


class Recipe(BaseModel):
    id: str
    title: str
    titleHi: Optional[str] = None
    tagline: Optional[str] = None
    servings: str
    clipSec: Optional[float] = None
    ingredients: list[Ingredient]
    steps: list[RecipeStep]
    createdAt: Optional[str] = None


class Job(BaseModel):
    id: str
    fileName: str
    fileSize: int
    status: JobStatus
    stages: list[PipelineStage]
    transcript: Optional[list[TranscriptLine]] = None
    recipe: Optional[Recipe] = None
    error: Optional[str] = None


class UploadUrlRequest(BaseModel):
    fileName: str
    contentType: str = "video/mp4"
    fileSize: int = 0


class UploadUrlResponse(BaseModel):
    uploadUrl: str
    s3Key: str
    expiresIn: int


class CreateJobRequest(BaseModel):
    s3Key: str
    fileName: str
    fileSize: int = 0


class CreateJobResponse(BaseModel):
    jobId: str


class SaveRecipeResponse(BaseModel):
    id: str
