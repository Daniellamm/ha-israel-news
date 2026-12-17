"""Load the standalone adapters without importing Home Assistant."""
from pathlib import Path
import sys
from types import ModuleType

root = Path(__file__).resolve().parents[1] / "custom_components" / "israel_news"
sys.path.insert(0, str(root))
pkg = ModuleType("test_brief_package")
pkg.__path__ = [str(root)]
sys.modules[pkg.__name__] = pkg
