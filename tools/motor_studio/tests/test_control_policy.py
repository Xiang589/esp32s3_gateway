from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.control_policy import is_allowed_when_fault_latched
from motor_studio.protocol.motor_protocol import CommandType


def test_fault_latched_allows_only_diagnostic_and_safe_commands():
    allowed = {
        CommandType.PING,
        CommandType.GET_STATUS,
        CommandType.STOP,
        CommandType.ESTOP,
        CommandType.CLEAR_FAULT,
    }
    motion = {
        CommandType.START,
        CommandType.SET_MODE,
        CommandType.SET_DUTY,
        CommandType.SET_TARGET_RPM,
        CommandType.SET_TARGET_POSITION,
        CommandType.SET_FOC_VOLTAGE,
    }

    for command in allowed:
        assert is_allowed_when_fault_latched(command)
    for command in motion:
        assert not is_allowed_when_fault_latched(command)
