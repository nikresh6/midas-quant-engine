"""Local API preview using the real cache. No scheduled jobs, no broker writes.

Run only on 127.0.0.1. The real overview endpoint fails closed without broker
credentials and reads actual persisted local research. No mock success data.
"""
import os
os.environ.setdefault('MIDAS_ENV','development')
os.environ.setdefault('MIDAS_API_TOKEN','local-preview-only')
from midas.api import app
