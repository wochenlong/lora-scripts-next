"""Convert completed optimizer updates to a loader position."""


def resume_position(completed, batches, accumulation):
    updates = (batches + accumulation - 1) // accumulation
    epoch, within = divmod(completed, updates)
    return epoch, within * accumulation
