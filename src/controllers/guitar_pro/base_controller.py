import logging
import os
import sys
from typing import Dict, List, Optional, Union, Any

logger = logging.getLogger(__name__)

# Add PyGuitarPro to the system path
script_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
repo_root = os.path.dirname(script_dir)
guitar_pro_path = os.path.join(repo_root, 'PyGuitarPro')

# Prefer a vendored PyGuitarPro checkout if present, otherwise fall back to the
# installed PyGuitarPro package.
if os.path.exists(guitar_pro_path) and guitar_pro_path not in sys.path:
    sys.path.insert(0, guitar_pro_path)

# Import PyGuitarPro modules
try:
    import guitarpro as gp
except ImportError as e:
    logger.error(f"Error importing guitarpro module: {e}")
    logger.error(
        "Install PyGuitarPro (pip install pyguitarpro) or place a checkout at "
        f"{guitar_pro_path}"
    )
    raise

from guitarpro.models import (
    Song, Track, Measure, MeasureHeader, Voice, Beat, Note, 
    Duration, TimeSignature, KeySignature, TripletFeel
)

from guitarpro import parse

class GuitarProMixin:
    """Mixin class providing basic Guitar Pro functionality."""
    
    def __init__(self):
        """Initialize the Guitar Pro controller."""
        self.current_song = None
        
    def _ensure_song_loaded(self):
        """Ensure a song is loaded before performing operations."""
        if not self.current_song:
            raise ValueError("No song is currently loaded") 