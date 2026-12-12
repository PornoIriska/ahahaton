from .event_process import EventProcess
from .protocol import ARCHIVE, ARCHIVE_LIST, ARCHIVE_REPLY, ARCHIVE_STORED, UI, request_fields


class PassportArchive(EventProcess):
    """Хранит паспорта в памяти процесса до закрытия приложения."""

    def __init__(self, queues_dir, log_level, *, writer):
        super().__init__("[АРХИВ]", queues_dir, ARCHIVE, ARCHIVE, log_level)
        self.writer = writer

    def run(self):
        self.passports = {}
        super().run()

    def handle(self, event):
        """Выдать список паспортов или подтвердить сохранение одного паспорта на цикл."""
        data = event.parameters
        fields = request_fields(data)
        if event.operation == ARCHIVE_LIST:
            self.emit(UI, ARCHIVE_REPLY, {**fields, "passports": list(self.passports.values())})
        else:
            cycle_id = data["cycle_id"]
            # При повторной доставке архив подтверждает уже сохранённый паспорт.
            saved = self.passports.setdefault((fields["session_id"], cycle_id), data["passport"])
            self.emit(self.writer, ARCHIVE_STORED, {**fields, "cycle_id": cycle_id, "passport": saved})
