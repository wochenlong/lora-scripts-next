"""Training subprocess entry: enable China hub routing, then run accelerate launch."""

from __future__ import annotations

import os
import sys

from mikazuki.china_hub import enable_china_hub

# Accelerate starts new interpreters. Python patches do not survive the spawn.
if enable_china_hub():
    os.environ["MIKAZUKI_MS_CLIP"] = "1"

from accelerate.commands.launch import main  # noqa: E402


if __name__ == "__main__":
    sys.argv[0] = "accelerate-launch"
    main()
