import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from zipfile import BadZipFile, ZipFile

from gp_backend.bridge import AlphaTabBridge

from .base_controller import GuitarProMixin, gp
from utils.json_export import json_to_song
from .chord_operations import ChordOperationsController
from .file_operations import FileOperationsController
from .song_operations import SongOperationsController
from .track_operations import TrackOperationsController
from .measure_operations import MeasureOperationsController
from .note_operations import NoteOperationsController

class GuitarProController(GuitarProMixin):
    """Main controller for Guitar Pro operations."""
    
    def __init__(self):
        """Initialize the controller with all operation handlers."""
        super().__init__()
        self.file_ops = FileOperationsController()
        self.song_ops = SongOperationsController()
        self.track_ops = TrackOperationsController()
        self.measure_ops = MeasureOperationsController()
        self.note_ops = NoteOperationsController()
        self.chord_ops = ChordOperationsController()
        self._gp = None
        self._lock = RLock()

    def _use_gp(self, bridge):
        if self._gp is not None:
            self._gp.close()
        self._gp = bridge
        if bridge is not None:
            self.current_song = None

    def _open_gp(self, operation, *args):
        bridge = AlphaTabBridge()
        try:
            result = bridge.call(operation, *args)
        except Exception:
            bridge.close()
            raise
        self._use_gp(bridge)
        return result

    def load_file(self, file_path):
        path = Path(file_path).resolve()
        with self._lock:
            if path.suffix.lower() != ".gp":
                self.file_ops.load_file(str(path))
                self.current_song = self.file_ops.current_song
                self._use_gp(None)
                return []

            try:
                with ZipFile(path) as archive:
                    if "Content/score.gpif" not in archive.namelist():
                        raise ValueError("The .gp archive does not contain Content/score.gpif")
            except BadZipFile as error:
                raise ValueError("Expected a Guitar Pro 7/8 .gp archive") from error

            features = self._open_gp("load_file", str(path))
            return [f"Check preservation of {feature} when editing this .gp file." for feature in features]

    def create_new_song(self, title="New Song", artist="", score_format="gp5"):
        with self._lock:
            if score_format == "gp5":
                if not self.song_ops.create_new_song(title, artist):
                    return False
                self.current_song = self.song_ops.current_song
                self._use_gp(None)
                return True
            if score_format != "gp":
                raise ValueError("Score format must be gp or gp5")
            return self._open_gp("create_new_song", title, artist)

    def import_from_json(self, file_path):
        with self._lock:
            with open(file_path, encoding="utf-8") as file:
                data = json.load(file)
            if isinstance(data, dict) and data.get("format") == "gp":
                return self._open_gp("import_from_json", data)
            song = json_to_song(data, gp)
            if song is None:
                return False
            self.current_song = song
            self._use_gp(None)
            return True

    def save_file(self, file_path, allow_lossy=False):
        path = Path(file_path).resolve()
        with self._lock:
            if self._gp is not None:
                if path.suffix.lower() != ".gp":
                    raise ValueError("Save this .gp score with a .gp extension")
                return self._gp.call("save_file", str(path), allow_lossy)
            self.file_ops.current_song = self.current_song
            if path.suffix.lower() != ".gp":
                self.file_ops.save_file(str(path))
                return []
            with TemporaryDirectory() as directory:
                temporary_score = str(Path(directory) / "score.gp5")
                self.file_ops.save_file(temporary_score)
                bridge = AlphaTabBridge()
                try:
                    bridge.call("load_legacy", temporary_score)
                    return bridge.call("save_file", str(path), allow_lossy)
                finally:
                    bridge.close()
        
    def __getattr__(self, name):
        """Delegate method calls to the appropriate operation handler."""
        # Try each operation handler in order
        for handler in [self.file_ops, self.song_ops, self.track_ops, 
                       self.measure_ops, self.note_ops, self.chord_ops]:
            if hasattr(handler, name):
                # Create a method that calls the handler's method
                def create_method(handler, method_name):
                    def method(*args, **kwargs):
                        with self._lock:
                            if self._gp is not None:
                                return self._gp.call(method_name, *args, **kwargs)
                            handler.current_song = self.current_song
                            result = getattr(handler, method_name)(*args, **kwargs)
                            self.current_song = handler.current_song
                            return result
                    return method
                return create_method(handler, name)
        raise AttributeError(f"'{self.__class__.__name__}' has no attribute '{name}'")
