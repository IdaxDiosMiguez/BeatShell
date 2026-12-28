# BeatShell para Android

La versión para móvil de BeatShell: busca en YouTube y reproduce, abre enlaces de YouTube y
Spotify, cola con aleatorio y repetir, música del teléfono, playlists guardadas y descargas.
Sigue sonando con la pantalla apagada y con la app cerrada, con notificación multimedia,
controles en la pantalla de bloqueo y respuesta a los botones de auriculares y Bluetooth.

Interfaz de cristal: barras, botones y menús flotan sobre el contenido y lo desenfocan y refractan, con
la portada de lo que suena dando color al fondo. Modo claro/oscuro automático según el sistema. La
refracción necesita Android 13 y el desenfoque Android 12; en versiones anteriores, o con *Ajustes →
Reducir transparencia*, las superficies son opacas.

*Ajustes → Color de la app* cambia toda la interfaz y el icono entre seis paletas: Game Boy (la de por
defecto), Neón, Sunset, Ice, Mono y Claro. El icono de la pantalla de inicio se actualiza al salir de la app.

## Instalar el APK

1. Descarga `BeatShell.apk`:
   - de la página de [Releases](https://github.com/IdaxDiosMiguez/BeatShell/releases) (versiones
     publicadas con una etiqueta `android-v…`), o
   - de la pestaña **Actions** → *BeatShell Android* → la última ejecución en verde → artefacto
     **BeatShell-Android** (es un `.zip` que contiene el `.apk`).
2. Ábrelo en el teléfono. Android pedirá permiso para **instalar apps de origen desconocido**
   desde el navegador o el gestor de archivos que uses: actívalo para esa app.
3. Al abrir BeatShell por primera vez, permite las **notificaciones** (sin ellas no se ve el
   reproductor en la notificación ni en la pantalla de bloqueo). El permiso de **música y audio**
   solo se pide al entrar en *Biblioteca → Música del teléfono*.

Requisitos: Android 7.0 o superior en un teléfono de 64 bits (prácticamente todos desde 2017).

> **Si la música se corta con la pantalla apagada** en algunos Xiaomi, Huawei, OnePlus o Samsung:
> en *Ajustes → Batería*, quita las restricciones de BeatShell («Sin restricciones»). Esas capas
> cierran apps en segundo plano aunque estén reproduciendo. Más en <https://dontkillmyapp.com>.

> **Actualizar sobre una versión anterior**: Android solo instala una versión nueva encima si está
> firmada con la misma clave. Los APK de Actions se firman con la clave de depuración de cada
> ejecución salvo que el repositorio tenga configurado el keystore (ver más abajo); si Android dice
> «La app no se ha instalado», desinstala la versión anterior primero (las playlists se pierden:
> expórtalas antes desde *Biblioteca → ⋮ → Exportar playlists.json*).

## Uso

- **Buscar**: escribe y pulsa buscar. Tocar un resultado lo pone a sonar sin tocar el resto de la cola.
- **Enlaces**: pega un enlace en la barra (o *Pegar enlace*), o compártelo desde YouTube, Spotify o el
  navegador con **Compartir → BeatShell**. Admite vídeos y playlists de YouTube y canciones, álbumes
  y playlists de Spotify (cada canción de Spotify se busca en YouTube al reproducirla).
- **Importar de Spotify**: con tu **nombre**, tal y como sale en tu perfil (*Buscar → Perfil de Spotify*:
  salen los perfiles que encajan con su foto y sus playlists, eliges el tuyo y marcas las que quieras
  añadir), o con un enlace en *Biblioteca → Importar de Spotify* (o compartiéndolo con BeatShell).
  También vale el **nombre de usuario** o el **enlace del perfil** (incluidos los cortos, `spotify.link/…`).
  Spotify no deja buscar personas sin iniciar sesión: para encontrar a cualquiera por el nombre que se ve, entra una
  vez en la página de Spotify, dentro de la app, y desde entonces los resultados salen en BeatShell. Vale cualquier
  cuenta, también gratuita, y solo se usa para buscar.
  Con el enlace de una playlist o un álbum se guarda en la biblioteca; con el de un **perfil** también se
  eligen sus playlists (las 10 primeras: Spotify no enseña más sin cuenta). Se ven como en Spotify: portada,
  nombre y autor, y la portada del álbum en cada canción. Importar otra vez actualiza en vez de duplicar.
  Las playlists de más de 100 canciones se copian enteras: BeatShell lee el resto de la web de Spotify, sin
  enseñarla, y tarda unos segundos más.
  Desde Android 12, los enlaces que tocas en el navegador o en otras apps se abren en su app
  oficial o en el navegador; para que BeatShell aparezca en «Abrir con», actívalo en *Ajustes del
  sistema → Apps → BeatShell → Abrir de forma predeterminada → Añadir enlace*. Compartir funciona siempre.
