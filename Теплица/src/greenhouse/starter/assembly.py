from src.system.security_policy_type import SecurityPolicy

from ..common.protocol import (
    ARCHIVE, ARCHIVE_LIST, ARCHIVE_PUT, ARCHIVE_REPLY, ARCHIVE_STORED, CARE_BEGIN, CARE_PLAN,
    CARE_RESULT, CARE_SAMPLE, CONTROLLER, CONTROLLER_REQUESTS, PRODUCT_REPLY, SIMULATOR, UI,
    SAFETY_GUARD, VALIDATE_REQUEST, VALIDATE_REPLY,
)
from .safety_guard import SafetyGuard
from .archive import StarterArchive
from .controller import StarterController


def build_starter(queues, log_level):
    """Создать ранний контроллер и архив, перечислив разрешённые связи между процессами."""
    components = [StarterController(queues, log_level), StarterArchive(queues, log_level), SafetyGuard(queues, log_level)]
    policies = [SecurityPolicy(UI, CONTROLLER, operation) for operation in CONTROLLER_REQUESTS]
    policies.extend([
        SecurityPolicy(CONTROLLER, UI, PRODUCT_REPLY),
        SecurityPolicy(CONTROLLER, SIMULATOR, CARE_BEGIN),
        SecurityPolicy(SIMULATOR, CONTROLLER, CARE_SAMPLE),
        SecurityPolicy(CONTROLLER, SIMULATOR, CARE_PLAN),
        SecurityPolicy(SIMULATOR, CONTROLLER, CARE_RESULT),
        SecurityPolicy(CONTROLLER, ARCHIVE, ARCHIVE_PUT),
        SecurityPolicy(ARCHIVE, CONTROLLER, ARCHIVE_STORED),
        SecurityPolicy(UI, ARCHIVE, ARCHIVE_LIST),
        SecurityPolicy(ARCHIVE, UI, ARCHIVE_REPLY),
        SecurityPolicy(CONTROLLER, SAFETY_GUARD, VALIDATE_REQUEST),
        SecurityPolicy(SAFETY_GUARD, CONTROLLER, VALIDATE_REPLY),
    ])
    return components, policies
