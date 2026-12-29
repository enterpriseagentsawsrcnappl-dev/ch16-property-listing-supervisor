"""Specialist model adapter: photo labels and marketing copy. The agent only needs these methods, so tests run offline.

OfflineModel is deterministic (keyword rules on the photo's hint, and a template for copy).
BedrockModel calls a Bedrock model when LISTING_MODEL_PROVIDER=bedrock. It needs AWS credentials and is not
used in tests. In AWS, Rekognition would label photos and multi-agent collaboration would sit around these calls.
"""

from __future__ import annotations

from typing import Protocol

from app.config import Settings

PHOTO_LABELS = {"kit": "kitchen", "bath": "bathroom", "ext": "exterior", "liv": "living room", "bed": "bedroom"}


class SpecialistModel(Protocol):
    name: str

    def label_photo(self, hint: str) -> tuple[str, float]: ...
    def copy(self, facts: dict[str, str]) -> str: ...


class OfflineModel:
    name = "offline-rules-v1"

    def label_photo(self, hint: str) -> tuple[str, float]:
        for prefix, label in PHOTO_LABELS.items():
            if hint.lower().startswith(prefix):
                return label, 0.9
        return "other", 0.4

    def copy(self, facts: dict[str, str]) -> str:
        return (f"A {facts['beds']}-bedroom, {facts['baths']}-bath home of about {facts['sqft']} square feet in "
                f"{facts['city']}. Bright rooms and a practical layout.")


class BedrockModel:
    """Labels photos and writes copy with a Bedrock model. Needs AWS credentials; not used in tests."""

    name = "bedrock"

    def __init__(self, settings: Settings) -> None:
        import boto3

        self._client = boto3.client("bedrock-runtime", region_name=settings.aws_region)
        self._model_id = settings.bedrock_model_id

    def _ask(self, prompt: str) -> str:
        resp = self._client.converse(modelId=self._model_id,
                                     messages=[{"role": "user", "content": [{"text": prompt}]}],
                                     inferenceConfig={"maxTokens": 200, "temperature": 0})
        return resp["output"]["message"]["content"][0]["text"].strip()

    def label_photo(self, hint: str) -> tuple[str, float]:
        label = self._ask(f"Label this real-estate photo with one room name. Hint: {hint}. Label only.").lower()
        return (label, 0.8) if label else ("other", 0.4)

    def copy(self, facts: dict[str, str]) -> str:
        return self._ask(f"Write two neutral sentences describing this home, no fair-housing risky wording: {facts}")


def build_model(settings: Settings) -> SpecialistModel:
    if settings.model_provider == "bedrock":
        return BedrockModel(settings)
    return OfflineModel()
