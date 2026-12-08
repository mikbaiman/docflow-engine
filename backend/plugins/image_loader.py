"""Batch Image Loader - the source node of every pipeline.

It has no inputs: for each item of the uploaded batch the engine hands it the uploaded file
through ``context.source`` and it emits the decoded image into the graph.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from docflow.core import BaseProcessor, Port, PortType, ProcessContext
from docflow.core.imaging import open_first_frame, to_standard_mode


class ImageLoaderConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    apply_exif_orientation: bool = Field(
        True, title="Apply EXIF orientation", description="Rotate photos as the camera intended."
    )


class BatchImageLoader(BaseProcessor[ImageLoaderConfig]):
    id = "image_loader"
    name = "Batch Image Loader"
    category = "Sources"
    description = "Feeds every uploaded image (JPEG, PNG, TIFF) of the batch into the pipeline."
    icon = "images"
    inputs = []
    outputs = [Port("image", PortType.IMAGE, label="Image")]
    config_model = ImageLoaderConfig

    def process(self, inputs, config: ImageLoaderConfig, context: ProcessContext):
        if context.source is None:
            raise RuntimeError("Batch Image Loader needs a batch item to read from.")
        image = open_first_frame(context.source.path, exif=config.apply_exif_orientation)
        return {"image": to_standard_mode(image)}
