# SRT → CapCut: time a video edit to its voice-over

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![Tkinter](https://img.shields.io/badge/GUI-Tkinter-555555)
![CapCut](https://img.shields.io/badge/CapCut-5.x%20%2F%206.x-000000)
![ElevenLabs](https://img.shields.io/badge/voice--over-ElevenLabs-000000?logo=elevenlabs&logoColor=white)

A small desktop tool I wrote for my YouTube videos. The narration is an AI voice-over
(ElevenLabs) with a subtitle file (SRT), one line per scene. Lining up every picture with its line
in CapCut by hand was the slowest step of each episode. This tool does it in seconds.

<p align="center">
  <img src="images/before-after.png" alt="Before: five clips at default 3-second lengths, out of step with the voice-over. After: each clip starts with its voice-over line and lasts until the next one, video clips sped up or slowed down to fit, with a subtitle on top of each." width="900">
</p>

## What it does

1. **Pick the SRT file and a CapCut project.** Projects are listed from CapCut's own project list,
   newest first, or you can browse to a folder.
2. **Clip *n* is timed to subtitle line *n*.** It starts when the line starts and lasts until the next
   line begins, so there are no gaps. The last clip keeps its line's length.
   - **Photos** simply take the new length.
   - **Video clips** are sped up or slowed down to fit, between **0.4× and 2.0×** so motion still
     looks natural. A clip is never stretched past the end of its source footage.
3. **Subtitles are added** on their own text track, `SRT_subtitles`, in the style of a caption that
   is already in the project (or plain white text if there isn't one). Running the tool again
   replaces only that track, so titles and other text tracks stay.
4. **The log** lists every clip's new timing and speed, and warns if the number of clips and
   subtitle lines don't match.

## Safety

- **Backup first:** every timeline file is copied to `.pre_srt.bak` before the first change.
- **CapCut must be closed:** the tool checks, because CapCut overwrites the project when it closes it.
- **Every timeline is updated:** newer CapCut keeps a copy of the timeline in `Timelines/<id>/`, and
  both copies are updated so they can't drift apart.
- **Atomic writes:** files are written to a temporary file and then swapped in, so a crash can't
  leave a half-written project.

> [!NOTE]
> This edits CapCut's internal project files (`draft_info.json`), which CapCut doesn't document or
> support. It works with the CapCut 5.x/6.x desktop layout, but a CapCut update can change the format.
> Try it on a copy of a project first. Encrypted projects can't be read and are skipped.

## Run it

Needs Python 3.9+ and nothing else (Tkinter comes with Python).

```bash
python srt_to_capcut.py
```

1. Quit CapCut.
2. In the window, choose the SRT file and the project, then click **Apply SRT to project**.
3. Open the project in CapCut again.

To undo, replace `draft_info.json` with its `.pre_srt.bak` copy.

## Tests

The timing, speed and subtitle logic is tested on a small synthetic CapCut project, so CapCut isn't
needed to run them:

```bash
pip install pytest
python -m pytest tests
```

## How it fits my workflow

```mermaid
flowchart LR
    A["✍️ Script"] --> B["🎙️ ElevenLabs<br/>voice-over + SRT"]
    C["🖼️ Images & clips<br/>one per line"] --> D["🎬 CapCut project"]
    B --> E["⚡ SRT → CapCut<br/>timing + subtitles"]
    D --> E
    E --> F["✅ Review & export"]
```

The voice-over and subtitles are generated first. The images and clips go into CapCut in order,
and this tool does the timing. What's left by hand is the creative part: checking each cut,
transitions and music.
