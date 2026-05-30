"""ARCP Python SDK example — Astronomical Transient Triage.

A miniature ZTF-style triage pipeline:

* ``runtime`` — hosts the ``transient.triage`` and ``transient.followup``
  agents. Triage runs a fast crossmatch + classification per alert; followup
  is delegated for high-confidence candidates and produces an observer's
  note plus thumbnails.
* ``alert_source`` — replays a bundled JSON corpus into the runtime as one
  ARCP job per alert.
* ``client`` — a Textual dashboard that subscribes to all ``transient.*``
  jobs and renders verdicts live.
"""

__version__ = "0.1.0"
