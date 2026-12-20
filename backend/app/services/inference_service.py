"""Model adapter placeholder.

Developer 1 supplies a versioned model artifact and input specification.
Developer 2 wires this interface into the WebSocket endpoint.
"""

from app.schemas.landmarks import PredictionResponse


def predict(landmark_sequence: dict) -> PredictionResponse:
    # Do not invent captions when no trained, validated model is loaded.
    return PredictionResponse(status="model_not_configured")
