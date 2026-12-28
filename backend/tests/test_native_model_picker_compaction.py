"""Android model choice and advanced disclosure, not a device gesture test."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHAT = (ROOT / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ChatUi.kt").read_text()
PICKER = CHAT.split("private fun ModelPickerScreen(", 1)[1].split("private fun ModelCard(", 1)[0]
ADVANCED = CHAT.split("private fun ModelCard(", 1)[1].split("private fun AttachTile(", 1)[0]


def test_list_row_direct_selection_and_details_are_distinct():
    assert 'selectable(selected = cur, role = Role.RadioButton' in PICKER
    assert 'if (cur) onClose() else onPick(m.id)' in PICKER
    assert PICKER.count('onPick(m.id)') == 1
    assert 'onClick = { onOpenCard(m.id) }' in PICKER
    assert 'contentDescription = "${m.name}高级选项"' in PICKER
    assert 'heightIn(min = 48.dp)' in PICKER
    assert 'FenverIcon(FenverIcon.Check' in PICKER
    assert 'if (open) ModelCard(' in PICKER
    assert 'onPick:' not in ADVANCED and 'onPick(' not in ADVANCED
    assert '设为这条' not in ADVANCED


def test_compact_rows_do_not_render_technical_properties():
    assert 'compactModelCapabilityLabel(m.thinking_status, m.supports_vision)' in PICKER
    for property_name in ('m.max_context_k', 'm.multiplier', 'm.priced', 'm.shared', 'm.model.ifEmpty'):
        assert property_name not in PICKER
    assert 'Slider(' not in PICKER and 'Prefs.' not in PICKER
    assert '模型上限' in ADVANCED and 'Slider(' in ADVANCED


def test_advanced_edit_permission_is_not_widened():
    assert 'val canEdit = consumerCanEditModel(item.shared, item.can_edit)' in ADVANCED
    assert ADVANCED.index('Prefs.setContextBudget(') < ADVANCED.index('if (canEdit)')
    assert ADVANCED.index('Prefs.setThinkingEnabled(') < ADVANCED.index('if (canEdit)')
    assert ADVANCED.index('if (canEdit)') < ADVANCED.index('onSaveCaps(item.id, patch)')
    assert '共享模型配置只读；' not in ADVANCED
    assert '共享模型配置只读' in ADVANCED
    assert '设为这条' not in ADVANCED
    assert '价格未定' in ADVANCED and '倍率未知' in ADVANCED


def test_current_model_visible_first_and_clamp_details_only_in_advanced():
    assert 'models.sortedByDescending { it.id == currentId }' in PICKER
    assert 'card.clampTo' not in PICKER and '历史预算' not in PICKER
    assert 'budgetClampNote(item.name, card.clampFrom, card.clampTo)' in ADVANCED
