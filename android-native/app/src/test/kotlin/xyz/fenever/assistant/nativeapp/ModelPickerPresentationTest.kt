package xyz.fenever.assistant.nativeapp

import org.junit.Assert.assertEquals
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.compactModelCapabilityLabel

class ModelPickerPresentationTest {
    @Test fun compactCopyReportsOnlyTheServerCapabilities() {
        assertEquals("文字对话", compactModelCapabilityLabel("unsupported", false))
        assertEquals("文字与图片", compactModelCapabilityLabel("unsupported", true))
        assertEquals("文字对话 · 思考可调", compactModelCapabilityLabel("verified", false))
        assertEquals("文字与图片 · 思考可调", compactModelCapabilityLabel("verified", true))
        assertEquals("文字对话 · 思考待核实", compactModelCapabilityLabel("unverified", false))
        assertEquals("文字与图片 · 思考待核实", compactModelCapabilityLabel("unverified", true))
    }

    @Test fun unknownStatusCannotAdvertiseAnUnverifiedControl() {
        assertEquals("文字对话", compactModelCapabilityLabel("", false))
        assertEquals("文字与图片", compactModelCapabilityLabel("future", true))
        assertEquals("文字对话", compactModelCapabilityLabel("VERIFIED", false))
    }
}