- **Mantener sincronizada** una playlist de Spotify: se elige al copiarla de un perfil o después, con el botón
  *Sincronizar* de la playlist. Se mira al abrir BeatShell y al conectarse a una wifi mientras la app sigue viva
  (con *Ajustes → Sincronizar también con datos móviles*, también sin wifi). Con **Avisarme**, si ha cambiado sale
  un botón *Actualizar*; con **Automática** se pone al día sola. Las canciones que hayas añadido tú se quedan, y
  las que sigan estando conservan su descarga y sus transiciones; una nube tachada indica que están solo en
  BeatShell. Solo playlists públicas.
- **Transiciones personalizadas**: se encienden en *Ajustes → Transiciones personalizadas*, y entonces cada playlist
  tiene un botón *Transiciones* para decidir cómo se mezcla cada canción con la siguiente: por dónde sale una y entra
  la otra (arrastrando las ondas), cuánto dura, en qué momento manda la nueva y el estilo (suave, mezcla, graves,
  filtro, subida, eco o corte). *Igualar el ritmo* ajusta la velocidad de la que sale y hace que los golpes caigan a la
  vez; *Escuchar* toca solo ese trozo, y *Mezclar todas* hace las que falten por su cuenta. Funcionan aunque el modo
  DJ esté apagado. Spotify no publica las mezclas de sus playlists, así que no se pueden copiar de allí.
- **Compartir una playlist** con sus transiciones: *⋮ → Compartir* manda un archivo `.beatshell.json` que se abre con
  BeatShell en otro teléfono o en el ordenador. No lleva nada tuyo: solo las canciones y cómo se mezclan.
- **Me gusta**: el corazón del reproductor o el menú `⋮` de cada canción. Se juntan en la playlist *Me gusta*, la
  primera de la biblioteca. Se guardan en el teléfono.
- **Cola**: pestaña *Cola*. Tocar salta a esa canción; el menú `⋮` permite quitar o mover.
  Aleatorio y repetir (todo / una) están en el reproductor a pantalla completa.
- **Reproductor**: toca la cápsula de abajo para abrirlo. Desliza la portada a los lados para cambiar de
  canción y hacia abajo para cerrarlo.
- **Ecualizador**: botón de las ondas en el reproductor (o *Ajustes → Ecualizador*). Los 13 ajustes de
  escritorio y diez bandas para mover a mano; se oye al momento.
- **Modo DJ**: botón del disco en el reproductor (o *Ajustes → Modo DJ*). Funde el final de cada canción con
  la siguiente (de 2 a 12 s), iguala el volumen entre canciones y, al acabarse la cola, añade parecidas.
- **Versión equivocada**: las canciones de Spotify se buscan primero en el catálogo de YouTube Music, que
  tiene las grabaciones oficiales. Si alguna no es la que esperabas, *⋮ → Elegir otra versión…*.
- **Menú de cada canción** (`⋮` o pulsación larga): reproducir a continuación, añadir a la cola,
  añadir a una playlist, descargar.
- **Biblioteca**: música del teléfono, playlists guardadas (también álbumes y playlists de
  YouTube/Spotify con *⋮ → Guardar en biblioteca*), descargas y ajustes. Las playlists usan el
  mismo `playlists.json` que la versión de escritorio: se pueden importar y exportar.
- **Descargas**: se guardan en `Música/BeatShell` en **M4A** (el audio AAC original de YouTube,
  sin recodificar) con título, artista y portada. Aparecen también en *Música del teléfono*. Las
  canciones descargadas llevan una marca en las listas y suenan desde el teléfono, también sin conexión.

## Construir

Necesitas:

- **JDK 17 o superior** (probado con Temurin 21 y 25).
- **Android SDK** con la plataforma 36 (Android Studio la instala; o `sdkmanager "platforms;android-36"`).
  Indica dónde está con `ANDROID_HOME` o con `sdk.dir=…` en `android/local.properties`.
- **Python 3.13** en el `PATH` como `python3.13` (Chaquopy lo usa para instalar yt-dlp en el APK).

```bash
cd android
./gradlew assembleDebug      # app/build/outputs/apk/debug/app-debug.apk
./gradlew assembleRelease    # app/build/outputs/apk/release/app-release.apk
```

El APK de *release* sale minimizado con R8 y firmado. Para firmarlo con una clave propia (y que las
actualizaciones se instalen encima), crea un keystore una vez:

```bash
keytool -genkeypair -v -keystore beatshell.jks -alias beatshell -keyalg RSA -keysize 4096 -validity 10000
```

y pásalo en variables de entorno al construir (en GitHub, como *secrets* del repositorio con los
mismos nombres):

| Variable | Contenido |
| --- | --- |
| `BEATSHELL_KEYSTORE_BASE64` | el `.jks` en base64 (`base64 -i beatshell.jks`) |
| `BEATSHELL_KEYSTORE_PASSWORD` | contraseña del keystore |
| `BEATSHELL_KEY_ALIAS` | alias de la clave (`beatshell`) |
| `BEATSHELL_KEY_PASSWORD` | contraseña de la clave (si es distinta) |

