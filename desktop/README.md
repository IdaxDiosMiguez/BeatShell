# ▚ BeatShell Desktop

La versión con ventana de BeatShell: el mismo motor (YouTube, Spotify, archivos locales,
descargas a MP3, ecualizador, modo DJ), con una interfaz limpia, rápida y fácil de usar.
Un ejecutable para **macOS, Windows y Linux**, sin instalar Python.

- Una barra arriba para todo: escribe y busca en YouTube, o pega un enlace de YouTube/Spotify.
- Doble clic para escuchar. Clic derecho para encolar, añadir a una playlist o descargar.
- Tu biblioteca a la izquierda, como en Spotify: cada playlist con su portada (o un mosaico con las
  de sus canciones), su nombre y «Playlist · autor»; al abrirla, portada grande y la de cada canción.
- **Cristal**: la misma estética que la app de Android. Buscador y reproductor son paneles de cristal que
  flotan sobre la lista, con fondo de luces del color de tu paleta.
- **De casa en cada sistema**: los colores y el cristal son los mismos, y la forma se adapta. En macOS no hay
  barra de título: los botones de la ventana van en la barra lateral, los comandos están en la barra de menús y
  los atajos salen con ⌘. En Windows 11 las esquinas son más rectas, lo elegido lleva su marca lateral y los
  diálogos ponen «Aceptar» primero. En Linux, los radios de GNOME y KDE.
- **Sonando** (pulsa la portada de abajo): portada grande, de qué playlist o álbum viene (púlsalo
  para ir), espectro en vivo y los colores de la portada en toda la ventana.
- **Ecualizador en directo** (botón del ecualizador o `Ctrl/⌘ E`):
  10 bandas de ±12 dB que se arrastran mientras suena y se oyen al instante (el filtro va en el
  propio motor de audio, ~10 ms; antes cada cambio reiniciaba el stream). Gasta ~0,4 MB de RAM.
- **Me gusta**: el corazón de la barra, el menú de cada canción o `Ctrl/⌘ I`. Se juntan en la playlist *Me gusta*, la
  primera de tu biblioteca, y se guardan en tu equipo.
- **Importar de Spotify** (botón **+** de «Tu biblioteca»): pega el enlace de una playlist, un álbum
  o un perfil, o **escribe tu nombre** tal y como sale en tu perfil. BeatShell te enseña los perfiles
  que encajan con su foto y sus playlists, eliges el tuyo y marcas las playlists que quieras añadir.
  Spotify no deja buscar personas sin iniciar sesión, así que se prueban las formas habituales de ese
  nombre como usuario; si tu cuenta tiene un código aleatorio, *Buscar en Spotify* abre
  Spotify con tu nombre ya escrito: entra en tu perfil, *⋯ → Compartir → Copiar enlace* y vuelve. BeatShell lo
  abre solo y lo recuerda en tu equipo: desde entonces sales al escribir tu nombre.
