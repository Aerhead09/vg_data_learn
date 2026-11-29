"""
Cardfight!! Vanguard Simulation Runners Package
===============================================
Exports:
- `run_matchup`: Head-to-head Monte Carlo simulation engine.
- `init_empty_telemetry`, `merge_telemetries`: Telemetry management.
- `create_matchup_workbook`: Individual matchup Excel report builder.
- `create_master_report`: Multi-matchup tournament matrix Excel report builder.
"""

from runners.match_runner import (
    run_matchup,
    init_empty_telemetry,
    merge_telemetries,
    calculate_margin_of_error,
)
from runners.excel_reporter import (
    create_matchup_workbook,
    create_master_report,
)

__all__ = [
    "run_matchup",
    "init_empty_telemetry",
    "merge_telemetries",
    "calculate_margin_of_error",
    "create_matchup_workbook",
    "create_master_report",
]
