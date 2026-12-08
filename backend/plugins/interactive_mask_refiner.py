"""Interactive Mask Refiner - the reference human-in-the-loop plugin.

When the pipeline reaches this node, execution of its branch pauses for each image (status
``awaiting_user_input``). The browser opens the *mask editor* (interaction kind
``mask_editor``) with the source image and the current mask; the user paints / erases and
clicks *Confirm & Resume Pipeline*, which sends the refined mask back and resumes the branch.
"""

from __future__ import annotations

import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from docflow.core import BaseProcessor, Port, PortType, ProcessContext


class RefinerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    auto_accept: bool = Field(
        False,
        title="Auto-accept",
        description="Skip the pause and pass the input mask through (unattended batch runs).",
    )
    label: str = Field(
        "foreground", max_length=40, title="Label", description="Name of the painted class."
    )
    overlay_color: str = Field(
        "#f59e0b",
        pattern=r"^#[0-9a-fA-F]{6}$",
        title="Overlay colour",
        description="Colour of the mask in the editor (hex).",
    )


def to_binary_mask(image: Image.Image) -> Image.Image:
    """Normalise a submitted mask to class ids 0/1 (mode ``L``).

    Accepts the editor's RGBA PNG (painted = opaque) as well as ``L`` / ``1`` masks.
    """
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        values = np.asarray(image.convert("RGBA"))[..., 3] > 127
    else:
        values = np.asarray(image.convert("L")) > 0
    return Image.fromarray(values.astype(np.uint8))


class InteractiveMaskRefiner(BaseProcessor[RefinerConfig]):
    id = "interactive_mask_refiner"
    name = "Interactive Mask Refiner"
    category = "Human in the Loop"
    description = (
        "Pauses the pipeline so you can paint or erase the segmentation mask on top of the page, "
        "then resumes downstream steps with your corrected mask."
    )
    icon = "brush"
    inputs = [
        Port("image", PortType.IMAGE_RGB, label="RGB"),
        Port("mask", PortType.PIXEL_MASK, label="Mask", optional=True),
    ]
    outputs = [Port("mask", PortType.PIXEL_MASK, label="Refined mask")]
    config_model = RefinerConfig

    interactive = True
    cacheable = False
    interaction_kind = "mask_editor"
    editor_ports = [
        Port("image", PortType.IMAGE_RGB, label="Background"),
        Port("mask", PortType.PIXEL_MASK, label="Initial mask"),
    ]
    response_ports = [Port("mask", PortType.PIXEL_MASK, label="Refined mask")]

    def needs_input(self, inputs, config: RefinerConfig) -> bool:
        return not config.auto_accept

    @staticmethod
    def _initial_mask(inputs) -> Image.Image:
        image: Image.Image = inputs["image"]
        mask = inputs.get("mask")
        if mask is None:
            return Image.new("L", image.size, 0)
        mask = to_binary_mask(mask)
        if mask.size != image.size:
            mask = mask.resize(image.size, Image.Resampling.NEAREST)
        return mask

    def prepare_interaction(self, inputs, config: RefinerConfig, context: ProcessContext):
        return {"image": inputs["image"], "mask": self._initial_mask(inputs)}

    def interaction_params(self, config: RefinerConfig):
        return {"label": config.label, "color": config.overlay_color}

    def process(self, inputs, config: RefinerConfig, context: ProcessContext):
        if context.user_input is None:  # auto-accept
            return {"mask": self._initial_mask(inputs)}
        mask = to_binary_mask(context.user_input["mask"])
        expected = inputs["image"].size
        if mask.size != expected:
            raise ValueError(f"submitted mask is {mask.size}, expected {expected}")
        return {"mask": mask}
