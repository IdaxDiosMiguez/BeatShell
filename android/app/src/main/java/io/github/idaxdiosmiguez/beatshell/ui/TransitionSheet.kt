package io.github.idaxdiosmiguez.beatshell.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.AutoFixHigh
import androidx.compose.material.icons.rounded.ChevronLeft
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.DoneAll
import androidx.compose.material.icons.rounded.JoinInner
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.idaxdiosmiguez.beatshell.core.BeatShellError
import io.github.idaxdiosmiguez.beatshell.core.Mix
import io.github.idaxdiosmiguez.beatshell.core.MixStyle
import io.github.idaxdiosmiguez.beatshell.core.Track
import io.github.idaxdiosmiguez.beatshell.core.Transition
import io.github.idaxdiosmiguez.beatshell.core.Waveform
import io.github.idaxdiosmiguez.beatshell.core.between
import io.github.idaxdiosmiguez.beatshell.core.fmtTime
import io.github.idaxdiosmiguez.beatshell.core.songId
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

private fun dec(v: Double) = (v * 10).roundToInt().let { if (it % 10 == 0) "${it / 10}" else "${it / 10},${it % 10}" }
private fun stamp(seconds: Double) = max(0.0, seconds).let { s -> (s * 10).roundToInt().let { "${fmtTime(it / 10 + 0.0)},${it % 10}" } }

/** «Graves · 8 s», para la lista. */
fun describe(t: Transition) = if (t.style == MixStyle.CUT) t.style.label else "${t.style.label} · ${dec(t.seconds)} s"

