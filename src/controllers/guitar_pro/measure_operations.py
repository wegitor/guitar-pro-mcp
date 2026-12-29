from .base_controller import GuitarProMixin
from guitarpro.models import (
    Beat, BeatStatus, KeySignature, Measure, MeasureHeader, MixTableChange,
    MixTableItem, TimeSignature,
)

class MeasureOperationsController(GuitarProMixin):
    """Controller for Guitar Pro measure operations."""
    
    def add_measure_header(self) -> int:
        """
        Add a new measure header to the song.
        
        Returns:
            int: Index of the new measure header
        """
        if self.current_song is None:
            self.create_new_song()
            
        previous = self.current_song.measureHeaders[-1]
        header = MeasureHeader(number=previous.number + 1, start=previous.end)
        
        # Set up default time signature (4/4)
        time_sig = TimeSignature()
        time_sig.numerator = 4
        time_sig.denominator.value = 4
        header.timeSignature = time_sig
        
        # Set up default key signature (C major)
        header.keySignature = KeySignature.CMajor
        
        # Add the header to the song
        self.current_song.addMeasureHeader(header)
        
        # For each track, add a new measure with this header
        for track in self.current_song.tracks:
            track.measures.append(Measure(track, header))
            
        return len(self.current_song.measureHeaders) - 1
        
    def set_time_signature(self, measure_index: int, numerator: int, denominator: int) -> bool:
        """
        Set the time signature for a measure.
        
        Args:
            measure_index (int): Index of the measure
            numerator (int): Numerator of time signature (e.g., 4 for 4/4)
            denominator (int): Denominator of time signature (e.g., 4 for 4/4)
            
        Returns:
            bool: True if successful, False otherwise
        """
        if (self.current_song is None or measure_index < 0 or not 1 <= numerator <= 127
                or denominator not in (1, 2, 4, 8, 16, 32, 64)):
            return False
            
        # Ensure we have enough measure headers
        while measure_index >= len(self.current_song.measureHeaders):
            self.add_measure_header()
            
        header = self.current_song.measureHeaders[measure_index]
        
        # Set the time signature
        header.timeSignature.numerator = numerator
        header.timeSignature.denominator.value = denominator
        headers = self.current_song.measureHeaders
        for index in range(measure_index + 1, len(headers)):
            following = headers[index]
            start = headers[index - 1].end
            shift = start - following.start
            following.start = start
            for track in self.current_song.tracks:
                for voice in track.measures[index].voices:
                    for beat in voice.beats:
                        if beat.start is not None:
                            beat.start += shift
        
        return True
        
    def set_key_signature(self, measure_index: int, key: int) -> bool:
        """
        Set the key signature for a measure.
        
        Args:
            measure_index (int): Index of the measure
            key (int): Key value (-7 to 7, where 0 is C, 1 is G, -1 is F, etc.)
            
        Returns:
            bool: True if successful, False otherwise
        """
        if self.current_song is None or measure_index < 0 or not -7 <= key <= 7:
            return False
            
        # Ensure we have enough measure headers
        while measure_index >= len(self.current_song.measureHeaders):
            self.add_measure_header()
            
        header = self.current_song.measureHeaders[measure_index]
        
        # Set the key signature
        header.keySignature = KeySignature((key, 0))
        
        return True
        
    def set_tempo(self, measure_index: int, tempo: int) -> bool:
        """
        Set the tempo for a measure.
        
        Args:
            measure_index (int): Index of the measure
            tempo (int): Tempo in BPM
            
        Returns:
            bool: True if successful, False otherwise
        """
        if self.current_song is None or measure_index < 0 or tempo <= 0:
            return False
            
        # Ensure we have enough measure headers
        while measure_index >= len(self.current_song.measureHeaders):
            self.add_measure_header()
            
        if measure_index == 0:
            self.current_song.tempo = tempo
            return True

        measure = self.current_song.tracks[0].measures[measure_index]
        voice = measure.voices[0]
        if not voice.beats:
            voice.beats.append(Beat(voice, start=measure.start, status=BeatStatus.rest))
        beat = voice.beats[0]
        if beat.effect.mixTableChange is None:
            beat.effect.mixTableChange = MixTableChange()
        beat.effect.mixTableChange.tempo = MixTableItem(value=tempo)
        
        return True

    def get_measure_info(self, track_number: int, measure_number: int) -> dict:
        """Get information about a specific measure."""
        self._ensure_song_loaded()
        if not 0 <= track_number < len(self.current_song.tracks):
            raise ValueError(f"Invalid track number: {track_number}")
            
        track = self.current_song.tracks[track_number]
        if not 0 <= measure_number < len(track.measures):
            raise ValueError(f"Invalid measure number: {measure_number}")
            
        measure = track.measures[measure_number]
        return {
            'time_signature': f"{measure.timeSignature.numerator}/{measure.timeSignature.denominator}",
            'key_signature': measure.keySignature.name,
            'repeat_start': measure.header.repeatStart,
            'repeat_end': measure.header.repeatEnd,
            'repeat_count': measure.header.repeatCount,
            'voice_count': len(measure.voices)
        }
