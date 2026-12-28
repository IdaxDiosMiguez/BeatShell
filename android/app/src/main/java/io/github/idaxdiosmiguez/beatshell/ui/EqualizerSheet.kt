package io.github.idaxdiosmiguez.beatshell.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.setProgress
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.idaxdiosmiguez.beatshell.core.Eq
import io.github.idaxdiosmiguez.beatshell.core.Library
import kotlin.math.roundToInt

private fun db(v: Float): String {
    val r = (v * 2).roundToInt() / 2f
    return (if (r > 0) "+" else "") + if (r == r.toInt().toFloat()) "${r.toInt()}" else "$r".replace('.', ',')
}

/** Ecualizador: ajustes ya hechos y diez bandas para tocar. Se oye mientras lo mueves. */
@Composable
fun ColumnScope.EqualizerContent(library: Library) {
    val c = LocalBs.current
    val s by library.sound.collectAsState()
    val names = Eq.PRESETS.map { it.name } + Eq.CUSTOM
    val chips = rememberLazyListState()
    LaunchedEffect(Unit) { chips.scrollToItem((names.indexOf(s.preset) - 1).coerceAtLeast(0)) }
    Column(Modifier.fillMaxWidth().weight(1f, fill = false).verticalScroll(rememberScrollState())) {
        SheetTitle("Ecualizador", Eq.preset(s.preset)?.hint ?: "Tu propio ajuste: arrastra las barras")
        LazyRow(Modifier.fillMaxWidth().selectableGroup(), state = chips, contentPadding = PaddingValues(horizontal = 18.dp, vertical = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(names, key = { it }) { name ->
                val on = name == s.preset
                val shape = RoundedCornerShape(50)
                Box(
                    Modifier.clip(shape).then(if (on) Modifier.background(c.accent) else Modifier.frost(shape))
                        .selectable(on, role = Role.RadioButton) { library.setSound(s.copy(preset = name)) }
                        .heightIn(min = 44.dp).padding(horizontal = 17.dp),
                    contentAlignment = Alignment.Center,
                ) { Text(name, color = if (on) c.accentText else c.text, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1) }
            }
        }
        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp)) {
            s.gains.forEachIndexed { i, g ->
                Band(Eq.LABELS[i], g, Modifier.weight(1f)) { library.setSound(library.sound.value.withBand(i, it)) }
            }
        }
        Spacer(Modifier.height(4.dp))
    }
}

@Composable
private fun Band(label: String, gain: Float, modifier: Modifier, onChange: (Float) -> Unit) {
    val c = LocalBs.current
    var height by remember { mutableFloatStateOf(1f) }
    var drag by remember { mutableStateOf<Float?>(null) }
    val change by rememberUpdatedState(onChange)
    val current by rememberUpdatedState(gain)
    // Al elegir un ajuste las barras van a su sitio; al arrastrar, siguen al dedo.
    val shown by animateFloatAsState(gain, if (drag != null) spring(1f, 10_000f) else spring(0.75f, 400f), label = "band")
    fun at(y: Float) = ((0.5f - y / height) * 2 * Eq.RANGE_DB).coerceIn(-Eq.RANGE_DB, Eq.RANGE_DB)
    /** A pasos de medio dB, con un imán en el 0. */
    fun snap(v: Float) = if (v in -0.6f..0.6f) 0f else (v * 2).roundToInt() / 2f
    Column(modifier, horizontalAlignment = Alignment.CenterHorizontally) {
        Text(db(gain), color = if (gain != 0f) c.accent else c.faint, fontSize = 11.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
        Canvas(
            Modifier.fillMaxWidth().height(168.dp).padding(vertical = 6.dp)
                .semantics {
                    contentDescription = "$label hercios"
                    stateDescription = "${db(gain)} decibelios"
                    progressBarRangeInfo = ProgressBarRangeInfo(gain, -Eq.RANGE_DB..Eq.RANGE_DB)
                    setProgress { change(snap(it)); true }
                }
                .pointerInput(Unit) { detectTapGestures(onDoubleTap = { change(0f) }) { change(snap(at(it.y))) } }
                .draggable(
                    rememberDraggableState { d ->
                        val v = ((drag ?: current) - d / height * 2 * Eq.RANGE_DB).coerceIn(-Eq.RANGE_DB, Eq.RANGE_DB)
                        drag = v
                        change(snap(v))
                    },
                    Orientation.Vertical, onDragStarted = { drag = current }, onDragStopped = { drag = null },
                ),
        ) {
            height = size.height.coerceAtLeast(1f)
            val w = 8.dp.toPx()
            val x = (size.width - w) / 2
            val mid = size.height / 2
            val r = CornerRadius(w / 2)
            drawRoundRect(c.text.copy(alpha = 0.14f), Offset(x, 0f), Size(w, size.height), r)
            val y = mid - shown / Eq.RANGE_DB * mid
            if (shown != 0f) drawRoundRect(c.accent, Offset(x, minOf(y, mid)), Size(w, kotlin.math.abs(y - mid)), r)
            drawRect(c.text.copy(alpha = 0.3f), Offset(x - 3.dp.toPx(), mid - 0.5.dp.toPx()), Size(w + 6.dp.toPx(), 1.dp.toPx()))
            val knob = Size(22.dp.toPx(), 12.dp.toPx())
            drawRoundRect(if (drag != null) c.accent else c.text, Offset((size.width - knob.width) / 2, (y - knob.height / 2).coerceIn(0f, size.height - knob.height)),
                knob, CornerRadius(knob.height / 2))
        }
        Text(label, color = c.muted, fontSize = 11.sp, maxLines = 1)
    }
}
