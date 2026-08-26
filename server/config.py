"""
Groot - Server Configuration
"""

from pathlib import Path


# ============================================================
# PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
BACKUP_DIR = DATA_DIR / "backups"

ENCODINGS_PATH = DATA_DIR / "known_faces.pkl"


# Create directories automatically
DATA_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# SERVER
# ============================================================

HOST = "0.0.0.0"
PORT = 8765


# ============================================================
# OLLAMA
# ============================================================

OLLAMA_URL = "http://localhost:11434/api/chat"

# Faster model for CPU
OLLAMA_MODEL = "llama3.2:3b"

SYSTEM_PROMPT = (
    "You are Groot, a helpful, concise personal AI assistant running locally. "
    "Keep spoken replies short, around 2-4 sentences, since they will be "
    "read aloud via text-to-speech, unless the user explicitly asks for detail."
)


# ============================================================
# FACE RECOGNITION
# ============================================================

# Lower = stricter matching
FACE_TOLERANCE = 0.50

# Prevent very small faces from being enrolled
MIN_FACE_WIDTH = 60
MIN_FACE_HEIGHT = 60

# Minimum input image size
MIN_IMAGE_WIDTH = 160
MIN_IMAGE_HEIGHT = 160

# Image quality
MIN_BLUR_SCORE = 40.0

MIN_BRIGHTNESS = 25
MAX_BRIGHTNESS = 235

# Maximum samples per person
MAX_SAMPLES_PER_PERSON = 20

# Used to detect duplicate enrollment
DUPLICATE_TOLERANCE = 0.40

# Recognition result cache
RECOGNITION_CACHE_SECONDS = 1.0
