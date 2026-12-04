"""Evidence-quality confidence for decision support.

This module deliberately does not estimate the probability that a document is
genuine.  That would require calibration on authorised, representative data.
Instead it reports how much reliable evidence the current screening run
produced, and keeps possible tampering separate from evidence quality.
"""
