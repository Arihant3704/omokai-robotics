# conftest.py — isolates tests from system ROS 2 pytest plugins
# Place this in the mission_control/ directory.
# Run tests with:
#   PYTHONPATH=. python -m pytest tests/ -v
import sys
import os

# Ensure mission_control is on the path
sys.path.insert(0, os.path.dirname(__file__))
