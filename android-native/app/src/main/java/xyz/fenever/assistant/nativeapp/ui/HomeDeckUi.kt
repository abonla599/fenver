package xyz.fenever.assistant.nativeapp.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.animate
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.FloatState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.zIndex

private fun HomeRecommendationKind.icon(): FenverIcon = when (this) {
    HomeRecommendationKind.PLAN -> FenverIcon.Schedule
    HomeRecommendationKind.DOCUMENT -> FenverIcon.File
    HomeRecommendationKind.PROJECT -> FenverIcon.StepDone
    HomeRecommendationKind.COMMUNICATION -> FenverIcon.Mail
    HomeRecommendationKind.DECISION -> FenverIcon.TraceEye
    HomeRecommendationKind.ADMIN -> FenverIcon.License
}

/** Visual interaction belongs to the currently mounted empty viewport, not ChatScreen.
 * Key the complete composition, including the pointer coroutine, by the session scope.
 * Recomposition of unrelated conversation state can never recreate an in-flight gesture. */
@Composable
internal fun HomeDeckHost(
    deckScope: HomeDeckScope,
    starterRotation: HomeStarterRotation,
    imeLayers: HomeImeLayers,
    interactive: Boolean,
    animScaleOff: Boolean,
    validateBoundary: () -> Boolean,
    selectedRecommendation: HomeRecommendation?,
    onRecommendation: (HomeRecommendation, HomeRecommendationMode) -> Boolean,
    onSuggestion: (String) -> Boolean,
) {
    key(deckScope) {
        val motion = remember { HomeDeckMotion() }
        var expanded by remember { mutableStateOf(false) }
        var dragging by remember { mutableStateOf(false) }
        val progress = remember { mutableFloatStateOf(0f) }
        val deckVisible by remember(progress) { derivedStateOf { progress.floatValue > 0.02f } }
        val latestInteractive by rememberUpdatedState(interactive)
        val latestValidate by rememberUpdatedState(validateBoundary)
        val latestSuggestion by rememberUpdatedState(onSuggestion)
        val latestRecommendation by rememberUpdatedState(onRecommendation)
        // Snapshot once for the mounted session; recomposition, scrolling and IME
        // cannot reshuffle cards or move a focused card under the user's finger.
        val now = remember { java.util.Calendar.getInstance() }
        val recommendations = remember {
            homeRecommendations(now.get(java.util.Calendar.HOUR_OF_DAY),
                now.get(java.util.Calendar.DAY_OF_WEEK), now.get(java.util.Calendar.DAY_OF_YEAR),
                deckScope.epoch)
        }
        val quickPrompts = remember {
            // Only the current display lease and calendar day enter this local RNG.
            starterRotation.forScope(deckScope, now.get(java.util.Calendar.DAY_OF_WEEK))
        }
        fun publishBoundary() {
            expanded = motion.expanded
            dragging = motion.dragging
        }
        // Voice, drawer, settings/model picker and IME gates retain the previously settled
        // target but stop the current gesture. Parent scope unmounts on history/account changes.
        LaunchedEffect(interactive) {
            if (!interactive) {
                motion.cancel()
                publishBoundary()
            }
        }
        LaunchedEffect(expanded, dragging, animScaleOff) {
            if (dragging) return@LaunchedEffect
            val target = if (expanded) 1f else 0f
            val start = progress.floatValue
            if (animScaleOff) progress.floatValue = target
            else if (start != target) animate(initialValue = start, targetValue = target,
                animationSpec = tween(durationMillis = homeDeckSettleDurationMs(start, target),
                    easing = CubicBezierEasing(0.20f, 0f, 0.20f, 1f))) { value, _ ->
                if (!motion.dragging) progress.floatValue = value.coerceIn(0f, 1f)
            }
            if (!motion.dragging) progress.floatValue = target
        }
        BackHandler(enabled = interactive && (expanded || deckVisible)) {
            motion.setTarget(false)
            publishBoundary()
        }
        EmptyHero(expanded, progress, dragging, quickPrompts,
            recommendations = recommendations,
            imeLayers = imeLayers,
            selectedRecommendationId = selectedRecommendation?.id,
            interactive = interactive,
            onExpandedChange = { target ->
                if (latestInteractive && latestValidate()) {
                    motion.setTarget(target)
                    publishBoundary()
                }
            },
            onDragStart = {
                val accepted = motion.begin(latestInteractive && latestValidate())
                publishBoundary()
                accepted
            },
            onDrag = { delta, range ->
                // The pointer hot path reads only this host's motion and latest local gate.
                // No parent state write, Preferences read, scope serialization or network.
                progress.floatValue = motion.move(progress.floatValue, delta, range, latestInteractive)
            },
            onDragEnd = { velocity, threshold ->
                motion.finish(velocity, threshold, latestInteractive && latestValidate())
                publishBoundary()
            },
            onDragCancel = {
                motion.cancel()
                publishBoundary()
            },
            onRecommendation = { recommendation, mode ->
                // The original expanded list stays mounted and retains its scroll.
                // Only the parent composer may acquire a selection lease.
                if (latestInteractive && latestValidate()) latestRecommendation(recommendation, mode)
            },
            onSuggestion = { text ->
                // The owner checks actual identity/server/session before writing the draft.
                if (latestInteractive && latestSuggestion(text)) {
                    motion.setTarget(false)
                    publishBoundary()
                }
            })
    }
}

