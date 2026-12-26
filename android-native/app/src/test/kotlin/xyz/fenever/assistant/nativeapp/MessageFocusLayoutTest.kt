package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.FocusPoint
import xyz.fenever.assistant.nativeapp.ui.FocusRect
import xyz.fenever.assistant.nativeapp.ui.FocusSize
import xyz.fenever.assistant.nativeapp.ui.MessageFocusAnchorTracker
import xyz.fenever.assistant.nativeapp.ui.placeMessageFocus

class MessageFocusLayoutTest {
    private val viewport = FocusSize(400, 820)
    private val reaction = FocusSize(292, 48)
    private val menu = FocusSize(208, 148)
    private val small = FocusSize(180, 64)

    @Test fun shortAssistantStaysAtOriginalBubbleAndMenusFollowLeftEdge() {
        val placed = placeMessageFocus(viewport, FocusRect(12,240,192,304),
            reaction, small, menu,false,10,6)
        assertEquals(FocusPoint(12,240), placed.bubble)
        assertEquals(FocusPoint(12,186), placed.reaction)
        assertEquals(FocusPoint(12,310), placed.menu)
    }

    @Test fun shortUserKeepsRightEdgeAndWiderReactionsExtendLeft() {
        val placed = placeMessageFocus(viewport, FocusRect(206,350,386,414),
            reaction, small, menu,true,10,6)
        assertEquals(FocusPoint(206,350), placed.bubble)
        assertEquals(386, placed.reaction.x + reaction.width)
        assertEquals(386, placed.menu.x + menu.width)
    }

    @Test fun bottomAndTopShiftOnlyAsFarAsRequired() {
        val b = FocusSize(340,320)
        val bottom = placeMessageFocus(viewport, FocusRect(12,540,352,860), reaction,b,menu,false,10,6)
        assertEquals(viewport.height - 10, bottom.menu.y + menu.height)
        assertEquals(336, bottom.bubble.y)
        val top = placeMessageFocus(viewport, FocusRect(12,-30,352,290), reaction,b,menu,false,10,6)
        assertEquals(10, top.reaction.y)
        assertEquals(64, top.bubble.y)
    }

    @Test fun constrainedViewportAndAnchorOutsideNeverOverlapOrLeaveSafeRegion() {
        for (width in listOf(240,320,480,840)) for (height in listOf(300,500,820)) {
            val v = FocusSize(width,height)
            val r = FocusSize(minOf(width-20,292),48)
            val b = FocusSize(width-24, height-20-12-48-120)
            val a = FocusSize(minOf(width-20,208),120)
            for (mine in listOf(true,false)) for (y in listOf(-200, 0, height/2,height+50)) {
                val p = placeMessageFocus(v,FocusRect(-50,y,width+20,y+b.height),r,b,a,mine,10,6)
                for ((pt,s) in listOf(p.reaction to r,p.bubble to b,p.menu to a)) {
                    assertTrue(pt.x >= 10 && pt.x+s.width <= width-10)
                    assertTrue(pt.y >= 10 && pt.y+s.height <= height-10)
                }
                assertEquals(p.reaction.y+r.height+6,p.bubble.y)
                assertEquals(p.bubble.y+b.height+6,p.menu.y)
            }
        }
    }

    @Test fun differentWindowOriginsAndAttachmentUnionUseSamePixelSpace() {
        val body=FocusRect(24,560,650,800)
        val attachments=FocusRect(24,816,880,980)
        assertEquals(FocusRect(24,560,880,980),body.union(attachments))
        assertEquals(FocusRect(12,460,868,880),body.union(attachments).relativeTo(12,100))
    }
    @Test fun attachmentOnlyUsesActualAttachmentAndRetiredBodyIsIgnored() {
        val tracker=MessageFocusAnchorTracker()
        assertNull(tracker.snapshot(true,false))
        val body=FocusRect(12,100,200,180)
        val attachments=FocusRect(12,190,300,260)
        tracker.body=body
        tracker.attachments=attachments
        assertEquals(body,tracker.snapshot(true,false))
        assertEquals(attachments,tracker.snapshot(false,true))
        assertEquals(body.union(attachments),tracker.snapshot(true,true))
        assertNull(tracker.snapshot(false,false))
    }
}
