from app.schemas.commands import CommandCreate
from app.services.command_service import CommandService
from app.services.mission_logger import MissionLogger


def test_critical_command_requires_confirmation_word():
    service = CommandService(MissionLogger())
    command = service.issue(CommandCreate(command_type="CUTTER_ACTIVATE"))
    assert command.status == "REJECTED"


def test_critical_command_accepts_valid_confirmation_word():
    service = CommandService(MissionLogger())
    command = service.issue(CommandCreate(command_type="CUTTER_ACTIVATE", confirmation_token="CORTAR"))
    assert command.status == "ACCEPTED"