/* Fixed home viewport. Progress changes only layer transforms/opacity. The normal
 * conversation list and measured composer never participate in the animation. */
@Composable
internal fun EmptyHero(expanded: Boolean, progress: FloatState, dragging: Boolean,
                      quickPrompts: List<String>, recommendations: List<HomeRecommendation>,
                      imeLayers: HomeImeLayers,
                      selectedRecommendationId: String?, onRecommendation: (HomeRecommendation, HomeRecommendationMode) -> Unit,
                      onExpandedChange: (Boolean) -> Unit,
                      onDragStart: () -> Boolean, onDrag: (Float, Float) -> Unit,
                      onDragEnd: (Float, Float) -> Unit, onDragCancel: () -> Unit,
                      interactive: Boolean = true, onSuggestion: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val compactReady by remember(progress, dragging, expanded) {
        derivedStateOf { !expanded && !dragging && progress.floatValue <= 0.001f }
    }
    val fullyReady by remember(progress, dragging, expanded) {
        derivedStateOf { expanded && !dragging && progress.floatValue >= 0.999f }
    }
    val latestChange by rememberUpdatedState(onExpandedChange)
    val latestStart by rememberUpdatedState(onDragStart)
    val latestDrag by rememberUpdatedState(onDrag)
    val latestEnd by rememberUpdatedState(onDragEnd)
    val latestCancel by rememberUpdatedState(onDragCancel)
    val dragRange = with(LocalDensity.current) { 100.dp.toPx() }
    val flingThreshold = with(LocalDensity.current) { 500.dp.toPx() }
    val scroll = rememberScrollState()
    // One observer owns the entire viewport in both directions. The expanded list keeps
    // scrolling until it reaches its top; the following downward movement belongs to the deck.
    // Until intent is established, taps and sideways swipes remain untouched.
    val gesture = if (interactive) Modifier.pointerInput(dragRange, flingThreshold, expanded, scroll) {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
            val tracker = VelocityTracker()
            val slop = viewConfiguration.touchSlop
            var claimed = false
            var verticalIntent = false
            try {
                while (true) {
                    val event = awaitPointerEvent(PointerEventPass.Initial)
                    val change = event.changes.firstOrNull { it.id == down.id } ?: break
                    if (event.changes.any { it.id != down.id && it.pressed } || change.isConsumed) break
                    if (!change.pressed) {
                        if (claimed) {
                            tracker.addPosition(change.uptimeMillis, change.position)
                            change.consume()
                            claimed = false
                            latestEnd(tracker.calculateVelocity().y, flingThreshold)
                        }
                        break
                    }
                    val dy = change.position.y - down.position.y
                    val dx = change.position.x - down.position.x
                    val stepY = change.position.y - change.previousPosition.y
                    if (!claimed) {
                        if (!verticalIntent) {
                            if (kotlin.math.abs(dx) > slop && kotlin.math.abs(dx) >= kotlin.math.abs(dy)) break
                            if (kotlin.math.abs(dy) <= slop) continue
                            if (!expanded && dy > 0f) break
                        }
                        val firstDelta = homeDeckClaimDelta(expanded, scroll.value > 0,
                            verticalIntent, dy, stepY, slop)
                        verticalIntent = true
                        // At nonzero scroll, or when moving up in the expanded view, don't
                        // consume anything. Keep observing subsequent events for top-edge handoff.
                        if (firstDelta == null) continue
                        if (!latestStart()) break
                        claimed = true
                        // Track only the deck gesture, not velocity accumulated scrolling the list.
                        tracker.addPosition(change.previousUptimeMillis, change.previousPosition)
                        tracker.addPosition(change.uptimeMillis, change.position)
                        change.consume()
                        latestDrag(firstDelta, dragRange)
                    } else {
                        tracker.addPosition(change.uptimeMillis, change.position)
                        change.consume()
                        latestDrag(stepY, dragRange)
                    }
                }
            } finally {
                if (claimed) latestCancel()
            }
        }
    } else Modifier
    val weekdayGreeting = remember {
        val day = java.util.Calendar.getInstance().get(java.util.Calendar.DAY_OF_WEEK)
        "星期" + listOf("日", "一", "二", "三", "四", "五", "六")[day - 1] + "愉快"
    }
    BoxWithConstraints(Modifier.fillMaxSize().clipToBounds().testTag("home-deck-viewport")
        .then(gesture).padding(horizontal = 12.dp)) {
        // Reserve room visually for independent quick questions, without measuring the
        // composer differently. The centre and all final card endpoints stay fixed.
        val density = LocalDensity.current
        val fontScale = density.fontScale.coerceAtLeast(1f)
        val compactCardHeight = (72f * fontScale).dp
        // The heading can wrap independently of fontScale. Budget the visible stack
        // before placing the bottom overlay, without waiting for a second frame.
        val headingWidth = Constraints(maxWidth = constraints.maxWidth)
        val measurer = rememberTextMeasurer()
        val greetingPx = measurer.measure(weekdayGreeting, MaterialTheme.typography.bodyMedium,
            constraints = headingWidth).size.height
        val titlePx = measurer.measure("今天，想推进哪件事？", MaterialTheme.typography.titleLarge,
            constraints = headingWidth).size.height
        val peekPx = with(density) { 8.dp.toPx() }
        val requiredPx = with(density) {
            14.dp.roundToPx() * 2 + greetingPx + 5.dp.roundToPx() + titlePx +
                compactCardHeight.roundToPx() + peekPx * (recommendations.size - 1)
        }
        val compactSpace = maxOf(158f * fontScale, with(density) { requiredPx.toDp().value })
        val quickHeight = minOf(150f * fontScale, (maxHeight.value - compactSpace).coerceAtLeast(0f))
        val collapsedLift = ((maxHeight.value - quickHeight - compactSpace) * 0.5f)
            .coerceAtLeast(0f).dp
        val liftPx = with(LocalDensity.current) { collapsedLift.toPx() }
        LaunchedEffect(expanded) {
            if (!expanded && scroll.value != 0) scroll.scrollTo(0)
        }
        // The parent owns claimed deltas. Do not toggle the child scroll node at drag start
        // or the animation endpoint; only its stable expanded target changes scrolling.
        Column(Modifier.fillMaxSize().verticalScroll(scroll, enabled = expanded && interactive)
            .padding(top = 14.dp, bottom = 12.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Box(Modifier.fillMaxWidth().testTag("home-deck-handle").zIndex(1f)
                .then(if (imeLayers.focusMode) Modifier.clearAndSetSemantics {}
                else if (expanded && interactive) Modifier.semantics(mergeDescendants = true) {
                    customActions = listOf(CustomAccessibilityAction("收起推荐") {
                        latestChange(false)
                        true
                    })
                } else Modifier)) {
                Column(Modifier.fillMaxWidth().graphicsLayer {
                    val normalPx = liftPx * (1f - progress.floatValue)
                    translationY = imeLayers.headingTranslation(normalPx, 14.dp.toPx(),
                        scroll.value.toFloat(), size.height, progress.floatValue <= 0.001f)
                }, horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(5.dp)) {
                    Text(weekdayGreeting, style = MaterialTheme.typography.bodyMedium,
                        color = scheme.onSurfaceVariant, textAlign = TextAlign.Center)
                    Text("今天，想推进哪件事？", style = MaterialTheme.typography.titleLarge,
                        color = scheme.onSurface, textAlign = TextAlign.Center)
                }
            }
            Box(Modifier.widthIn(max = 440.dp).fillMaxWidth()
                .graphicsLayer {
                    compositingStrategy = CompositingStrategy.ModulateAlpha
                    alpha = imeLayers.recommendationOpacity()
                }.then(if (interactive) Modifier else Modifier.clearAndSetSemantics {})) {
                // One composed tree. Resolve the common natural height from width-dependent
                // intrinsics, then measure each actual card once. Progress is read only by
                // the placement layers, not composition, measurement, or geometry.
                Layout(modifier = Modifier.fillMaxWidth(), content = {
                    recommendations.forEachIndexed { index, recommendation ->
                        HomeRecommendationCard(recommendation,
                            modifier = Modifier.testTag("home-deck-card-$index").then(
                                // The selected card is redrawn only in the responsive focus layer.
                                if (selectedRecommendationId == recommendation.id) Modifier.graphicsLayer { alpha = 0f }
                                else Modifier), enabled = fullyReady && interactive,
                            progress = progress, index = index, compactHeight = compactCardHeight,
                            onBodyClick = { onRecommendation(recommendation, HomeRecommendationMode.BODY) },
                            onActionClick = { onRecommendation(recommendation, HomeRecommendationMode.ACTION) })
                    }
                }) { measurables, constraints ->
                    val width = constraints.maxWidth
                    val count = measurables.size
                    val cardHeight = measurables.maxOf { it.minIntrinsicHeight(width) }.coerceAtLeast(1)
                    val gap = 8.dp.roundToPx()
                    val cards = measurables.map { it.measure(Constraints.fixed(width, cardHeight)) }
                    val expandedHeight = cardHeight * count + gap * (count - 1)
                    layout(width, expandedHeight.coerceIn(constraints.minHeight, constraints.maxHeight)) {
                        cards.forEachIndexed { index, card ->
                            val finalY = (cardHeight + gap) * index
                            card.placeRelativeWithLayer(0, finalY, zIndex = (count - index).toFloat()) {
                                val p = progress.floatValue.coerceIn(0f, 1f)
                                val collapsedY = liftPx + peekPx * index
                                translationY = homeDeckLayerTranslation(collapsedY, finalY.toFloat(), p)
                                // Shape reveal is draw-only inside the card. Never scale
                                // glyphs or the CTA with the surface geometry.
                            }
                        }
                    }
                }
                // Only the compact summary is overlaid; the actual measured cards above
                // supply the visible surfaces and rear peeks throughout the transition.
                // Never crossfade the complete card stack into a second stack.
                CompactHomeRecommendation(recommendations.first(), compactCardHeight,
                    modifier = Modifier.fillMaxWidth().testTag("home-deck-compact").graphicsLayer {
                        val p = progress.floatValue.coerceIn(0f, 1f)
                        translationY = liftPx * (1f - p)
                        alpha = homeDeckCompactContentAlpha(p)
                    },
                    enabled = compactReady && interactive,
                    onOpen = { latestChange(true) })
            }
        }
        // Quick questions are a bottom-aligned overlay in the same fixed viewport.
        // They never alter composerPx or the deck's available height during a gesture.
        if ((interactive || imeLayers.keepsStartersMounted) && quickHeight >= 48f) {
            HomeStarterRows(quickPrompts, maxHeight = quickHeight.dp, enabled = compactReady && interactive,
                modifier = Modifier.align(Alignment.BottomCenter).testTag("home-quick-rows")
                    .graphicsLayer {
                        compositingStrategy = CompositingStrategy.ModulateAlpha
                        translationY = imeLayers.quickRowsTranslation()
                        alpha = (1f - progress.floatValue).coerceIn(0f, 1f) * imeLayers.quickRowsOpacity(liftPx)
                    },
                onSuggestion = onSuggestion)
        }
    }
}

