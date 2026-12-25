# Overdrive in detail

How the visuals, lyric lookup and builds work. For installation and everyday use see the [README](../README.md).

Some passages mention saved shows (On Sight, Mama's Boyfriend, Fancy, All Caps). Their lyrics and covers are copyrighted, so neither the shows nor --show previews are part of the public repository. Without them those songs are handled like any other.

## Reactive line and cover colors

Press **W** to switch between Line, Spiral and Off. The horizontal line uses 48 frequency bands, bass and transients to shape its motion. It sits behind the words and cover. It is a stylized spectrum display. With live audio capture, quiet input settles toward a flat line. Without audio the synthetic and demo modes simulate a pulse. Saved shows use measured levels.

Press **Y** to toggle the cover palette and **A** to toggle the ASCII portrait separately. When artwork is available the app groups pixels by hue and ranks them by area and chroma. It uses a single accent with neutral grays for the entire stage, including the waveform, words, captions and progress bar. Near-monochrome covers stay grayscale. Energy and mood affect accent saturation. With no cover, or with Y off, the usual scene palettes apply. Desktop options include --trace line, --trace spiral, --trace off and --no-tint.

## ASCII density

In the HTML, press **D** or open Visuals → ASCII density to cycle through Classic (100%), Fine (120%) and Extra fine (145%, default). The header and caption space stay the same size. Both editions sample covers at 160 × 80. The CLI uses the actual terminal grid. Maximize the window or reduce the terminal font size to fit more cells. Try 145 columns by 40 rows or larger.

## Cover art and transitions

The background turns the center square of a cover into a shaded character portrait with a moving highlight. It appears during breaks of at least three seconds or when there are no timed captions. Shorter gaps show the background alone. The palette fades over 350 ms while every frame draws fresh characters. Words and captions stay separate. Press **A** to toggle artwork and **T** to toggle color fades. A seek or paused scene change cuts immediately.

In the HTML, open a song first. The page checks common ID3v2.3 and v2.4 MP3 tags for a JPEG or PNG. Drop your own image on the page or use Visuals → Choose cover to override it for this track. All Caps and On Sight include small RGB thumbnails for offline previews. The same color analyzer processes all covers. No AI or image upload is involved.

The CLI tries the Windows media thumbnail or a Spotify or YouTube Music image from Linux playerctl. Add --cover "album.jpg" for a local override, --no-cover to start without art or --cuts for instant switches. Use --offline to prevent network artwork requests. Missing artwork leaves the regular animations intact.

Press **V** to cycle through 11 scenes, including Horizon, Rain, Orbit, Bloom, Tunnel and Dunes. **E** cycles the extra effects through Auto, Echo, Comets, Sparks and Off. Try the demo for a short tour.

The live detector compares changes in three frequency bands over multiple beats to distinguish the main pulse from fast subdivisions. The All Caps show adds hand-timed sections and captions to the measured audio features. Individual word times are estimates. Try Overdrive.exe --show ac for a silent preview.

Browser and terminal use the same character grid rules. Longer words get a slight moving highlight. Words up to 380 ms stay still. The browser’s intensity and speed settings also affect these effects.

Press **B** to cycle the big lyrics: Phrase (default), Single word and Off. In Phrase mode the words of the current line pop in one after another and stay on screen until the line, or the part of it that fits, is complete. The longest word is set larger, and rows are staggered. Long lines are split into evenly sized groups. Start with --lyrics single, --lyrics off or --no-big-lyrics to change the starting mode. Keep --audio when adding other command-line options for live audio analysis.

**F** enters the browser's full-screen terminal view. The artist and song stay at the top. The colored caption marks the current word with equals signs. The dotted progress line is draggable for local audio. In gaps shorter than 1.5 seconds the finished line stays up until the next one starts. During longer gaps and missing lyrics the background and any eligible artwork occupy the main stage. A timed lyric gap displays INSTRUMENTAL in the caption area. Short words stay still and the background continues reacting. Press Escape to return to the toolbar.

## Start in Chrome or Edge

Build the page with python build_web.py from Source, then open release/Overdrive.html from disk in a regular desktop browser window. No installer, server, login to Overdrive, or API key is required. The initial animation is a silent demo. The file embeds the font used for the big letters and the rendering code. Expect rapid movement and high contrast.

**Local playback**

Use Lyrics to enter artist, title and position, search for timed lyrics or paste LRC text. The manual clock runs independently of external players.

Open audio, or drop an MP3 and an optional matching .lrc onto the page. Local audio stays on the computer. File playback provides the actual song time and a seek bar. For online lyric searches check artist and title first. On Sight, Mama's Boyfriend, Fancy and All Caps use saved cues when the title and duration match the supplied recordings. These include the earlier hand-timed sections and 48-band envelopes. Different edits can drift. The HTML stores no keys or settings after closing. Space toggles playback or the manual clock. V cycles scenes, C palettes, F fullscreen. Visuals includes a style override, intensity and speed.

## Native programs

Both are x86-64 standalone builds with a bundled runtime. No separate Python or pip needed. Windows is unsigned. Run Overdrive.exe on Windows 10/11, or use the following on Linux with playerctl and PulseAudio utilities (including PipeWire's PulseAudio compatibility layer).

    chmod +x Overdrive-Linux-x86_64
    ./Overdrive-Linux-x86_64

On Debian or Ubuntu install the two helpers with sudo apt install playerctl pulseaudio-utils. It needs glibc 2.28 or newer. The first start unpacks the runtime (about 140 MB) to ~/.cache/overdrive/runtime-*; later starts reuse it. Folders left by older versions can be deleted.

Launching without arguments enables output audio analysis. When specifying other options add --audio for reactive sound. The default output mix includes other apps. No microphone is used. Old or missing player session timestamps can affect timing. Linux requires a working MPRIS session. Windows uses the OS media session.

    Overdrive.exe --demo
    Overdrive.exe --show os --start 75
    Overdrive.exe --audio --auto
    Overdrive.exe --audio --offline --lrc "song.lrc"

Use --auto to bypass saved shows, --no-cache to avoid the local metadata cache and --help for the other controls. V cycles scenes, C palettes, R resets, Q exits. The shows os, mb, fa and ac are silent previews. Effects and lyrics render in real time. There is no queue access.

## Spotify and YouTube Music

Overdrive follows whichever of the two is playing. If both play, it stays with the current one. YouTube Music works in a browser tab, as an installed web app or in a desktop app that reports to the system's media controls.

Browsers do not say which site is playing. Overdrive accepts a browser when the song has an album (YouTube Music sets one, ordinary videos do not) or when a window titled YouTube Music is open. Edge does not pass on the album, so keep the YouTube Music tab in front there until the first song appears. After that the browser is remembered until its media session ends. Other music sites that set an album also work. On Linux only the album or the page address is used.

    Overdrive.exe --audio --player ytmusic
    Overdrive.exe --audio --player spotify

--player ytmusic ignores Spotify and accepts anything a browser plays with an artist and title. After a song change in a browser, Overdrive waits about a second because title and length arrive separately.

## Music analysis and privacy

The genre comes from the internet: the desktop edition asks Apple's iTunes Search and Deezer for the track's genre and, where Deezer has one, a BPM hint. Genres map to a visual family (ambient, classical, folk, jazz, soul, indie, pop, latin, hip-hop, electronic, rock, metal), which sets the default palette, the preferred scenes and how quickly the show calms down. Without a catalog match it falls back to a broad estimate from the audio.

Live analysis measures 48 spectral bands, loudness relative to the loud parts of the current song, onset density, brightness, tempo and a major/minor key estimate. These produce two values. Arousal is how intense the passage is. Valence is roughly how bright or dark it sounds. A BPM hint from Deezer steers the beat tracker toward the right tempo, including half or double time.

The visual director uses three tiers:

* Tame: quiet, sparse or slow passages. Light palettes (Mist, Jade, warm Amber for folk), gentle scenes (Tide, Orbit, Dunes, Bloom, Horizon), slower motion and lower intensity.
* Flow: the genre's own look.
* Drive: loud, dense choruses and drops. Hot palettes (Rupture, Candy, Neon for electronic), aggressive scenes (Split, Tunnel, Rain, Helix, Corona, Prism) and faster motion.

Tier changes are debounced and held for a few seconds, and scenes change on new lyric lines or beats, so the stage does not flicker. The status line shows mood, genre and tier. V and C still override scene and palette, and R returns to automatic.

Lyrics with per-word timing come first. The desktop edition asks lrc.red and LyricsPlus, then Better Lyrics, NetEase Cloud Music and Kugou for word-timed lyrics, which store a start time for every word, so held notes and fast runs line up exactly. Spotify can report a song about 10 seconds short when it blends into the next one, so recordings from 3 seconds shorter to 13 seconds longer than reported are accepted, preferring the same album. Live, remix and similar versions are rejected unless the player names them. Use [ and ] if a different edit drifts. The status line then shows WORD SYNC. lrc.red is an open catalog that lists each recording with its album and length. LyricsPlus combines several catalogs, including QQ Music. Better Lyrics only answers for songs it already has cached. If those two are slow or briefly down, line timing is shown first and word timing replaces it when it arrives. QQ Music, NetEase and Kugou sometimes file one version's words under another, so their timing is compared with LRCLIB's lines and dropped when fewer than half of the lines match. Background vocals are left out. The browser edition asks LyricsPlus, then LRCLIB. If no source has word timing for the song, LRCLIB line-timed lyrics are used, and words are spread across each line. All are queried through public, unofficial web APIs with artist, title, album and duration only. Use --no-word-sync to skip them, or --offline to disable all lookups. Enhanced LRC word times are also used as given. Example

    [00:01.00]<00:01.00>hello <00:01.80>world

For line-timed lyrics the desktop edition searches LRCLIB with several queries, from an exact artist/title/album/duration match down to a loose search with "Remastered", "feat." and similar title suffixes removed. Use --offline to disable all network lookups. The SQLite cache is under the user's local cache directory in overdrive/songs.sqlite3. Successful hits are reused for 30 days.

## Source

The Source folder includes the browser template and generator, desktop package, launcher source and tests. Run python -m overdrive --demo and python -m unittest -v from Source with Python 3.12 and NumPy installed. Use python build_web.py to regenerate the standalone page in ../release. To rebuild Overdrive.exe run python windows/make_exe.py from Source. An output path can be added as an argument. It needs Python 3.12 and Go. It downloads the official Windows embeddable CPython 3.12.10 and the win_amd64 wheels once, then compiles the Go launcher in Source/windows. To rebuild the Linux file run python linux/make_linux.py on Windows or Linux with the same tools. No external runtime is required to run the shipped executable.

## Windows Spotify cover detection

Overdrive checks Windows Spotify media thumbnails for a centered white Spotify icon and wordmark below a square cover. It crops the cover before ASCII conversion and palette analysis. Unrecognized layouts fall back to the usual center crop. Manual --cover files bypass detection.
