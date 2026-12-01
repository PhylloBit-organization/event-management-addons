import logging
import os

from . import models
from . import wizards

_logger = logging.getLogger(__name__)

FREEZE_ENV_VAR = "PAYROLL_TIMESHEET_FREEZE_ON_INSTALL"


def post_init_hook(env):
    """Optionally freeze the pay rate of lines from already approved sheets.

    Disabled by default: set the environment variable
    ``PAYROLL_TIMESHEET_FREEZE_ON_INSTALL=1`` before installing the module to
    enable it. Otherwise, use the "Recompute pay rate" action afterwards.
    """
    if os.environ.get(FREEZE_ENV_VAR, "").strip().lower() not in ("1", "true", "yes"):
        _logger.info(
            "payroll_timesheet: %s not set, approved timesheet lines are not "
            "frozen on install.",
            FREEZE_ENV_VAR,
        )
        return
    lines = env["account.analytic.line"].search(
        [
            ("project_id", "!=", False),
            ("employee_id", "!=", False),
            ("sheet_id.state", "=", "done"),
            ("pts_payslip_id", "=", False),
        ]
    )
    _logger.info("payroll_timesheet: freezing pay rate of %s lines.", len(lines))
    lines._pts_freeze_pay_rate()
