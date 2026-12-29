"""
JSON export/import utility for Guitar Pro files.

This module provides functions to convert Guitar Pro song objects to and from JSON format,
allowing for easier interchange with other systems.
"""

import json
import logging
from typing import Dict, Any, Optional

from guitarpro import models

logger = logging.getLogger(__name__)

def song_to_json(song) -> Dict[str, Any]:
    """
    Convert a Guitar Pro song to a JSON-serializable dictionary.
    
    Args:
        song: Guitar Pro song object
        
    Returns:
        dict: JSON-serializable dictionary representing the song
    """
    if song is None:
        return {}
    
    # Basic song metadata
    song_data = {
        "metadata": {
            "title": song.title,
            "artist": song.artist,
            "album": song.album,
            "author": song.words,
            "copyright": song.copyright,
            "transcriber": song.tab,
            "instructions": song.instructions,
            "comments": song.notice,
            "tempo": song.tempo
        },
        "tracks": []
    }
    
    # Process tracks
    for track_index, track in enumerate(song.tracks):
        track_data = {
            "name": track.name,
            "index": track_index,
            "is_percussion": track.isPercussionTrack,
            "channel": {
                "channel": track.channel.channel,
                "effectChannel": track.channel.effectChannel,
                "instrument": track.channel.instrument,
                "volume": track.channel.volume,
                "balance": track.channel.balance,
                "chorus": track.channel.chorus,
                "reverb": track.channel.reverb,
                "phaser": track.channel.phaser,
                "tremolo": track.channel.tremolo
            },
            "strings": [],
            "measures": []
        }
        
        # Add string tunings
        for string in track.strings:
            track_data["strings"].append({
                "number": string.number,
                "value": string.value
            })
        
        # Process measures, voices, beats, and notes
        for measure_index, measure in enumerate(track.measures):
            measure_data = {
                "index": measure_index,
                "voices": []
            }
            
            for voice_index, voice in enumerate(measure.voices):
                voice_data = {
                    "index": voice_index,
                    "beats": []
                }
                
                for beat_index, beat in enumerate(voice.beats):
                    beat_data = {
                        "index": beat_index,
                        "duration": {
                            "value": beat.duration.value,
                            "is_dotted": beat.duration.isDotted,
                            "is_rest": beat.status == models.BeatStatus.rest
                        },
                        "notes": []
                    }
                    
                    for note in beat.notes:
                        note_data = {
                            "string": note.string,
                            "value": note.value,
                            "velocity": note.velocity,
                            "is_tied": note.type == models.NoteType.tie,
                            "is_rest": note.type == models.NoteType.rest,
                            "effect": {}
                        }
                        
                        # Add note effects if present
                        if note.effect:
                            if note.effect.isBend:
                                note_data["effect"]["bend"] = True
                            if note.effect.isHarmonic:
                                note_data["effect"]["harmonic"] = True
                            if note.effect.ghostNote:
                                note_data["effect"]["ghost"] = True
                            if note.effect.slides:
                                note_data["effect"]["slide"] = True
                            if note.effect.vibrato:
                                note_data["effect"]["vibrato"] = True
                            # Add more effects as needed
                        
                        beat_data["notes"].append(note_data)
                    
                    voice_data["beats"].append(beat_data)
                
                measure_data["voices"].append(voice_data)
            
            track_data["measures"].append(measure_data)
        
        song_data["tracks"].append(track_data)
    
    return song_data

