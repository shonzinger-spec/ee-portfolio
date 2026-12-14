"""feeder33: PyPSA study of the published IEEE 33-bus radial feeder (Prompt 11).

Simulated, open source planning study on published benchmark data - not a
real grid, no hardware, no compliance claim.  PyPSA 1.4.0 with the HiGHS
solver; the OPF is the linear transport model (see build.py / opf.py for
exactly which constraints are and are not enforced).
"""

from __future__ import annotations

import logging

import pypsa

__version__ = "1.0.0"

# PyPSA 1.4 + pandas 3.x: keep the current (legacy) string dtype behavior
# explicitly so network construction does not emit a pandas-3 FutureWarning;
# behavior is unchanged, the option only pins it.
try:                                    # pragma: no cover - trivial option set
    pypsa.options.api.legacy_string_dtype = True
except AttributeError:                  # pragma: no cover - future pypsa versions
    pass

# Quieten pypsa/linopy INFO-WARNING chatter (the recurring messages are the
# informational cyclic-SOC note, which this package avoids by construction,
# and linopy's solver summary).  Errors still propagate as exceptions.
logging.getLogger("pypsa").setLevel(logging.ERROR)
logging.getLogger("linopy").setLevel(logging.ERROR)
