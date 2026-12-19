"""Concurrency limits for the arcade's Node replay workers."""
from threading import BoundedSemaphore

RUNNERS = BoundedSemaphore(2)
SHOO_RUNNERS = BoundedSemaphore(1)  # Leave one worker slot available to Hawker Rush.
