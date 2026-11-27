"""Vision utilities: photo validation and CPU background removal."""

from src.vision.cutout import PhotoInfo, create_cutout, validate_photo

__all__ = ["PhotoInfo", "validate_photo", "create_cutout"]
