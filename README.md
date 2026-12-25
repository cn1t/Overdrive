# Overdrive

**A lyric visualizer for your terminal.** Play a song in Spotify or YouTube Music and Overdrive puts the words on screen as they are sung, in front of ASCII scenes that react to the music.

![Overdrive demo: large ASCII lyrics over animated scenes](docs/demo.gif)

## Features

- **Word-by-word lyrics** when a source has them, line-timed lyrics otherwise. They are found automatically.
- **Follows your player.** Works with Spotify and YouTube Music, including seeking and pausing.
- **Reacts to the sound.** Bass, beats, tempo and loudness drive the motion.
- **Fits the song.** Genre and mood choose the scene, and the album cover sets the colors and appears as an ASCII portrait.
- **11 scenes**, 6 palettes and extra effects, automatic or picked by hand.
- **Custom resolution** Resolution of ASCII matches the size of the window
- **No account or API key**, and no Python needed for the ready-made programs.

## Install

Download the program for your system from [Releases](../../releases), or [build it yourself](#build). Both are for 64-bit Intel/AMD computers.

### Windows 10 and 11

Run `Overdrive.exe`. The program is not signed, so Windows may show a warning the first time.

### Linux

On Debian or Ubuntu:

```bash
sudo apt install playerctl pulseaudio-utils
chmod +x Overdrive-Linux-x86_64
./Overdrive-Linux-x86_64
```

Needs glibc 2.28 or newer, and PulseAudio or PipeWire with PulseAudio support. The first start takes longer because it unpacks about 140 MB into `~/.cache/overdrive`.

## Use

Start Overdrive, then play a song. A larger window or smaller terminal font shows more detail; 145 × 40 characters or more looks best.

To see it without playing anything:

```
Overdrive.exe --demo
```

### Keys

| Key | Action |
| --- | --- |
| `V` / `C` | Next scene / next palette |
| `E` | Next extra effect |
| `B` | Big lyrics: phrase, single word or off |
| `[` / `]` | Shift lyrics by 0.1 s, if they run early or late |
| `W` | Reactive line: line, spiral or off |
| `A` / `Y` | Cover portrait / cover colors on or off |
| `T` | Color fades on or off |
| `R` | Back to automatic |
| `Q` or `Esc` | Quit |

### Useful options

With no options, Overdrive listens to your computer's sound output. When you add options, include `--audio` to keep that on.

| Option | Effect |
| --- | --- |
| `--audio` | React to the computer's sound output |
| `--player spotify` | Follow only Spotify |
| `--player ytmusic` | Ignore Spotify and accept any browser playback with an artist and title |
| `--lrc song.lrc` | Use your own timed lyrics |
| `--cover album.jpg` | Use your own cover |
| `--offline` | Make no network requests |
| `--no-cache` | Do not store or reuse song data |
| `--help` | Show all options |

### YouTube Music in a browser

Browsers do not tell other programs which site is playing. Overdrive recognizes YouTube Music by the song's album or, on Windows, by the window title. If a song is not picked up, bring the YouTube Music tab to the front or use `--player ytmusic`. Edge hides the album, so keep the tab in front there until the first song appears.

## Good to know

- **Not every song has word timing.** The status line shows `WORD SYNC` when it does, or `CACHED` for a song loaded from the local cache.
- **Lyrics come from public, unofficial services**: lrc.red, LyricsPlus, Better Lyrics, NetEase Cloud Music, Kugou and LRCLIB. They can be incomplete or unavailable.
- **Privacy:** artist, title, album and length are sent to those services, and song details to iTunes Search and Deezer for the genre. Audio is analyzed on your computer and never uploaded. The microphone is not used.
- **Flashing:** expect fast movement and high contrast.

## Run from source

Needs Python 3.12. On Linux, install the two packages above as well.

```bash
cd Source
python -m pip install .
python launch.py
```

Run the tests:

```bash
python -m unittest
```

## Build

Needs Python 3.12 and [Go](https://go.dev/dl/). Run from `Source`. The first build downloads the Python runtime and libraries.

| Command | Result |
| --- | --- |
| `python windows/make_exe.py` | `Overdrive.exe` |
| `python linux/make_linux.py` | `Overdrive-Linux-x86_64` |
| `python build_web.py` | `release/Overdrive.html`, a browser version for local audio files |

Every push to `main` is tested, built and published as a new release by [GitHub Actions](.github/workflows/release.yml). The version comes from `Source/pyproject.toml`, with the run number as its last part. Add `[skip ci]` to a commit message to skip it.

[docs/DETAILS.md](docs/DETAILS.md) explains the scenes, music analysis, lyric matching and browser version.

## Disclaimer

Overdrive is an independent project, not affiliated with Spotify, YouTube or any lyrics service. Lyrics and cover art belong to their respective owners and are not included in this repository.
