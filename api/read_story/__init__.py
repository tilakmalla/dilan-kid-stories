import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reactions_core import handle_read_story

main = handle_read_story