/** Lo que sale entre dos canciones de la playlist al editar sus transiciones. */
@Composable
fun TransitionChip(t: Transition?, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val c = LocalBs.current
    val shape = RoundedCornerShape(50)
    Row(modifier.fillMaxWidth().padding(horizontal = 20.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.width(46.dp), contentAlignment = Alignment.Center) {
            Box(Modifier.width(2.dp).height(48.dp).background(if (t != null) c.accent.copy(alpha = 0.55f) else c.hairline))
        }
        Spacer(Modifier.width(9.dp))
        Box(Modifier.heightIn(min = 48.dp).clip(shape).clickable(role = Role.Button, onClick = onClick), contentAlignment = Alignment.CenterStart) {
            Row(
                Modifier.then(if (t != null) Modifier.clip(shape).background(c.accent.copy(alpha = 0.18f)) else Modifier.frost(shape))
                    .heightIn(min = 34.dp).padding(start = 10.dp, end = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(if (t != null) Icons.Rounded.JoinInner else Icons.Rounded.Add, null, tint = if (t != null) c.accent else c.muted, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(7.dp))
                Text(t?.let(::describe) ?: "Añadir transición", color = if (t != null) c.accent else c.muted, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
            }
        }
    }
}

/** El editor: las dos ondas enfrentadas, cómo se mezclan y cuánto. Se guarda solo, al soltar. */
@Composable
fun ColumnScope.TransitionContent(vm: MainViewModel, playlistId: String, start: Int, add: Boolean, dismiss: () -> Unit) {
    val c = LocalBs.current
    val playlists by vm.library.playlists.collectAsState()
    val p = playlists.firstOrNull { it.id == playlistId }
    var index by remember { mutableIntStateOf(start) }
    if (p == null || index >= p.tracks.lastIndex) {
        LaunchedEffect(Unit) { dismiss() }
        return
    }
    val a = p.tracks[index]
    val b = p.tracks[index + 1]
    val pair = a.songId to b.songId
    var wa by remember(pair) { mutableStateOf(vm.waves.ready(a)) }
    var wb by remember(pair) { mutableStateOf(vm.waves.ready(b)) }
    var error by remember(pair) { mutableStateOf<String?>(null) }
    var adding by remember { mutableStateOf(add) }
    val read = remember(pair) { mutableStateMapOf<Int, Float>() }  // cuánto se lleva leído de cada una
    val saved = remember(p.transitions, pair) { p.transitions.between(a, b) }
    // Mientras se arrastra manda el borrador; al soltar se guarda.
    var draft by remember(pair) { mutableStateOf<Transition?>(null) }
    val t = draft ?: saved

    fun save(new: Transition) { draft = null; vm.library.setTransitions(playlistId, listOf(new)) }
    fun fitted(new: Transition): Transition { val x = wa; val y = wb; return if (x != null && y != null) Mix.fit(new, x, y) else new }
    fun create() {
        val x = wa; val y = wb
        save(if (x != null && y != null) Mix.auto(a, b, x, y) else Transition(a.songId, b.songId, seconds = 6.0))
    }

    LaunchedEffect(pair) {
        error = null
        try {
            coroutineScope {
                launch { wa = vm.waves.read(a) { read[0] = it } }
                launch { wb = vm.waves.read(b) { read[1] = it } }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: BeatShellError) {
            error = e.message
        }
        if (adding && vm.library.playlist(playlistId)?.transitions?.between(a, b) == null) create()
        adding = false
    }

    Column(Modifier.fillMaxWidth().weight(1f, fill = false).verticalScroll(rememberScrollState())) {
        Row(Modifier.fillMaxWidth().padding(start = 22.dp, end = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Transición", fontWeight = FontWeight.ExtraBold, fontSize = 20.sp, color = c.text)
                Text("${index + 1} de ${p.tracks.size - 1}", color = c.muted, fontSize = 13.sp)
            }
            IconButton({ index-- }, enabled = index > 0) { Icon(Icons.Rounded.ChevronLeft, "Transición anterior", tint = if (index > 0) c.text else c.faint.copy(alpha = 0.4f)) }
            val more = index + 1 < p.tracks.lastIndex
            IconButton({ index++ }, enabled = more) { Icon(Icons.Rounded.ChevronRight, "Transición siguiente", tint = if (more) c.text else c.faint.copy(alpha = 0.4f)) }
        }
        val step = t?.takeIf { it.sync }?.beat?.takeIf { it > 0 } ?: 0.2
        SongLine(a, "Sale", t?.let { stamp(it.window(wa?.duration ?: a.duration ?: 0.0).first) }) { d ->
            t?.let { save(fitted(it.copy(out = max(0.0, it.window(wa?.duration ?: a.duration ?: 0.0).first + d * step)))) }
        }
        Waves(vm, p.id, a, b, wa, wb, t ?: Transition(a.songId, b.songId, seconds = 6.0), t != null, error,
            progress = ((if (wa != null) 1f else read[0] ?: 0f) + (if (wb != null) 1f else read[1] ?: 0f)) / 2,
            onDrag = { draft = it }, onDone = { draft?.let { save(fitted(it)) } })
        SongLine(b, "Entra", t?.let { stamp(it.start) }) { d -> t?.let { save(fitted(it.copy(start = max(0.0, it.start + d * step)))) } }

        if (t == null) {
            Row(Modifier.fillMaxWidth().padding(18.dp), horizontalArrangement = Arrangement.Center) {
                val loading = wa == null && error == null || wb == null && error == null
                PillButton(if (loading) "Escuchando las canciones…" else "Añadir transición", primary = !loading, icon = if (loading) null else Icons.Rounded.Add) { if (!loading) create() }
            }
        } else Controls(vm, p.id, index, t, wa, wb, onDraft = { draft = it }, onSave = { save(fitted(it)) }, onAuto = ::create)
        Spacer(Modifier.height(6.dp))
    }
}

@Composable
private fun SongLine(t: Track, what: String, at: String?, onNudge: (Int) -> Unit) {
    val c = LocalBs.current
    Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Cover(t.cover, Modifier.size(38.dp), radius = 10.dp)
        Spacer(Modifier.width(11.dp))
        Column(Modifier.weight(1f)) {
            Text(t.title, color = c.text, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(t.displayArtist, color = c.muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (at != null) {
            IconButton({ onNudge(-1) }, Modifier.size(44.dp)) { Icon(Icons.Rounded.ChevronLeft, "$what un poco antes", tint = c.muted) }
            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.width(56.dp)) {
                Text(what, color = c.faint, fontSize = 11.sp, lineHeight = 13.sp)
                Text(at, color = c.text, fontSize = 13.sp, lineHeight = 16.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
            }
            IconButton({ onNudge(1) }, Modifier.size(44.dp)) { Icon(Icons.Rounded.ChevronRight, "$what un poco después", tint = c.muted) }
        } else Spacer(Modifier.height(48.dp))
    }
}

/** La que sale arriba y la que entra abajo, en el mismo reloj: lo que se ve enfrentado suena a la vez. */
@Composable
private fun Waves(
    vm: MainViewModel, playlistId: String, a: Track, b: Track, wa: Waveform?, wb: Waveform?, t: Transition, real: Boolean, error: String?,
    progress: Float,
    onDrag: (Transition) -> Unit, onDone: () -> Unit,
) {
    val c = LocalBs.current
    val ui by vm.player.state.collectAsState()
    val playing by vm.player.progress.collectAsState()
    val (out, length) = t.window(wa?.duration ?: a.duration ?: 0.0)
    val margin = max(4.0, length * 0.55)
    val view by animateFloatAsState((length + 2 * margin).toFloat(), label = "view")
    val lead = (view - length) / 2
    val now by rememberUpdatedState(t.copy(out = out))
    val ready by rememberUpdatedState(real && wa != null && wb != null)
    val scale by rememberUpdatedState(view)
    // Por dónde va, si está sonando justo esto: en segundos desde que empieza la mezcla.
    val cursor = ui.current?.takeIf { it.mix == playlistId }?.let { cur ->
        val pos = playing.positionMs / 1000.0
        when (cur.songId) {
            b.songId -> pos - t.start
            a.songId -> pos - out
            else -> null
        }
    }
    Box(
        Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 8.dp).height(148.dp).clip(RoundedCornerShape(22.dp))
            .background(c.text.copy(alpha = 0.06f)),
        contentAlignment = Alignment.Center,
    ) {
        Canvas(
            Modifier.fillMaxSize()
                .semantics { contentDescription = "Ondas de las dos canciones. Arrastra la de arriba o la de abajo para moverla" }
                .pointerInput(Unit) {
                    var top = true
                    var from = now
                    var moved = 0f
                    detectHorizontalDragGestures(
                        onDragStart = { top = it.y < size.height / 2; from = now; moved = 0f },
                        onDragEnd = onDone, onDragCancel = onDone,
                    ) { change, d ->
                        if (!ready) return@detectHorizontalDragGestures
                        change.consume()
                        moved += d
                        val s = -moved / size.width * scale.toDouble()
                        onDrag(if (top) from.copy(out = max(0.0, from.out!! + s)) else from.copy(start = max(0.0, from.start + s)))
                    }
                },
        ) {
            val w = size.width
            val mid = size.height / 2
            fun x(rel: Double) = ((rel + lead) / view * w).toFloat()
            val x0 = x(0.0)
            val x1 = x(length)
            if (real) drawRect(c.accent.copy(alpha = 0.12f), Offset(x0, 0f), Size(max(2f, x1 - x0), size.height))
            val pitch = 4.dp.toPx()
            val bar = 2.5.dp.toPx()
            val round = CornerRadius(bar / 2)
            val count = (w / pitch).toInt()
            val full = mid - 12.dp.toPx()
            for (i in 0 until count) {
                val r0 = (i * pitch / w * view - lead).toDouble()
                val r1 = r0 + pitch / w * view
                val (da, db) = Mix.automation(t.style, (r0 + r1) / 2 / length, t.swap)
                fun draw(wave: Waveform, from: Double, to: Double, gain: Double, low: Double, up: Boolean) {
                    val i0 = (from * Waveform.FPS).toInt()
                    if (to <= 0 || i0 >= wave.level.size) return
                    var level = 0f
                    var bass = 0f
                    for (k in max(0, i0)..min(wave.level.lastIndex, max(i0, (to * Waveform.FPS).toInt()))) {
                        level = max(level, wave.level[k]); bass = max(bass, wave.bass[k])
                    }
                    fun one(v: Float, color: Color) {
                        val h = max(bar, v * full)
                        drawRoundRect(color, Offset(i * pitch, if (up) mid - 1.dp.toPx() - h else mid + 1.dp.toPx()), Size(bar, h), round)
                    }
                    one(level, c.text.copy(alpha = 0.16f))
                    if (real && gain > 0.02) {
                        one(level * gain.toFloat(), c.text.copy(alpha = 0.62f))
                        if (low > 0.02) one(bass * (gain * low).toFloat(), c.accent)
                    }
                }
                if (wa != null) {
                    fun at(r: Double) = out + if (r > 0) r * t.rate else r
                    val g = if (r0 >= length) 0.0 else if (r1 <= 0) 1.0 else da.gain
                    draw(wa, at(r0), at(r1), g, if (r1 <= 0) 1.0 else da.low, true)
                }
                if (wb != null) {
                    val g = if (r1 <= 0) 0.0 else if (r0 >= length) 1.0 else db.gain
                    draw(wb, t.start + r0, t.start + r1, g, if (r0 >= length) 1.0 else db.low, false)
                }
            }
            // Los golpes de cada una: cuando coinciden, va cuadrada.
            fun ticks(wave: Waveform?, origin: Double, speed: Double, y: Float) {
                val g = wave?.beat(origin + length / 2) ?: return
                if (g.period <= 0 || g.period / speed / view * w < 5.dp.toPx()) return
                var beat = g.snap(origin - lead * speed)
                while (beat < origin + (view - lead) * speed) {
                    if (beat >= 0) drawCircle(c.text.copy(alpha = 0.45f), 1.5.dp.toPx(), Offset(x((beat - origin) / speed), y))
                    beat += g.period
                }
            }
            ticks(wa, out, t.rate, 6.dp.toPx())
            ticks(wb, t.start, 1.0, size.height - 6.dp.toPx())
            if (cursor != null && cursor > -lead && cursor < view - lead) {
                drawRoundRect(c.text, Offset(x(cursor) - 1.dp.toPx(), 0f), Size(2.dp.toPx(), size.height), CornerRadius(1.dp.toPx()))
            }
        }
        if (error != null) Text(error, color = c.muted, fontSize = 13.sp, textAlign = TextAlign.Center, modifier = Modifier.padding(horizontal = 30.dp))
        else if (wa == null || wb == null) {
            // Primero hay que pedirla (no se sabe cuánto tarda); después se lee y se ve avanzar.
            val shown by animateFloatAsState(progress, label = "read")
            if (progress > 0f) CircularProgressIndicator({ shown }, Modifier.size(34.dp), color = c.accent, trackColor = c.frost, strokeWidth = 3.dp)
            else CircularProgressIndicator(Modifier.size(34.dp), color = c.accent, trackColor = c.frost, strokeWidth = 3.dp)
        }
    }
}

@Composable
private fun Controls(
    vm: MainViewModel, playlistId: String, index: Int, t: Transition, wa: Waveform?, wb: Waveform?,
    onDraft: (Transition) -> Unit, onSave: (Transition) -> Unit, onAuto: () -> Unit,
) {
    val c = LocalBs.current
    val ui by vm.player.state.collectAsState()
    val chips = rememberLazyListState()
    LaunchedEffect(index) { chips.scrollToItem((t.style.ordinal - 1).coerceAtLeast(0)) }
    LazyRow(Modifier.fillMaxWidth().selectableGroup(), state = chips, contentPadding = PaddingValues(horizontal = 18.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(MixStyle.entries, key = { it.id }) { s ->
            val on = s == t.style
            val shape = RoundedCornerShape(50)
            Box(
                Modifier.clip(shape).then(if (on) Modifier.background(c.accent) else Modifier.frost(shape))
                    .selectable(on, role = Role.RadioButton) { onSave(t.copy(style = s)) }
                    .heightIn(min = 44.dp).padding(horizontal = 17.dp),
                contentAlignment = Alignment.Center,
            ) { Text(s.label, color = if (on) c.accentText else c.text, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1) }
        }
    }
    Text(t.style.hint, color = c.muted, fontSize = 13.sp, lineHeight = 18.sp, modifier = Modifier.padding(start = 22.dp, end = 22.dp, bottom = 6.dp).heightIn(min = 36.dp))
    AnimatedVisibility(t.style != MixStyle.CUT) {
        Column {
            val beats = if (t.sync && t.beat > 0) (t.seconds * t.rate / t.beat).roundToInt() else 0
            // Cuadrada, la duración va por golpes enteros.
            fun length(f: Float): Double {
                val s = Mix.SECONDS.start + f * (Mix.SECONDS.endInclusive - Mix.SECONDS.start)
                if (beats == 0) return (s * 2).roundToInt() / 2.0
                val beat = t.beat / t.rate
                return (max(1, (s / beat).roundToInt()) * beat).coerceIn(Mix.SECONDS)
            }
            Knob("Duración", if (beats > 0) "$beats golpes · ${dec(t.seconds)} s" else "${dec(t.seconds)} s",
                ((t.seconds - Mix.SECONDS.start) / (Mix.SECONDS.endInclusive - Mix.SECONDS.start)).toFloat(),
                onDrag = { onDraft(t.copy(seconds = length(it))) }) { onSave(t.copy(seconds = length(it))) }
            fun swap(f: Float) = Mix.SWAP.start + f * (Mix.SWAP.endInclusive - Mix.SWAP.start)
            Knob("Momento del cambio", "${(t.swap * 100).roundToInt()} %", ((t.swap - Mix.SWAP.start) / (Mix.SWAP.endInclusive - Mix.SWAP.start)).toFloat(),
                onDrag = { onDraft(t.copy(swap = swap(it))) }) { onSave(t.copy(swap = swap(it))) }
            SyncRow(t, wa, wb, onSave)
        }
    }
    val mine = ui.isPlaying && ui.current?.let { it.mix == playlistId && (it.songId == t.a || it.songId == t.b) } == true
    Row(Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        PillButton(if (mine) "Parar" else "Escuchar", Modifier.weight(1f), primary = true, icon = if (mine) Icons.Rounded.Stop else Icons.Rounded.PlayArrow) {
            if (mine) vm.player.togglePlay() else vm.preview(playlistId, index)
        }
        SmallAction(Icons.Rounded.AutoFixHigh, "Automática", wa != null && wb != null, onAuto)
        SmallAction(Icons.Rounded.DoneAll, "Usar este estilo en todas") { vm.sameForAll(playlistId, t) }
        SmallAction(Icons.Rounded.Delete, "Quitar transición", tint = c.error) {
            vm.library.playlist(playlistId)?.tracks?.let { vm.library.clearTransitions(playlistId, it[index] to it[index + 1]) }
        }
    }
}

@Composable
private fun SmallAction(icon: ImageVector, label: String, enabled: Boolean = true, onClick: () -> Unit) = SmallAction(icon, label, enabled, LocalBs.current.text, onClick)

@Composable
private fun SmallAction(icon: ImageVector, label: String, enabled: Boolean = true, tint: Color, onClick: () -> Unit) {
    Box(Modifier.size(48.dp).frost(CircleShape).clickable(enabled, onClickLabel = label, role = Role.Button, onClick = onClick), contentAlignment = Alignment.Center) {
        Icon(icon, label, tint = if (enabled) tint else tint.copy(alpha = 0.35f), modifier = Modifier.size(21.dp))
    }
}

@Composable
private fun Knob(label: String, value: String, fraction: Float, onDrag: (Float) -> Unit, onDone: (Float) -> Unit) {
    val c = LocalBs.current
    Column(Modifier.fillMaxWidth().padding(horizontal = 22.dp)) {
        Row(Modifier.padding(top = 4.dp)) {
            Text(label, color = c.text, fontSize = 14.sp, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f))
            Text(value, color = c.muted, fontSize = 13.sp)
        }
        Box(Modifier.height(34.dp), contentAlignment = Alignment.Center) { SeekBar(fraction, value, { it?.let(onDrag) }, name = label, onSeek = onDone) }
    }
}

@Composable
private fun SyncRow(t: Transition, wa: Waveform?, wb: Waveform?, onSave: (Transition) -> Unit) {
    val c = LocalBs.current
    val from = wa?.let { it.beat(t.window(it.duration).first) }
    val to = wb?.beat(t.start)
    val can = from != null && to != null && Mix.matchRate(from.period, to.period) != 0.0
    val text = when {
        from == null || to == null -> "Hace falta haber leído las dos canciones"
        from.period <= 0 || to.period <= 0 -> "Aquí no hay un ritmo claro al que ajustarse"
        !can -> "Van a ritmos muy distintos: ${from.bpm.roundToInt()} y ${to.bpm.roundToInt()} BPM"
        else -> "${from.bpm.roundToInt()} → ${to.bpm.roundToInt()} BPM: los golpes de las dos caen a la vez"
    }
    Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp).clip(RoundedCornerShape(20.dp))
        .toggleable(t.sync, enabled = can || t.sync, role = Role.Switch) { onSave(t.copy(sync = it)) }
        .heightIn(min = 56.dp).padding(horizontal = 14.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text("Igualar el ritmo", color = if (can) c.text else c.faint, fontSize = 14.sp, fontWeight = FontWeight.Medium)
            Text(text, color = c.muted, fontSize = 13.sp, lineHeight = 17.sp)
        }
        Spacer(Modifier.width(12.dp))
        BsSwitch(t.sync, can || t.sync)
    }
}
