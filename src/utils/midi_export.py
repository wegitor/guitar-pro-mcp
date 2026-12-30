"""Export Guitar Pro notes and their timing as a Standard MIDI File."""

import logging

import mido
from guitarpro.models import BeatStatus, Duration, NoteType

logger = logging.getLogger(__name__)


def convert_to_midi(song, output_path: str) -> bool:
    """Write a MIDI file and report whether it was saved."""
    try:
        midi = mido.MidiFile()
        origin = song.measureHeaders[0].start

        def tick(start):
            return round((start - origin) * midi.ticks_per_beat / Duration.quarterTime)

        conductor = midi.add_track()
        tempos = {0: song.tempo}
        for track in song.tracks:
            midi_track = midi.add_track(track.name)
            channel = 9 if track.isPercussionTrack else track.channel.channel % 16
            midi_track.append(mido.MetaMessage("midi_port", port=track.channel.channel // 16))
            if not track.isPercussionTrack:
                midi_track.append(mido.Message("program_change", channel=channel, program=track.channel.instrument))

            notes = []
            previous_notes = {}
            tuning = {string.number: string.value for string in track.strings}
            for measure in track.measures:
                for voice_index, voice in enumerate(measure.voices):
                    offset = measure.start
                    for beat in voice.beats:
                        start = beat.start if beat.start is not None else offset
                        offset = start + beat.duration.time
                        change = beat.effect.mixTableChange
                        if change and change.tempo:
                            tempos[tick(start)] = change.tempo.value
                        if beat.status == BeatStatus.rest:
                            continue
                        for note in beat.notes:
                            if note.type == NoteType.rest:
                                continue
                            key = (voice_index, note.string)
                            end_tick = max(tick(start) + 1, tick(offset))
                            previous = previous_notes.get(key)
                            if note.type == NoteType.tie and previous:
                                previous[1] = end_tick
                                continue
                            pitch = note.value if track.isPercussionTrack else tuning[note.string] + note.value
                            span = [tick(start), end_tick, pitch, max(1, min(note.velocity, 127))]
                            notes.append(span)
                            previous_notes[key] = span

            events = []
            for start, end, pitch, velocity in notes:
                events.append((start, 1, mido.Message("note_on", channel=channel, note=pitch, velocity=velocity)))
                events.append((end, 0, mido.Message("note_off", channel=channel, note=pitch, velocity=0)))
            append_events(midi_track, events)

        events = [
            (start, 0, mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(tempo)))
            for start, tempo in tempos.items()
        ]
        previous_signature = None
        for header in song.measureHeaders:
            signature = (header.timeSignature.numerator, header.timeSignature.denominator.value)
            if signature != previous_signature:
                events.append((tick(header.start), 1, mido.MetaMessage(
                    "time_signature", numerator=signature[0], denominator=signature[1]
                )))
                previous_signature = signature

        append_events(conductor, events)
        midi.save(output_path)
        return True
    except Exception as error:
        logger.error("Error converting to MIDI: %s", error)
        return False


def append_events(track, events):
    """Convert absolute event positions to MIDI delta times."""
    previous = 0
    for start, _, message in sorted(events, key=lambda event: event[:2]):
        track.append(message.copy(time=start - previous))
        previous = start
