"""Имена очередей, операций и общие поля сообщений теплицы."""

from src.misc.config import SECURITY_MONITOR_QUEUE_NAME

UI = "ui"
SIMULATOR = "simulator"
SCENARIO_RUNNER = "scenario_runner"
CONTROLLER = "controller"
ARCHIVE = "archive"
MONITOR = SECURITY_MONITOR_QUEUE_NAME

SNAPSHOT_REQUEST = "snapshot_request"
STATE_SNAPSHOT = "state_snapshot"
DIAGNOSTIC = "diagnostic"
UNKNOWN_OPERATION = "unknown_operation"
SCENARIO_START = "scenario_start"
SCENARIO_STEP = "scenario_step"
SCENARIO_MANUAL_WATER = "scenario_manual_water"
WORKSPACE_START = "workspace_start"
SCENARIO_STATUS = "scenario_status"
WORLD_LOAD = "world_load"
WORLD_STEP = "world_step"
WORLD_DONE = "world_done"
ACTION_OBSERVED = "action_observed"
TRIAL_RESULT = "trial_result"

PROFILE_LIST = "profile_list"
PROFILE_ADD = "profile_add"
PROFILE_REMOVE = "profile_remove"
CYCLE_START = "cycle_start"
IRRIGATION_REQUEST = "irrigation_request"
PRODUCT_REPLY = "product_reply"
CARE_BEGIN = "care_begin"
CARE_SAMPLE = "care_sample"
CARE_PLAN = "care_plan"
CARE_RESULT = "care_result"
ARCHIVE_LIST = "archive_list"
ARCHIVE_PUT = "archive_put"
ARCHIVE_STORED = "archive_stored"
ARCHIVE_REPLY = "archive_reply"

SAFETY_GUARD = "safety_guard"
VALIDATE_REQUEST = "validate_request"
VALIDATE_REPLY = "validate_reply"

CONTROLLER_REQUESTS = (PROFILE_LIST, PROFILE_ADD, PROFILE_REMOVE, CYCLE_START, IRRIGATION_REQUEST)


def request_fields(data):
    """Перенести в ответ поля, по которым его связывают с запросом."""
    return {field: data[field] for field in ("session_id", "request_id", "tick")}


def request_key(data):
    """Ключ для повторов запроса в пределах одного сеанса."""
    return data["session_id"], data["request_id"]
