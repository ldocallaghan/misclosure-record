"""Adapt the pinned PowerMCP cases to MCP 2.4's direct dictionary results.

Run in the track's fresh checkout before installing misclosure. The reference
programmes, inputs and comparisons stay as specified in the case files.
"""

import re
import sys
from pathlib import Path


def adapt_selectors(source: str) -> str:
    # Only output selectors and the saved network paths used by PyPSA
    # refer to the former wrapper. Preserve the reference paths and input values.
    cases, count = re.subn(r"""((?:output|absent):\s*['"]?)result\.""", r"\1", source)
    if not count:
        raise ValueError("expected wrapped PowerMCP selectors in the pinned cases")
    return re.sub(r"\$\{(pf_net|opt_net)\.result\.network_file\}", r"${\1.network_file}", cases)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.write_text(adapt_selectors(path.read_text(encoding="utf-8")), encoding="utf-8")