- **Transiciones personalizadas**: decide cómo se mezcla cada canción de una playlist con la siguiente.
  [Cómo funcionan](#transiciones-personalizadas).
- **Playlists de Spotify sincronizadas**: al copiarlas eliges si se quedan como están, si te avisan cuando
  cambien (con un botón para ponerlas al día) o si se actualizan solas. [Detalles](#sincronizar-con-spotify).
- **Compartir una playlist** con sus transiciones: clic derecho → *Compartir…* la guarda o la copia como
  archivo `.beatshell.json`. Se abre arrastrándolo a la ventana, desde **+** o en la app de Android. No lleva
  el audio ni nada de tu equipo.
- **Atajos de teclado a tu gusto**, en Ajustes.
- **Paletas**: Game Boy, Neón, Sunset, Ice, Mono y BeatShell, cada una en claro, oscuro o automático
  (y Claro, que siempre lo es). Cambian toda la ventana y el icono, en vivo, desde **Ajustes**.
  En macOS el icono se queda también con la app cerrada: en el Finder, el Launchpad y el Dock.
- **Tres formas de gastar menos**: modo gaming, segundo plano y bajo consumo con la ventana abierta.
- Comparte biblioteca, playlists, cola y ajustes con la versión de terminal.

## Descargar

En la página de *Releases* del repositorio:

| Sistema | Archivo | Cómo abrirlo |
|---|---|---|
| macOS | `BeatShell-…-macos-arm64.dmg` (Apple Silicon) / `-x64.dmg` (Intel) | Arrastra BeatShell a Aplicaciones. La primera vez, ver abajo. |
| Windows | `BeatShell-…-windows-x64.zip` | Descomprime y abre `BeatShell.exe`. Si sale SmartScreen: **Más información → Ejecutar de todas formas**. |
| Linux | `BeatShell-…-linux-x64.tar.gz` | `tar xzf …` y ejecuta `BeatShell/BeatShell`. Necesita `libportaudio2`. |

ffmpeg y Deno ya van dentro: no hace falta instalar nada más.

> La app todavía no está firmada, por eso macOS y Windows avisan la primera vez.

**macOS: «Apple no ha podido verificar que BeatShell no contenga software malicioso».** Sale porque la
app no está notarizada por Apple, no porque le pase nada. Desde macOS 15 ya no basta con clic derecho →
Abrir. Para abrirla:

1. Intenta abrir BeatShell una vez y pulsa **Aceptar** en el aviso.
2. Ve a **Ajustes del Sistema → Privacidad y seguridad** y baja hasta «Seguridad».
3. Junto a «Se ha bloqueado el uso de BeatShell», pulsa **Abrir igualmente** y confirma con tu contraseña
   o Touch ID.

Solo hace falta la primera vez (y otra vez con cada versión nueva). Desde el Terminal hace lo mismo
`xattr -dr com.apple.quarantine /Applications/BeatShell.app`.

## Jugar o trabajar con música

| Modo | Qué hace | Cuándo |
|---|---|---|
| **Gaming** 🎮 `Ctrl/⌘ G` | Cierra la ventana, cede el procesador al juego, el motor de audio despierta muchas menos veces y las descargas esperan | Jugando |
| **Segundo plano** 🌙 `Ctrl/⌘ B` | Cierra la ventana; las descargas siguen | Trabajando |
| **Bajo consumo** (Ajustes) | Con la ventana abierta, pero sin cristal ni animaciones | Con batería o en un equipo modesto |

La ventana no se oculta: se destruye. BeatShell se queda como un icono en la barra de menús (macOS)
o en la bandeja del sistema (Windows, Linux), con un menú para pausar, saltar de canción, activar el
modo gaming, volver a abrirlo o salir. Al volver a abrir la ventana se sale solo del modo gaming.

Procesador total (interfaz + audio + ffmpeg; 100 % = un núcleo), sonando una canción:

| | Antes (0.1) | Ahora (0.2) |
|---|---|---|
| Ventana abierta, en una lista | 10,3 % | ~6–7 % |
| «Sonando», con el espectro | 16,5 % | ~14 % |
| Ventana abierta, bajo consumo | — | ~2 % |
| Segundo plano | 5,6 % | **~1 %** |
| **Modo gaming** | — | **~1 %** |

*(Medido en un Mac con Apple Silicon. La memoria sin ventana ronda los 310–340 MB en los dos modos.)*

Segundo plano y gaming gastan casi lo mismo; la diferencia es que en gaming BeatShell tiene menos
prioridad que tu juego y no descarga nada mientras tanto.

Cómo lo consigue:

- La ventana y todo lo que dibuja se destruyen, y la memoria libre se devuelve al sistema.
- El audio se entrega en bloques grandes y ffmpeg trabaja a ráfagas: descodifica medio minuto y
  duerme. En pausa se suelta la tarjeta de sonido y el consumo es cero.
- YouTube se lee en un proceso aparte que se apaga en cuanto descansa. La canción siguiente ya está
  preparada antes, así que la música no lo nota.
- El cristal solo se vuelve a calcular cuando cambia lo que tiene debajo.

Por defecto, **cerrar la ventana mientras suena música** pasa a segundo plano (en Ajustes se puede
elegir que pase a modo gaming o que salga). Para empezar directamente así, sin ventana:

```bash
beatshell-desktop --segundo-plano "lofi hip hop"
```

Si BeatShell ya está abierto, volver a abrirlo lo trae al frente (no arranca otro).
`--segundo-plano` lo manda a segundo plano y `--salir` lo cierra.

## Transiciones personalizadas

Actívalas en **Ajustes → Reproducción → Transiciones personalizadas**. Desde entonces, cada playlist tiene un
botón **Transiciones**:

- Se ven las dos ondas enfrentadas, la que sale arriba y la que entra abajo: lo que está una encima de otra
  suena a la vez. Arrástralas para elegir por dónde sale y por dónde entra cada una.
- Siete estilos: suave, mezcla, graves (se intercambian los bajos, como en una cabina), filtro, subida, eco y corte.
- Duración, momento del cambio e **igualar el ritmo**: si los tempos se parecen, la que sale se acelera o se
  frena un poco, sin cambiar de tono, para que los golpes de las dos caigan a la vez.
- *Escuchar* pone los segundos de antes y la mezcla. *Automática* la calcula escuchando las dos canciones,
  *Usar en todas* lleva ese estilo a toda la playlist y **Mezclar todas** crea las que falten.

Se guardan solas, dentro de la playlist. La mezcla se prepara antes de que llegue y se empalma en la muestra
exacta, también en segundo plano y en modo gaming. Si no da tiempo a prepararla (saltas justo al final, o va
lenta la red), se hace un fundido corto por el mismo sitio. Cada canción se lee entera una vez para dibujar su
onda; después queda guardada.

Las mezclas que hagas en la app de Spotify no se pueden copiar: Spotify no las publica.

## Sincronizar con Spotify

Al copiar playlists de un perfil, elige **Mantener sincronizadas**: *No*, *Avisarme* o *Automática*. Se puede
cambiar después con el botón *Sincronizar* de la playlist.

BeatShell mira si han cambiado al abrirse, al conectarse a una red, al volver a la app y cada media hora
mientras está abierto. Lo que añadas tú a la playlist se queda (con una nube
tachada, que indica que está solo en BeatShell), igual que tus descargas. Las playlists de más de 100 canciones
se copian y se sincronizan enteras: Spotify solo da las 100 primeras, así que BeatShell lee el resto de la web de
Spotify con el visor web del sistema, sin enseñarlo (unos segundos más). En Linux se quedan en las 100 primeras.

## Atajos

Se cambian en **Ajustes → Atajos de teclado**: pulsa en la tecla y luego la combinación nueva. Estos son los de fábrica:

| Tecla | Acción |
|---|---|
| `Espacio` | Reproducir / pausa |
| `Ctrl/⌘ →` `Ctrl/⌘ ←` | Siguiente / anterior |
| `Mayús →` `Mayús ←` | ±10 s |
| `Ctrl/⌘ ↑` `Ctrl/⌘ ↓` · `M` | Volumen · silencio |
| `Ctrl/⌘ F`, `Ctrl/⌘ K` o `/` | Ir al buscador |
| `Ctrl/⌘ S` · `Ctrl/⌘ R` | Aleatorio · repetir |
| `Ctrl/⌘ 0…4` | Sonando · Buscar · Cola · Biblioteca · Descargas |
| `Ctrl/⌘ O` · `Ctrl/⌘ N` | Añadir carpeta de música · nueva playlist |
| `Ctrl/⌘ D` · `Ctrl/⌘ E` | Modo DJ · ecualizador |
| `Ctrl/⌘ G` · `Ctrl/⌘ B` | Modo gaming · segundo plano |
| `Ctrl/⌘ ,` | Ajustes |
| `Supr` | Quitar de la cola / de la playlist |

Las teclas multimedia del teclado (▶︎⏸ ⏭ ⏮) también funcionan mientras la ventana está activa.
También puedes **arrastrar** carpetas, archivos de audio, playlists (`.beatshell.json`, `.m3u8`) o enlaces a la ventana.

## Desarrollo

La app de escritorio reutiliza el núcleo de BeatShell (`../src/BeatShell`); aquí
solo vive la interfaz (Qt / PySide6).

```bash
cd desktop
python3 -m venv .venv
.venv/bin/pip install -e .. -e ".[build]"
.venv/bin/beatshell-desktop            # o: .venv/bin/python -m beatshell_desktop
```

```
beatshell_desktop/
  shell.py     la app por encima de la ventana: paletas, bandeja, gaming y segundo plano, instancia única
  app.py       ventana principal: barra lateral, buscador, páginas, reproductor
  home.py      «Sonando»: portada, espectro y ecualizador
  spotify_page.py  perfiles de Spotify: elegir el tuyo y sus playlists
  spotify_sync.py  cuándo se miran las playlists sincronizadas
  mixes.py     editor de transiciones y «Mezclar todas»
  shortcuts.py atajos de teclado: cuáles son, cómo se escriben y cómo se graban
  look.py      la forma de la interfaz en cada sistema
  glass.py     el cristal: desenfoque, refracción, menús, hojas y avisos
  system.py    lo propio de cada sistema: barra de título y prioridad del proceso
  logo.py      el logo en pixel art y sus colores por paleta
  mac_icon.py  en macOS, el icono con el color elegido también fuera de la app
  settings_page.py  Ajustes
  player.py    cola, motor de audio, alta calidad en marcha, sin huecos, modo DJ, descargas
  extractor.py YouTube en un proceso aparte que se apaga solo
  widgets.py   listas de canciones (pintadas a mano), barras, portada, interruptores, avisos
  style.py     paletas y hoja de estilo
  settings.py  ajustes propios del escritorio (desktop.json)
  memory.py    medir y devolver memoria
  icons.py     iconos vectoriales
  workers.py   hilos en segundo plano → resultados en la interfaz
tests/         pruebas de la ventana (sin pantalla ni red)
packaging/     icono, especificación de PyInstaller, script de build y prueba de humo
```

Variables útiles: `BEATSHELL_THEME=ice` (o `ice:light`, `gameboy:dark`…) fuerza una paleta; `BEATSHELL_LOOK=mac|win|linux` enseña la
forma de otro sistema; `BEATSHELL_HOME=/ruta` usa otra
carpeta de datos (pruebas).

Pruebas (desde la raíz del repositorio):

```bash
python -m unittest discover tests
```

```bash
QT_QPA_PLATFORM=offscreen python -m unittest discover desktop/tests
```

### Construir el ejecutable

```bash
.venv/bin/python packaging/build.py --deno
```

Deja la app y el archivo para compartir (`.dmg`, `.zip` o `.tar.gz`) en `desktop/dist/`.
Cada sistema se construye en su propio sistema; GitHub Actions
(`.github/workflows/desktop.yml`) construye los cuatro (macOS ARM e Intel, Windows y Linux)
en cada PR, y al subir una etiqueta `desktop-v*` crea un borrador de release con todos.

¿Por qué es rápida?

- La ventana aparece antes de cargar nada pesado (yt-dlp y el motor de audio arrancan detrás).
- El audio corre en su propio proceso: la interfaz nunca provoca cortes.
- YouTube suena al instante con un stream rápido y cambia a alta calidad sin cortes.
- El ejecutable va en modo carpeta (no un único archivo que haya que descomprimir al abrir).