def export_to_json(song, file_path: str) -> bool:
    """
    Export a Guitar Pro song to a JSON file.
    
    Args:
        song: Guitar Pro song object
        file_path (str): Path to save the JSON file
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        song_data = song_to_json(song)
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(song_data, f, indent=2, ensure_ascii=False)
        
        return True
    except Exception as e:
        logger.error(f"Error exporting to JSON: {e}")
        return False

def json_to_song(json_data: Dict[str, Any], gp) -> Any:
    """
    Convert JSON data to a Guitar Pro song object.
    
    Args:
        json_data (dict): JSON data representing a Guitar Pro song
        gp: Guitar Pro module (guitarpro)
        
    Returns:
        Any: Guitar Pro song object
    """
    try:
        # Create a new song
        song = gp.models.Song()
        
        # Set metadata
        metadata = json_data.get("metadata", {})
        song.title = metadata.get("title", "")
        song.artist = metadata.get("artist", "")
        song.album = metadata.get("album", "")
        song.words = metadata.get("author", "")
        song.copyright = metadata.get("copyright", "")
        song.tab = metadata.get("transcriber", "")
        song.instructions = metadata.get("instructions", "")
        song.notice = metadata.get("comments", [])
        song.tempo = metadata.get("tempo", 120)
        
        tracks = json_data.get("tracks", [])
        measure_count = max((len(track.get("measures", [])) for track in tracks), default=0)
        if measure_count:
            song.measureHeaders.clear()
            for index in range(measure_count):
                start = song.measureHeaders[-1].end if index else gp.models.Duration.quarterTime
                song.addMeasureHeader(gp.models.MeasureHeader(number=index + 1, start=start))
        if tracks:
            song.tracks.clear()
        if isinstance(song.notice, str):
            song.notice = song.notice.splitlines()

        for number, track_data in enumerate(tracks, start=1):
            track = gp.models.Track(
                song, number=number, name=track_data.get("name", "Track"),
                isPercussionTrack=track_data.get("is_percussion", False),
            )
            song.tracks.append(track)
            channel = track_data.get("channel", {})
            for key in ("channel", "effectChannel", "instrument", "volume", "balance",
                        "chorus", "reverb", "phaser", "tremolo"):
                if key in channel:
                    setattr(track.channel, key, channel[key])
            if "strings" in track_data:
                track.strings = [
                    gp.models.GuitarString(string.get("number", 1), string.get("value", 64))
                    for string in track_data["strings"]
                ]

            for measure, measure_data in zip(track.measures, track_data.get("measures", [])):
                for voice, voice_data in zip(measure.voices, measure_data.get("voices", [])):
                    start = measure.start
                    for beat_data in voice_data.get("beats", []):
                        data = beat_data.get("duration", {})
                        duration = gp.models.Duration(value=data.get("value", 4), isDotted=data.get("is_dotted", False))
                        notes = beat_data.get("notes", [])
                        status = gp.models.BeatStatus.normal if notes else gp.models.BeatStatus.empty
                        if data.get("is_rest"):
                            status = gp.models.BeatStatus.rest
                        beat = gp.models.Beat(voice, duration=duration, start=start, status=status)
                        voice.beats.append(beat)
                        start += duration.time
                        for note_data in notes:
                            note_type = gp.models.NoteType.normal
                            if note_data.get("is_tied"):
                                note_type = gp.models.NoteType.tie
                            elif note_data.get("is_rest"):
                                note_type = gp.models.NoteType.rest

                            effects = note_data.get("effect", {})
                            effect = gp.models.NoteEffect(
                                bend=gp.models.BendEffect() if effects.get("bend") else None,
                                harmonic=gp.models.NaturalHarmonic() if effects.get("harmonic") else None,
                                ghostNote=bool(effects.get("ghost")),
                                slides=[gp.models.SlideType.shiftSlideTo] if effects.get("slide") else [],
                                vibrato=bool(effects.get("vibrato")),
                            )
                            beat.notes.append(gp.models.Note(
                                beat, string=note_data.get("string", 1), value=note_data.get("value", 0),
                                velocity=note_data.get("velocity", 100), type=note_type, effect=effect,
                            ))

        return song
    except Exception as e:
        logger.error(f"Error converting JSON to song: {e}")
        return None

def import_from_json(file_path: str, gp) -> Optional[Any]:
    """
    Import a song from a JSON file.
    
    Args:
        file_path (str): Path to the JSON file
        gp: Guitar Pro module (guitarpro)
        
    Returns:
        Optional[Any]: Guitar Pro song object, or None if import fails
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            json_data = json.load(f)
        
        return json_to_song(json_data, gp)
    except Exception as e:
        logger.error(f"Error importing from JSON: {e}")
        return None
