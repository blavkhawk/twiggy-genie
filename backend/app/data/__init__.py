from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
SOURCE_DIR = DATA_DIR / "source"
RESTAURANTS_PATH = SOURCE_DIR / "restaurants.json"
DISHES_PATH = SOURCE_DIR / "dishes.json"
INTENTS_PATH = SOURCE_DIR / "intents.json"

__all__ = [
    "DATA_DIR",
    "DISHES_PATH",
    "INTENTS_PATH",
    "RESTAURANTS_PATH",
    "SOURCE_DIR",
]
