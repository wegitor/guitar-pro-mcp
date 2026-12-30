from typing import Dict, Any
from .base_controller import GuitarProMixin
from attr import asdict, evolve
from guitarpro.models import Color, DirectionSign, HeaderFooterElements, Marker, Padding, Point, Song
from .track_operations import TrackOperationsController
from .measure_operations import MeasureOperationsController
from .note_operations import NoteOperationsController
import logging

logger = logging.getLogger(__name__)

class SongOperationsController(TrackOperationsController, MeasureOperationsController, NoteOperationsController):
    """Controller for Guitar Pro song operations."""
    
    def get_song_info(self) -> dict:
        """Get information about the current song."""
        self._ensure_song_loaded()
        return {
            'title': self.current_song.title,
            'artist': self.current_song.artist,
            'album': self.current_song.album,
            'copyright': self.current_song.copyright,
            'subtitle': self.current_song.subtitle,
            'notice': self.current_song.notice,
            'track_count': len(self.current_song.tracks)
        }
        
    def create_new_song(self, title: str = "New Song", artist: str = "") -> bool:
        """
        Create a new Guitar Pro song.
        
        Args:
            title (str): Title for the new song
            artist (str): Artist name
            
        Returns:
            bool: True if successful
        """
        song = Song(title=title, artist=artist)
        song.tracks[0].name = "Guitar"
        song.tracks[0].channel.instrument = 24
        self.current_song = song
        return True

    def set_song_properties(self, title: str = None, artist: str = None, 
                           album: str = None, tempo: int = None) -> bool:
        """
        Set properties of the current song.
        
        Args:
            title (str, optional): Title of the song
            artist (str, optional): Artist name
            album (str, optional): Album name
            tempo (int, optional): Tempo in BPM
            
        Returns:
            bool: True if successful, False otherwise
        """
        if self.current_song is None:
            logger.warning("No song loaded")
            return False
            
        try:
            if title is not None:
                self.current_song.title = title
                
            if artist is not None:
                self.current_song.artist = artist
                
            if album is not None:
                self.current_song.album = album
                
            if tempo is not None:
                self.current_song.tempo = tempo
                
            return True
        except Exception as e:
            logger.error(f"Error setting song properties: {e}")
            return False
            
    def get_song_statistics(self) -> Dict[str, Any]:
        """
        Get statistics about the current song.
        
        Returns:
            dict: Song statistics
        """
        if self.current_song is None:
            return {"error": "No song loaded"}
            
        stats = {
            "title": self.current_song.title,
            "track_count": len(self.current_song.tracks),
            "measure_count": len(self.current_song.measureHeaders) if self.current_song.measureHeaders else 0,
            "tracks": []
        }
        
        total_beats = 0
        total_notes = 0
        
        for track_index, track in enumerate(self.current_song.tracks):
            track_notes = 0
            track_beats = 0
            
            for measure in track.measures:
                for voice in measure.voices:
                    for beat in voice.beats:
                        track_beats += 1
                        track_notes += len(beat.notes)
            
            stats["tracks"].append({
                "name": track.name,
                "string_count": len(track.strings),
                "measure_count": len(track.measures),
                "note_count": track_notes,
                "beat_count": track_beats
            })
            
            total_beats += track_beats
            total_notes += track_notes
        
        stats["total_notes"] = total_notes
        stats["total_beats"] = total_beats
        
        return stats 

    def set_lyrics(self, lyrics: str) -> bool:
        """
        Set the lyrics for the current song.
        
        Args:
            lyrics (str): The lyrics to set
            
        Returns:
            bool: True if successful, False otherwise
        """
        if self.current_song is None:
            logger.warning("No song loaded")
            return False
            
        try:
            lines = self.current_song.lyrics.lines
            lines[0].lyrics = lyrics
            for line in lines[1:]:
                line.lyrics = ""
            return True
        except Exception as e:
            logger.error(f"Error setting lyrics: {e}")
            return False

    def get_lyrics(self) -> str:
        """
        Get the lyrics of the current song.
        
        Returns:
            str: The lyrics of the song, or an empty string if no song is loaded
        """
        if self.current_song is None:
            return ""
            
        try:
            # Extract lyrics from the song's lyrics object
            if self.current_song.lyrics:
                lyrics_text = []
                for line in self.current_song.lyrics.lines:
                    if line and line.lyrics:
                        lyrics_text.append(line.lyrics)
                return "\n".join(lyrics_text)
            return ""
        except Exception as e:
            logger.error(f"Error getting lyrics: {e}")
            return ""

    def set_page_setup(self, page_setup: dict) -> bool:
        """
        Set the page setup for the current song.
        
        Args:
            page_setup (dict): A dictionary containing page setup properties
            
        Returns:
            bool: True if successful, False otherwise
        """
        if self.current_song is None:
            logger.warning("No song loaded")
            return False
            
        try:
            updates = dict(page_setup)
            for key, model in (("pageSize", Point), ("pageMargin", Padding)):
                if key in updates and isinstance(updates[key], dict):
                    updates[key] = model(**updates[key])
            if "headerAndFooter" in updates:
                flags = updates["headerAndFooter"]
                if type(flags) is not int or flags & ~int(HeaderFooterElements.all):
                    return False
            self.current_song.pageSetup = evolve(self.current_song.pageSetup, **updates)
            return True
        except Exception as e:
            logger.error(f"Error setting page setup: {e}")
            return False

    def get_page_setup(self) -> dict:
        """
        Get the page setup of the current song.
        
        Returns:
            dict: A dictionary containing page setup properties, or an empty dict if no song is loaded
        """
        if self.current_song is None:
            return {}
        setup = asdict(self.current_song.pageSetup)
        setup["headerAndFooter"] = int(setup["headerAndFooter"])
        return setup

    def set_advanced_metadata(self, metadata: dict) -> bool:
        """
        Set advanced metadata for the current song.
        
        Args:
            metadata (dict): A dictionary containing metadata properties
            
        Returns:
            bool: True if successful, False otherwise
        """
        if self.current_song is None:
            logger.warning("No song loaded")
            return False
            
        try:
            for key, value in metadata.items():
                setattr(self.current_song, key, value)
            return True
        except Exception as e:
            logger.error(f"Error setting advanced metadata: {e}")
            return False

    def get_advanced_metadata(self) -> dict:
        """
        Get advanced metadata of the current song.
        
        Returns:
            dict: A dictionary containing metadata properties, or an empty dict if no song is loaded
        """
        if self.current_song is None:
            return {}
        return {
            "subtitle": self.current_song.subtitle,
            "words": self.current_song.words,
            "music": self.current_song.music,
            "tab": self.current_song.tab,
            "instructions": self.current_song.instructions,
            "notice": self.current_song.notice
        }

    def add_repeat_group(self, start_measure: int, end_measure: int, repeat_type: str = "normal", 
                        repeat_count: int = 2, endings: list = None) -> bool:
        """
        Add a repeat group to the song.
        
        Args:
            start_measure (int): Index of the first measure in the repeat group
            end_measure (int): Index of the last measure in the repeat group
            repeat_type (str): Type of repeat ("normal", "alternate", "repeat")
            repeat_count (int): Number of times to repeat
            endings (list): List of ending numbers (e.g., [1, 2] for first and second endings)
            
        Returns:
            bool: True if successful, False otherwise
        """
        if self.current_song is None:
            logger.warning("No song loaded")
            return False
            
        headers = self.current_song.measureHeaders
        if not 0 <= start_measure <= end_measure < len(headers) or not 1 <= repeat_count <= 126:
            return False
        if repeat_type not in ("normal", "alternate", "repeat_1st", "repeat_2nd"):
            return False
        if endings is None:
            endings = {"repeat_1st": [1], "repeat_2nd": [2]}.get(repeat_type, [])
        if any(type(ending) is not int or not 1 <= ending <= 8 for ending in endings):
            return False
        headers[start_measure].isRepeatOpen = True
        headers[end_measure].repeatClose = repeat_count
        headers[end_measure].repeatAlternative = sum(1 << (ending - 1) for ending in set(endings))
        return True

    def get_repeat_groups(self) -> list:
        """Read repeat ranges from the measure flags used by Guitar Pro."""
        if self.current_song is None:
            return []

        groups = []
        start = 0
        alternatives = 0
        for index, header in enumerate(self.current_song.measureHeaders):
            if header.isRepeatOpen:
                start = index
                alternatives = 0
            alternatives |= header.repeatAlternative
            if header.repeatClose > 0:
                groups.append({
                    "type": "alternate" if alternatives else "normal",
                    "repeat_count": header.repeatClose,
                    "endings": [ending for ending in range(1, 9) if alternatives & (1 << (ending - 1))],
                    "measures": list(range(start, index + 1)),
                    "is_closed": True,
                })
                start = index + 1
                alternatives = 0
        return groups

    def add_section(self, start_measure: int, end_measure: int, name: str, 
                   text: str = None, color: tuple = None) -> bool:
        """
        Add a section to the song.
        
        Args:
            start_measure (int): Index of the first measure in the section
            end_measure (int): Index of the last measure in the section
            name (str): Name of the section (e.g., "Verse", "Chorus")
            text (str, optional): Additional text for the section
            color (tuple, optional): RGB color tuple for the section
            
        Returns:
            bool: True if successful, False otherwise
        """
        if self.current_song is None:
            logger.warning("No song loaded")
            return False
            
        headers = self.current_song.measureHeaders
        if not 0 <= start_measure <= end_measure < len(headers):
            return False
        if color is not None and (len(color) != 3 or any(
            type(channel) is not int or not 0 <= channel <= 255 for channel in color
        )):
            return False

        title = f"{name}\n{text}" if text else name
        header = headers[start_measure]
        header.marker = Marker(title) if color is None else Marker(title, Color(*color))
        header.section_end = end_measure
        return True

    def get_sections(self) -> list:
        """Read sections marked by Guitar Pro measure markers or beat text."""
        if self.current_song is None:
            return []

        headers = self.current_song.measureHeaders
        sections = []
        for index, header in enumerate(headers):
            title = header.marker.title if header.marker else None
            if title is None:
                title = next((
                    beat.text
                    for track in self.current_song.tracks
                    if index < len(track.measures)
                    for voice in track.measures[index].voices
                    for beat in voice.beats
                    if beat.text and any(word in beat.text.lower() for word in (
                        "intro", "verse", "chorus", "bridge", "solo", "outro", "coda"
                    ))
                ), None)
            if title is not None:
                sections.append((index, *title.split("\n", 1)))

        result = []
        for position, (start, name, *text) in enumerate(sections):
            next_start = sections[position + 1][0] if position + 1 < len(sections) else len(headers)
            end = getattr(headers[start], "section_end", next_start - 1)
            section = {"name": name, "start_measure": start, "end_measure": end}
            if text:
                section["text"] = text[0]
            if headers[start].marker:
                section["color"] = list(asdict(headers[start].marker.color).values())
            result.append(section)
        return result

    def add_coda(self, measure_index: int) -> bool:
        """
        Add a coda marker to a measure.
        
        Args:
            measure_index (int): Index of the measure to add the coda
            
        Returns:
            bool: True if successful, False otherwise
        """
        if self.current_song is None:
            logger.warning("No song loaded")
            return False
            
        try:
            if 0 <= measure_index < len(self.current_song.measureHeaders):
                header = self.current_song.measureHeaders[measure_index]
                for other_header in self.current_song.measureHeaders:
                    if other_header.direction and other_header.direction.name == "Coda":
                        other_header.direction = None
                header.direction = DirectionSign("Coda")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Error adding coda: {e}")
            return False

    def add_double_bar(self, measure_index: int) -> bool:
        """
        Add a double bar line to a measure.
        
        Args:
            measure_index (int): Index of the measure to add the double bar
            
        Returns:
            bool: True if successful, False otherwise
        """
        if self.current_song is None:
            logger.warning("No song loaded")
            return False
            
        try:
            if 0 <= measure_index < len(self.current_song.measureHeaders):
                header = self.current_song.measureHeaders[measure_index]
                header.hasDoubleBar = True
                return True
            return False
            
        except Exception as e:
            logger.error(f"Error adding double bar: {e}")
            return False

    def get_song_structure(self) -> dict:
        """
        Get the complete song structure including sections, repeats, and markers.
        
        Returns:
            dict: Dictionary containing the song structure
        """
        if self.current_song is None:
            return {}
            
        try:
            structure = {
                "sections": self.get_sections(),
                "repeat_groups": self.get_repeat_groups(),
                "markers": []
            }
            
            for index, header in enumerate(self.current_song.measureHeaders):
                if header.marker:
                    structure["markers"].append({"type": "marker", "text": header.marker.title, "measure": index})
                if header.hasDoubleBar:
                    structure["markers"].append({"type": "double_bar", "measure": index})
                if header.direction:
                    structure["markers"].append({"type": "direction", "text": header.direction.name, "measure": index})
            for track in self.current_song.tracks:
                for index, measure in enumerate(track.measures):
                    for voice in measure.voices:
                        for beat_index, beat in enumerate(voice.beats):
                            if beat.text:
                                structure["markers"].append({
                                    "type": "text", "text": beat.text, "measure": index, "beat": beat_index
                                })

            return structure
            
        except Exception as e:
            logger.error(f"Error getting song structure: {e}")
            return {}
