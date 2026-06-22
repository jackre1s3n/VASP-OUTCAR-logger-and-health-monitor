# VASP OUTCAR Health Monitor

A command line tool for monitoring very long VASP `OUTCAR` files.
It shows only the latest lines containing:
"RMS"
"sigma"

This is useful when `OUTCAR` becomes too large for repeated manual checks such as:
"grep RMS OUTCAR"
"grep sigma OUTCAR"

### What it does:
-Reads only the end of `OUTCAR` at startup
-Then follows newly appended content
-Prints the latest `RMS` and `sigma` lines
-Highlights changed lines in the terminal
-Writes compact snapshots to a separate log file
-Never modifies `OUTCAR`

### Files:
"outcar_health.py"   Main CLI monitor
"logger.py"          Terminal and file logging helper


### Usage:
Run once:
python outcar_health.py --outcar OUTCAR --once


Monitor continuously:
python outcar_health.py --outcar OUTCAR --interval 60


Use a custom log file:
python outcar_health.py --outcar OUTCAR --log outcar_health.log


Disable color output:
python outcar_health.py --outcar OUTCAR --no-color


### Example output
RMS:   ...
sigma: ...

If a line changes since the previous check, it is highlighted in the terminal.
The log file records compact timestamped snapshots, for example:

2026-05-14 12:30:00 | OK | RMS=... | sigma=... | changed=RMS:yes,sigma:no

### Notes:
This tool does NOT provide judgement regarding whether a calculation should be stopped, restarted, or continued.
It is only a lightweight helper for easier runtime inspection and later diagnosis.
