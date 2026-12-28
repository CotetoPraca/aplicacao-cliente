from enum import Enum

class BenchmarkStatus(Enum):
    SENT = "SENT"
    RECEIVED = "RECEIVED"
    LOST = "LOST"