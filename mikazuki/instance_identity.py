"""Stable identifier shared by CLI grants, HTTP jobs and local dataset leases."""
import hashlib
import os
from pathlib import Path

_PROJECT = Path(__file__).resolve().parents[1]
INSTANCE_ID = hashlib.sha256(os.fsencode(os.path.normcase(str(_PROJECT)))).hexdigest()[:32]
