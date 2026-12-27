"""Failures that are not the model's fault."""


class Stop(Exception):
    """The model server cannot be reached or will not serve us right now: a
    rate limit that will not clear soon, a rejected key, a dead connection.

    The runner stops on it instead of recording the run, because an outage is
    not a failed task: counting it as one would quietly lower whichever
    condition happened to be running when the quota ran out. Finished runs are
    kept, and running the same command again resumes."""
