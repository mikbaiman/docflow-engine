"""RGB PNG Converter - normalises any image to a 3-channel 8-bit RGB image."""

from __future__ import annotations

from typing import Literal

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from docflow.core import BaseProcessor, Port, PortType, ProcessContext
from docflow.core.imaging import to_standard_mode


class RgbConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    background: Literal["white", "black"] = Field(
        "white",
        title="Alpha background",
        description="Colour used to flatten transparent pixels.",
    )


class RgbPngConverter(BaseProcessor[RgbConfig]):
    id = "rgb_png_converter"
    name = "RGB PNG Converter"
    category = "Preprocessing"
    description = "Converts the input to standardised 3-channel RGB (stored losslessly as PNG)."
    icon = "palette"
    inputs = [Port("image", PortType.IMAGE, label="Image")]
    outputs = [Port("image", PortType.IMAGE_RGB, label="RGB")]
    config_model = RgbConfig

    def process(self, inputs, config: RgbConfig, context: ProcessContext):
        image: Image.Image = to_standard_mode(inputs["image"])
        if image.mode == "RGBA":
            fill = (255, 255, 255) if config.background == "white" else (0, 0, 0)
            canvas = Image.new("RGB", image.size, fill)
            canvas.paste(image, mask=image.getchannel("A"))
            image = canvas
        elif image.mode != "RGB":
            image = image.convert("RGB")
        return {"image": image}
