import math
import struct

import pygame


class ChristmasAudio:
    def __init__(self, sample_rate=22050, volume=0.035):
        self.channel = None
        self.volume = volume
        self._sound = self._create_sound(sample_rate)

    def _create_sound(self, sample_rate):
        bpm = 50
        beat = 60.0 / bpm
        melody_transpose = -12
        melody = [
            ("E5", 1), ("E5", 1), ("E5", 2),
            ("E5", 1), ("E5", 1), ("E5", 2),
            ("E5", 1), ("G5", 1), ("C5", 1.5), ("D5", 0.5),
            ("E5", 4),
            ("F5", 1), ("F5", 1), ("F5", 1.5), ("F5", 0.5),
            ("F5", 1), ("E5", 1), ("E5", 1), ("E5", 0.5), ("E5", 0.5),
            ("E5", 1), ("D5", 1), ("D5", 1), ("E5", 1),
            ("D5", 2), ("G5", 2),
        ]
        chords = [
            ("C3", "G3", "E4"),
            ("C3", "G3", "E4"),
            ("F2", "A3", "F4"),
            ("G2", "G3", "D4"),
        ]
        notes = {
            "C3": 48, "F2": 41, "G2": 43,
            "C5": 72, "D5": 74, "E5": 76, "F5": 77, "G5": 79,
            "G3": 55, "A3": 57, "E4": 64, "F4": 65, "D4": 62,
        }

        total_seconds = sum(beats * beat for _, beats in melody)
        frame_count = int(total_seconds * sample_rate)
        samples = bytearray(frame_count * 2)
        frame = 0
        chord_index = 0

        for name, beats in melody:
            duration = beats * beat
            note_frames = int(duration * sample_rate)
            fundamental = 440.0 * (
                2.0 ** ((notes[name] + melody_transpose - 69) / 12.0)
            )
            chord = chords[chord_index % len(chords)]
            chord_frequencies = [
                440.0 * (
                    2.0 ** ((notes[chord_name] + melody_transpose - 69) / 12.0)
                )
                for chord_name in chord
            ]

            for index in range(note_frames):
                absolute_index = frame + index
                if absolute_index >= frame_count:
                    break
                t = index / sample_rate

                fade_in = min(1.0, t / 0.035)
                fade_out = min(1.0, (duration - t) / 0.14)
                envelope = fade_in * fade_out

                tone = (
                    math.sin(2 * math.pi * fundamental * t)
                    + 0.025 * math.sin(2 * math.pi * fundamental * 2 * t)
                ) * envelope * 0.10

                harmony = 0.0
                for harmonic_index, frequency in enumerate(chord_frequencies):
                    harmony += (
                        math.sin(2 * math.pi * frequency * t)
                        * (0.003 if harmonic_index == 0 else 0.002)
                    )

                shimmer = 0.0005 * math.sin(
                    2 * math.pi * fundamental * t
                ) * max(0.0, math.sin(math.pi * t / duration))
                value = max(-1.0, min(1.0, tone + harmony + shimmer))
                struct.pack_into("<h", samples, absolute_index * 2,
                                 int(value * 32767))

            frame += note_frames
            chord_index += 1

        try:
            return pygame.mixer.Sound(buffer=bytes(samples))
        except (pygame.error, ValueError):
            return None

    def start(self):
        if self._sound is None:
            return
        self._sound.set_volume(self.volume)
        self.channel = self._sound.play(loops=-1)

    def set_paused(self, paused):
        if self.channel is not None:
            if paused:
                self.channel.pause()
            else:
                self.channel.unpause()
