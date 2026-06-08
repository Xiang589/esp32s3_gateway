from __future__ import annotations

from motor_studio.protocol.motor_protocol import CommandType

FAULT_ALLOWED_COMMANDS = frozenset(
    {
        CommandType.PING,
        CommandType.GET_STATUS,
        CommandType.STOP,
        CommandType.ESTOP,
        CommandType.CLEAR_FAULT,
    }
)


def is_allowed_when_fault_latched(command: CommandType) -> bool:
    return command in FAULT_ALLOWED_COMMANDS
