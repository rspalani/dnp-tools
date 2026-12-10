# -*- coding: utf-8 -*-
"""
onoff.py  -  DNP on/off loop: one ON and one OFF record per cycle, a cycle every few
minutes, with a live plot of the enhancement against the bearing or drive temperature,
the spin rate, or the time (TopSpin / Jython)

On TopSpin's command line:
    onoff nox           run /opt/nmrdata/dnp_settings/onoff_nox.py
    onoff onoff_nox     the same
    onoff               choose the settings file from a list
New settings files are made by copying onoff_template.py in /opt/nmrdata/dnp_settings.
The code is in /opt/dnptools/dnp_core.py, shared with fs.py, bu.py, decay.py, powdep.py
and chirp2d.py; its header describes the run, the timing, and the files written. The
temperatures and spin rates come from the logs of the DNP monitor (dnp_monitor.py),
read by the viewer.
"""
import sys

DNP_CORE = "/opt/dnptools/dnp_core.py"

if __name__ == "__main__":
    execfile(DNP_CORE)
    run_onoff_settings(sys.argv[1:])
