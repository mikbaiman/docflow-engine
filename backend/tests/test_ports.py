import pytest

from docflow.core.ports import PortType, PortTypeInfo, is_compatible, register_port_type


@pytest.mark.parametrize(
    ("out", "inp", "ok"),
    [
        (PortType.IMAGE_RGB, PortType.IMAGE, True),
        (PortType.IMAGE_BINARY, PortType.IMAGE_GRAYSCALE, True),
        (PortType.IMAGE_BINARY, PortType.IMAGE, True),
        (PortType.IMAGE, PortType.IMAGE_RGB, False),
        (PortType.IMAGE_GRAYSCALE, PortType.IMAGE_RGB, False),
        (PortType.PIXEL_MASK, PortType.IMAGE, False),
        (PortType.JSON_DATA, PortType.JSON_DATA, True),
    ],
)
def test_compatibility(out, inp, ok):
    assert is_compatible(out, inp) is ok


def test_custom_port_type_inherits_compatibility():
    register_port_type(PortTypeInfo("TEST_DEPTH_MAP", "Depth", "#000", parent=PortType.IMAGE))
    assert is_compatible("TEST_DEPTH_MAP", PortType.IMAGE)
    assert not is_compatible(PortType.IMAGE, "TEST_DEPTH_MAP")


def test_unknown_parent_rejected():
    with pytest.raises(ValueError, match="unknown parent"):
        register_port_type(PortTypeInfo("BROKEN", "Broken", "#000", parent="NOPE"))
