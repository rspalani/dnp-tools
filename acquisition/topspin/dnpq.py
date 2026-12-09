# -*- coding: utf-8 -*-
"""
dnpq.py  -  the DNP run queue (TopSpin / Jython)

On TopSpin's command line:
    dnpq             show the run in progress and the queued runs; remove a run,
                     clear the queue, or resume a paused queue

A run is queued by starting it (fs, bu, decay, powdep, chirp2d) while another run
is in progress: its confirmation dialog then says "Queue". Queued runs start one
after the other, each when the one before has ended complete. A run that is aborted
or stops early pauses the queue; Resume starts the next queued run (now, if no run
is in progress). The code is in /opt/dnptools/dnp_core.py; its header describes the
queue.
"""
import sys

DNP_CORE = "/opt/dnptools/dnp_core.py"

if __name__ == "__main__":
    execfile(DNP_CORE)
    queue_settings(sys.argv[1:])
