# DualSense haptics: what others have worked out

Web research, 2026-12-13. Purpose (user, same day): these haptics are to be used
for accessibility once they are tuned. The target game or program is not yet named.

Project claims below come from each project's own documentation. We have not run
their code. No code was copied into this project.

## How it works

- USB: a 4-channel, 48 kHz sound device. Channels 3 and 4 are the left and right
  grip motors. Several independent projects agree, and it is what we use.
- Bluetooth: no sound device. SAxense worked out a stream of 8-bit, 3 kHz stereo
  audio (HID report 0x32). 3 kHz sampling cannot carry anything above 1.5 kHz.
  Sony's format is not public; projects call this path experimental.
- Programs that declare ordinary rumble take the motors away from the audio path,
  even at zero strength (dualsense-c). This fits our rule that Steam is closed.
- dualsense-c advises against any DC offset, with a 20 Hz high-pass and soft
  limit, to protect the motors. It asks for 10 ms latency and an explicit channel
  map. It sends game audio from 55 to 200 Hz straight to the motors and found that
  this carries texture better than synthesised tones.
- No published frequency response for these motors was found.

## Projects

Licences as reported by GitHub or the project's licence file.

| Project | What it offers | Licence |
|---|---|---|
| [SAxense](https://github.com/egormanga/SAxense) | Audio haptics over Bluetooth on Linux; asks for credit | MPL-2.0 |
| [sendement/dualsense-haptics](https://github.com/sendement/dualsense-haptics) | Live system audio to haptics on Linux, USB and Bluetooth, presets including music and voice | MIT, one file MPL-2.0 |
| [dualsense-c](https://github.com/npc1607/dualsense-c) | Measured pitfalls (document in Chinese), game audio and telemetry to haptics | MIT |
| [DualSenseClient](https://github.com/DualSenseClient/DualSenseClient) | Plays a loaded audio file through the motors (search summary) | GPL-3.0 |
| [DualSense Haptic Designer](https://github.com/Jellybit/DualSense-Haptic-Designer) | Sound file to 4-channel WAV, clip composer | Not identified; check before reuse |

## Touch and accessibility

From search summaries only: the papers' full text could not be opened.

- Skin responds to roughly 10-500 Hz, most strongly at about 250-300 Hz
  ([review](https://pmc.ncbi.nlm.nih.gov/articles/PMC10901863)).
- At the wrist, people are estimated to tell apart only four to eight frequencies
  ([study](https://link.springer.com/10.1038/s41598-023-40509-7)). Hands may differ.
- Speech is made feelable by moving its loudness pattern onto a few low tones (a
  "tactile vocoder"). Four bands beat one by 5.9 percent at telling speech sounds
  apart. This is not evidence that words can be understood by touch.
- The Last of Us Part I plays dialogue through the DualSense motors. One blind
  player said it conveyed tone and emphasis; another reviewer found directional
  haptics too weak to understand the surroundings
  ([Sony-related coverage](https://www.engadget.com/the-last-of-us-part-i-accessibility-options-ps5-dualsense-haptic-feedback-dialogue-184250734.html) covers the feature).

## Conclusions for this project (our inference)

- Put information in rhythm, length, left/right side and a few well-separated
  pitches; do not rely on exact pitch or on words.
- Keep felt content around 50-300 Hz. Higher sound is mostly heard, not felt.
- Haptics should add to speech, not replace it.
- Next: compare a small set of cues with the user, by feel.
