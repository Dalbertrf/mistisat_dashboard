from __future__ import annotations

from app.schemas.telemetry import ImageRecord, TelemetrySample


class ImageService:
    def __init__(self) -> None:
        self.images: list[ImageRecord] = []

    def maybe_create_simulated_image(self, sample: TelemetrySample) -> ImageRecord | None:
        if sample.sequence % 75 != 0:
            return None
        mining_score = 0.82 if sample.sequence % 150 == 0 else 0.28
        image = ImageRecord(
            image_id=f"IMG_{sample.sequence:06d}",
            capture_sequence=sample.sequence,
            latitude=sample.latitude_deg,
            longitude=sample.longitude_deg,
            altitude=sample.estimated_altitude_m,
            roll=sample.roll_deg,
            pitch=sample.pitch_deg,
            yaw=sample.yaw_deg,
            mining_detected=mining_score > 0.7,
            mining_score=mining_score,
            vegetation_pct=61.4,
            exposed_soil_pct=28.7,
            thumbnail_url=f"https://picsum.photos/seed/mistisat-{sample.sequence}/240/135",
            preview_url=f"https://picsum.photos/seed/mistisat-{sample.sequence}/960/540",
            file_size=428_000,
        )
        self.images.append(image)
        self.images = self.images[-50:]
        return image

    def list(self) -> list[ImageRecord]:
        return self.images[-50:]
