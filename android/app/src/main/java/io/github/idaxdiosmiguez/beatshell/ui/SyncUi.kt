package io.github.idaxdiosmiguez.beatshell.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Sync
import androidx.compose.material.icons.rounded.SyncProblem
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.idaxdiosmiguez.beatshell.core.Playlist
import io.github.idaxdiosmiguez.beatshell.core.SyncMode

/** «No / Avisarme / Automática», para elegirlo al copiar playlists. */
@Composable
fun SyncModePicker(mode: SyncMode, onChange: (SyncMode) -> Unit, modifier: Modifier = Modifier) {
    val c = LocalBs.current
    Column(modifier.fillMaxWidth().frost(RoundedCornerShape(26.dp)).padding(14.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Rounded.Sync, null, tint = if (mode == SyncMode.OFF) c.muted else c.accent, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(9.dp))
            Text("Mantener sincronizadas", color = c.text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
        }
        Spacer(Modifier.height(10.dp))
        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(50)).background(c.text.copy(alpha = 0.08f)).padding(4.dp).selectableGroup()) {
            SyncMode.entries.forEach { m ->
                val on = m == mode
                Box(Modifier.weight(1f).clip(RoundedCornerShape(50)).then(if (on) Modifier.background(c.accent) else Modifier)
                    .selectable(on, role = Role.RadioButton) { onChange(m) }.heightIn(min = 42.dp), contentAlignment = Alignment.Center) {
                    Text(m.label, color = if (on) c.accentText else c.text, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
                }
            }
        }
        Spacer(Modifier.height(8.dp))
        Text(mode.hint + ".", color = c.muted, fontSize = 13.sp, lineHeight = 18.sp, modifier = Modifier.padding(horizontal = 2.dp))
    }
}

/** En la playlist: hay cambios en Spotify y un botón para traerlos. */
@Composable
fun SyncBanner(vm: MainViewModel, p: Playlist, modifier: Modifier = Modifier) {
    val c = LocalBs.current
    val s = p.sync ?: return
    val busy by vm.sync.busy.collectAsState()
    if (!s.pending.any && !s.gone) return
    Row(modifier.widthIn(max = 560.dp).fillMaxWidth().padding(horizontal = 16.dp).frost(RoundedCornerShape(26.dp)).padding(start = 16.dp, top = 10.dp, bottom = 10.dp, end = 10.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Icon(if (s.gone) Icons.Rounded.SyncProblem else Icons.Rounded.Sync, null, tint = if (s.gone) c.muted else c.accent, modifier = Modifier.size(22.dp))
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(if (s.gone) "Ya no se puede leer" else "Ha cambiado en Spotify", color = c.text, fontSize = 15.sp, lineHeight = 19.sp, fontWeight = FontWeight.SemiBold)
            Text(if (s.gone) "Es privada o la han borrado. Tu copia se queda." else s.pending.text.replaceFirstChar { it.uppercase() }, color = c.muted, fontSize = 13.sp, lineHeight = 17.sp)
        }
        Spacer(Modifier.width(8.dp))
        if (p.id in busy) CircularProgressIndicator(Modifier.padding(12.dp).size(22.dp), color = c.accent, strokeWidth = 2.5.dp)
        else if (!s.gone) PillButton("Actualizar", primary = true) { vm.sync.refresh(p.id) }
    }
}

/** Cómo se mantiene al día una playlist copiada de Spotify. */
@Composable
fun ColumnScope.SyncContent(vm: MainViewModel, playlistId: String, dismiss: () -> Unit) {
    val c = LocalBs.current
    val playlists by vm.library.playlists.collectAsState()
    val busy by vm.sync.busy.collectAsState()
    val p = playlists.firstOrNull { it.id == playlistId } ?: return
    val mode = p.sync?.mode ?: SyncMode.OFF
    SheetTitle("Sincronizar con Spotify", "Se mira al abrir BeatShell y cada vez que te conectas a una wifi. Las canciones que añadas tú no se tocan.")
    Column(Modifier.selectableGroup()) {
        SyncMode.entries.forEach { m ->
            val on = m == mode
            Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp).clip(RoundedCornerShape(20.dp))
                .then(if (on) Modifier.background(c.accent.copy(alpha = 0.16f)) else Modifier)
                .selectable(on, role = Role.RadioButton) { vm.setSync(p.id, m) }.heightIn(min = 58.dp).padding(horizontal = 14.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(if (m == SyncMode.OFF) "No sincronizar" else m.label, color = if (on) c.accent else c.text, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                    Text(m.hint, color = c.muted, fontSize = 13.sp, lineHeight = 17.sp)
                }
                if (on) Icon(Icons.Rounded.Check, null, tint = c.accent)
            }
        }
    }
    val s = p.sync
    if (s != null) {
        Row(Modifier.fillMaxWidth().padding(start = 22.dp, end = 18.dp, top = 10.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(when {
                p.id in busy -> "Mirando en Spotify…"
                s.gone -> "Ya no se puede leer en Spotify"
                s.pending.any -> "Cambios: ${s.pending.text}"
                s.checked <= 0 -> "Sin comprobar todavía"
                else -> "Comprobada " + ago(System.currentTimeMillis() / 1000.0 - s.checked)
            }, color = c.muted, fontSize = 13.sp, modifier = Modifier.weight(1f))
            PillButton(if (s.pending.any) "Actualizar" else "Comprobar", primary = s.pending.any) {
                if (s.pending.any) { vm.sync.refresh(p.id); dismiss() } else vm.sync.checkNow(p.id)
            }
        }
    }
}

internal fun ago(seconds: Double): String {
    val min = (seconds / 60).toInt()
    return when {
        min < 2 -> "hace un momento"
        min < 60 -> "hace $min min"
        min < 48 * 60 -> "hace ${min / 60} h"
        else -> "hace ${min / 1440} días"
    }
}
