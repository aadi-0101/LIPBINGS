import json
import logging


class JsonFormatter(logging.Formatter):
    """One JSON object per line, so the host's log search can filter it."""

    def format(self, record):
        data = {"time": self.formatTime(record), "level": record.levelname,
                "logger": record.name, "message": record.getMessage()}
        if record.exc_info:
            data["error"] = self.formatException(record.exc_info)
        return json.dumps(data)