Sin esas variables se usa la clave de depuración del SDK.

Para probarlo en un emulador o en un teléfono conectado por USB:

```bash
./gradlew installDebug
```

### Pruebas

```bash
PYTHONPATH=src python -m unittest discover tests                                    # emparejado Spotify → YouTube
PYTHONPATH=android/app/src/main/python:src python -m unittest discover android/tests  # puente Python, sin red
cd android
./gradlew testDebugUnitTest          # biblioteca, cola guardada, enlaces… en la JVM
./gradlew connectedDebugAndroidTest  # servicio de audio e interfaz, en un emulador o teléfono
```

Las de `NetworkTest` usan YouTube y Spotify de verdad; para saltárselas:
`-Pandroid.testInstrumentationRunnerArguments.notAnnotation=io.github.idaxdiosmiguez.beatshell.NeedsNetwork`.
Las pruebas en el dispositivo borran las playlists de la versión *debug* (la de *release* no se toca).

El workflow [`.github/workflows/android.yml`](../.github/workflows/android.yml) construye los dos
APK en cada PR que toca `android/` o el núcleo, y en cada etiqueta `android-v*` crea un borrador de
release con el APK.

## Cómo está hecho

- **Interfaz**: Kotlin y Jetpack Compose (Material 3 con los colores de
  `desktop/beatshell_desktop/style.py`). El cristal está en `ui/Glass.kt`, sobre
  [Backdrop](https://github.com/Kyant0/AndroidLiquidGlass); los menús y diálogos, en `ui/Overlay.kt`,
  van dentro de la propia ventana para poder refractar lo que tienen detrás.
- **Ecualizador y modo DJ**: `playback/SoundProcessor.kt` filtra el audio dentro de ExoPlayer (no usa el
  ecualizador de Android, que cambia según el fabricante) y `playback/DjMixer.kt` hace los fundidos con un
  segundo reproductor que toca el final de la canción anterior, sincronizado con el principal.
- **Paletas e icono**: los colores están en `ui/Theme.kt` y el icono, en `ui/AppPalette.kt`. El dibujo es una
  rejilla de texto en `tools/make_icons.py`, que genera los recursos (`python3 android/tools/make_icons.py`).
  Cada paleta es un `activity-alias` del manifiesto; el primero conserva el nombre de la actividad antigua
  (`.ui.MainActivity`) para no perder los accesos directos al actualizar.
- **Audio**: [Media3](https://developer.android.com/media/media3) — ExoPlayer dentro de un
  `MediaSessionService` en primer plano de tipo `mediaPlayback`. Media3 gestiona la notificación,
  la pantalla de bloqueo, los botones multimedia y el *audio focus*; además se pausa al desconectar
  los auriculares (`setHandleAudioBecomingNoisy`) y mantiene CPU y Wi-Fi despiertos con la pantalla
  apagada (`WAKE_MODE_NETWORK`). Al quitar la app de Recientes el servicio solo se para si no está
  sonando nada. El botón de play de unos auriculares Bluetooth con la app cerrada retoma la última cola.
- **YouTube y Spotify**: el mismo núcleo Python de BeatShell (`src/BeatShell/sources`,
  `models.py`) dentro del APK con [Chaquopy](https://chaquo.com/chaquopy/): búsqueda, playlists,
  lectura de Spotify y emparejado de canciones son exactamente los de escritorio. El puente está en
  [`app/src/main/python/beatshell_android.py`](app/src/main/python/beatshell_android.py).
- **Streams sin motor de JavaScript**: Android no tiene deno/node, así que se usan clientes de
  YouTube que no lo necesitan (comprobado con yt-dlp 2026.11.23):
  - `android_music` / `ios_music`: audio puro M4A (AAC 128 kbps), pero YouTube obliga a esperar
    unos 5 s antes de servirlo (antes responde 403).
  - `android`: solo el formato 18 (MP4 360p con AAC 96 kbps), sin espera.

  La canción que el usuario pulsa empieza al momento con el formato 18 (se descarta el vídeo, solo
  se decodifica el audio) y las siguientes de la cola se resuelven por adelantado en calidad alta,
  así que la espera no se nota. Se puede desactivar en *Ajustes → Arranque instantáneo* para usar
  siempre calidad alta (y menos datos). Si YouTube cambia algo, *Ajustes → Actualizar yt-dlp*
  descarga la última versión de PyPI (comprobando su SHA-256) sin reinstalar la app.

### Licencias de las dependencias

BeatShell es GPL-2.0-only, así que no se usa nada GPL-3.0 (por ejemplo NewPipeExtractor).
- yt-dlp: Unlicense (dominio público). Chaquopy: MIT. mutagen: GPL-2.0-or-later.
- Media3, Jetpack Compose, AndroidX, Kotlin, Coil y Backdrop: Apache-2.0, como todo el SDK de Android.
