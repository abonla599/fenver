"""Eight stable avatar IDs have distinct, original native vector drawing branches."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CATALOG = (UI / "AvatarPreset.kt").read_text()
ART = (UI / "AvatarPresetImage.kt").read_text()


def test_preset_art_is_local_and_exhaustively_bound_to_wire_catalog():
    ids = ["sprout", "moon", "cloud", "mountain", "sun", "star", "whale", "rabbit"]
    for id_ in ids:
        name = id_.capitalize()
        assert f'{name}("{id_}",' in CATALOG
        assert ART.count(f"AvatarPreset.{name} ->") == 1
    assert "when (preset)" in ART and "else ->" not in ART
    assert "entries.firstOrNull { it.id == id }" in CATALOG
    assert "Canvas(modifier.then(semantics))" in ART
    assert "contentDescription: String? = preset.label" in ART
    assert "minOf(scope.size.width, scope.size.height) / 64f" in ART
    assert "radius = 32f * k" in ART
    for forbidden in ("ImageBitmap", "painterResource", "https://", "Api.", "Prefs.", "Random", "Text("):
        assert forbidden not in ART + CATALOG
