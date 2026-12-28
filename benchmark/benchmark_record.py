from dataclasses import dataclass

from benchmark.benchmark_status import BenchmarkStatus

@dataclass
class BenchmarkRecord:
    id: str
    protocol_pair: str
    service_seed: int
    acao: str
    origem: str
    destino: str

    end_to_end_latency_ms: int | None
    server_processing_ms: int | None
    s3b_ingress_ms: int | None
    s3b_egress_ms: int | None
    s3b_total_ms: int | None

    peak_queue_size: int | None

    client_sent: int | None
    client_received: int | None

    s3b_received_client: int | None
    s3b_sent_server: int | None
    s3b_received_server: int | None
    s3b_sent_client: int | None

    server_received: int | None
    server_sent: int | None

    status: BenchmarkStatus = BenchmarkStatus.SENT