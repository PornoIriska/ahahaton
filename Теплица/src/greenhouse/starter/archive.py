from ..common.archive import PassportArchive
from ..common.protocol import CONTROLLER


class StarterArchive(PassportArchive):
    def __init__(self, queues_dir, log_level):
        super().__init__(queues_dir, log_level, writer=CONTROLLER)