@Composable
private fun CompactHomeRecommendation(recommendation: HomeRecommendation, compactHeight: Dp,
                                      modifier: Modifier, enabled: Boolean, onOpen: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    // This overlay is text and click target only: the actual front card supplies
    // the shape, fill and border, and the other actual cards supply the peeks.
    Row(modifier.widthIn(max = 440.dp).fillMaxWidth()
        .clip(RoundedCornerShape(20.dp))
        .then(if (enabled) Modifier.clickable(onClickLabel = "展开推荐", onClick = onOpen)
            else Modifier.clearAndSetSemantics {})
        .heightIn(min = compactHeight).padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        FenverIcon(recommendation.kind.icon(), scheme.primary, Modifier.size(22.dp))
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(recommendation.title, style = MaterialTheme.typography.titleMedium,
                color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(recommendation.description, style = MaterialTheme.typography.bodySmall,
                color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        FenverIcon(FenverIcon.ChevronDown, scheme.onSurfaceVariant, Modifier.size(16.dp))
    }
}

@Composable
private fun HomeRecommendationCard(recommendation: HomeRecommendation, modifier: Modifier = Modifier,
                                   enabled: Boolean = true, progress: FloatState, index: Int, compactHeight: Dp,
                                   onBodyClick: () -> Unit, onActionClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    // One fixed-size measured card. During drag only placement and draw scopes
    // read progress. Reveal an actual rounded surface at its interpolated height
    // and width rather than scaling the layer (and squashing all of its glyphs).
    Box(modifier.drawWithCache {
        val outline = Path()
        val radius = 20.dp.toPx()
        val stroke = 1.dp.toPx()
        val compactHeightPx = compactHeight.toPx()
        onDrawWithContent {
            val p = progress.floatValue.coerceIn(0f, 1f)
            val width = size.width * homeDeckLayerScale(1f - index * 0.045f, p)
            val height = homeDeckVisibleHeight(compactHeightPx, size.height, p)
            val inset = (size.width - width) * 0.5f
            val r = radius.coerceAtMost(height * 0.5f)
            outline.reset()
            outline.addRoundRect(RoundRect(Rect(inset, 0f, inset + width, height), radiusX = r, radiusY = r))
            clipPath(outline) {
                drawRoundRect(scheme.surface, topLeft = Offset(inset, 0f),
                    size = Size(width, height), cornerRadius = CornerRadius(r))
                this@onDrawWithContent.drawContent()
                drawRoundRect(scheme.outline, topLeft = Offset(inset + stroke * 0.5f, stroke * 0.5f),
                    size = Size((width - stroke).coerceAtLeast(0f), (height - stroke).coerceAtLeast(0f)),
                    cornerRadius = CornerRadius((r - stroke * 0.5f).coerceAtLeast(0f)), style = Stroke(stroke))
            }
        }
    }.then(if (enabled) Modifier.clickable(role = Role.Button,
        onClickLabel = "围绕此内容展开对话", onClick = onBodyClick)
        else Modifier.clearAndSetSemantics {})) {
        Column(Modifier.fillMaxSize().graphicsLayer {
            alpha = homeDeckDetailAlpha(index, progress.floatValue)
        }.padding(horizontal = 16.dp, vertical = 14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                FenverIcon(recommendation.kind.icon(), scheme.primary, Modifier.size(22.dp))
                Text(recommendation.title, style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
            }
            Text(recommendation.description, style = MaterialTheme.typography.bodyMedium,
                color = scheme.onSurfaceVariant)
            Spacer(Modifier.weight(1f))
            val actionShape = RoundedCornerShape(24.dp)
            Box(Modifier.fillMaxWidth().clip(actionShape)
                .border(BorderStroke(1.dp, scheme.outline), actionShape)
                .then(if (enabled) Modifier.clickable(role = Role.Button, onClickLabel = recommendation.action, onClick = onActionClick) else Modifier)
                .heightIn(min = 48.dp).padding(horizontal = 12.dp, vertical = 8.dp),
                contentAlignment = Alignment.Center) {
                Text(recommendation.action, style = MaterialTheme.typography.labelLarge, color = scheme.onSurface)
            }
        }
    }
}

/** The focus card is measured inside the live, IME-resized message viewport.
 * The list underneath is a stable sibling, not remounted or blurred every frame.
 * A tap outside dismisses; the card itself has no second action or send affordance.
 */
@Composable
internal fun HomeSuggestionFocusOverlay(recommendation: HomeRecommendation,
                                       bodyContext: Boolean,
                                       interactive: Boolean,
                                       animScaleOff: Boolean,
                                       onDismiss: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val latestDismiss by rememberUpdatedState(onDismiss)
    val reveal = remember(recommendation.id) { mutableFloatStateOf(if (animScaleOff) 1f else 0f) }
    LaunchedEffect(recommendation.id, animScaleOff) {
        if (animScaleOff) reveal.floatValue = 1f
        else animate(reveal.floatValue, 1f, animationSpec = tween(180,
            easing = CubicBezierEasing(0.2f, 0f, 0.2f, 1f))) { value, _ ->
            reveal.floatValue = value.coerceIn(0f, 1f)
        }
    }
    Box(Modifier.fillMaxSize().clipToBounds().testTag("home-recommendation-focus")
        .then(if (interactive) Modifier else Modifier.clearAndSetSemantics {})) {
        Box(Modifier.fillMaxSize()
            .drawBehind { drawRect(scheme.background.copy(alpha = 0.78f * reveal.floatValue)) }
            .then(if (interactive) Modifier.clickable(
                interactionSource = remember { MutableInteractionSource() }, indication = null,
                onClickLabel = "返回推荐列表", onClick = { latestDismiss() })
            else Modifier.clearAndSetSemantics {}))
        val shape = RoundedCornerShape(20.dp)
        Column(Modifier.align(Alignment.Center).padding(horizontal = 12.dp, vertical = 8.dp)
            .widthIn(max = 440.dp).fillMaxWidth()
            .graphicsLayer {
                alpha = reveal.floatValue
                translationY = 12.dp.toPx() * (1f - reveal.floatValue)
            }
            .clip(shape).background(scheme.surface)
            .border(BorderStroke(1.dp, scheme.outline), shape)
            // A tap on the focused card is not a tap on the backdrop.
            .pointerInput(recommendation.id) { detectTapGestures(onTap = {}) }
            .verticalScroll(rememberScrollState(), enabled = interactive)
            .padding(horizontal = 16.dp, vertical = 18.dp)
            .testTag("home-focused-recommendation-card"),
            verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                FenverIcon(recommendation.kind.icon(), scheme.primary, Modifier.size(28.dp))
                Text(recommendation.title, style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
            }
            Text(recommendation.description, style = MaterialTheme.typography.bodyMedium,
                color = scheme.onSurfaceVariant)
            if (bodyContext) Text("发送文字时将带上此主题", style = MaterialTheme.typography.labelMedium,
                color = scheme.primary)
        }
    }
}

/** Empty-chat starters are plain text rows, separate from contextual follow-ups. */
@Composable
private fun HomeStarterRows(prompts: List<String>, maxHeight: Dp, enabled: Boolean,
                            modifier: Modifier = Modifier, onSuggestion: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val scroll = rememberScrollState()
    // A transparent, disabled overlay must not win hit-testing over the open card list.
    Column(modifier.widthIn(max = 440.dp).fillMaxWidth().heightIn(max = maxHeight)
        .clipToBounds().then(if (enabled) Modifier.verticalScroll(scroll) else Modifier.clearAndSetSemantics {})
        .padding(bottom = 2.dp)) {
        prompts.take(3).forEach { text ->
            val icon = when (homeStarterKind(text)) {
                HomeStarterKind.CREATIVE -> FenverIcon.Star
                HomeStarterKind.LIFE -> FenverIcon.Schedule
                HomeStarterKind.EXPLORE -> FenverIcon.TraceEye
                HomeStarterKind.LEARN -> FenverIcon.File
            }
            // Only the actual suggestion (icon, label and modest padding) is
            // tappable. The full-width column still owns layout/vertical scroll;
            // the blank area beside a short prompt must not fill the composer.
            Row(Modifier.heightIn(min = 48.dp)
                .then(if (enabled) Modifier.clickable(onClickLabel = "填入输入框") { onSuggestion(text) }
                    else Modifier.clearAndSetSemantics {})
                .padding(horizontal = 8.dp, vertical = 5.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                FenverIcon(icon, scheme.onSurfaceVariant, Modifier.size(18.dp))
                Text(text, style = MaterialTheme.typography.bodyMedium, color = scheme.onSurface)
            }
        }
    }
}
