from pathlib import Path
from typing import Iterable
from datetime import datetime
import csv

from benchmark.benchmark_record import BenchmarkRecord

class BenchmarkCsvExporter:

    @classmethod
    def get_base_dir(cls, subdir: str, mode: str = "s3b") -> Path:
        base_dir = Path(f"benchmark/results/{mode}/{subdir}")
        base_dir.mkdir(parents=True, exist_ok=True)
        return base_dir    

    @staticmethod
    def build_file_name(records: Iterable[BenchmarkRecord]) -> str:
        first = next(iter(records), None)
        if not first or not first.client_sent:
            return f"benchmark_empty_{datetime.now().strftime("%Y%m%d_%H%M%S")}"
        
        start_ts = datetime.fromtimestamp(first.client_sent / 1000).strftime("%Y%m%d_%H%M%S")

        return f"benchmark_{start_ts}_{first.protocol_pair}.csv"

    @staticmethod
    def export(records: Iterable[BenchmarkRecord], n_msg_sent: int, mode: str = "s3b") -> str:
        records = list(records)
        file_name = BenchmarkCsvExporter.build_file_name(records)
        first_record = next(iter(records), None)
        if first_record:
            protocol_pair = first_record.protocol_pair
        else:
            protocol_pair = "UNKNOWN"
            
        path = BenchmarkCsvExporter.get_base_dir(f"raw/{protocol_pair}_{n_msg_sent}", mode) / file_name

        header = [
            "id",
            "protocol_pair",
            "status",
            "acao",
            "origem",
            "destino",

            "end_to_end_latency_ms",
            "server_processing_ms",
            "s3b_ingress_ms",
            "s3b_egress_ms",
            "s3b_total_ms",
            
            "peak_queue_size",
            
            "client_sent",
            "s3b_received_client",
            "s3b_sent_server",
            "server_received",
            "server_sent",
            "s3b_received_server",
            "s3b_sent_client",
            "client_received",
        ]

        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(
                f,
                quoting=csv.QUOTE_MINIMAL,
                quotechar='"',
                doublequote=True
            )

            writer.writerow(header)
            
            for r in records:
                writer.writerow([
                    r.id,
                    r.protocol_pair,
                    r.status.name if r.status else "",
                    r.acao,
                    r.origem,
                    r.destino,
                    r.end_to_end_latency_ms,
                    r.server_processing_ms,
                    r.s3b_ingress_ms,
                    r.s3b_egress_ms,
                    r.s3b_total_ms,
                    r.peak_queue_size,
                    r.client_sent,
                    r.s3b_received_client,
                    r.s3b_sent_server,
                    r.server_received,
                    r.server_sent,
                    r.s3b_received_server,
                    r.s3b_sent_client,
                    r.client_received,
                ])
        
        return file_name

    @staticmethod
    def export_summary(
        file_name: str,
        protocol_pair: str,
        service_seed: int,
        sent_count: int,
        received_count: int,
        lost_count: int,
        receive_rate: float,
        lost_rate: float,
        avg_latency: float,
        latency_std: float,
        avg_bus: float,
        peak_queue: int,
        elapsed_time_ms: int,
        throughput: float,
        mode: str = "s3b"
    ) -> None:
        
        path = BenchmarkCsvExporter.get_base_dir(f"summary", mode) / f"benchmark_{protocol_pair}_{sent_count}_summary.csv"

        header = [
            "file_name",
            "protocol_pair",
            "service_seed",
            "sent_count",
            "received_count",
            "lost_count",
            "receive_rate",
            "lost_rate",
            "avg_latency_ms",
            "latency_std_ms",
            "avg_s3b_processing_ms",
            "peak_queue_size",
            "elapsed_time_ms",
            "throughput_msg_s"
        ]

        file_exists = path.exists() and path.stat().st_size > 0

        with path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)

            if not file_exists:
                writer.writerow(header)

            writer.writerow([
                Path(file_name).stem,
                protocol_pair,
                service_seed,
                sent_count,
                received_count,
                lost_count,
                f"{receive_rate:.2f}",
                f"{lost_rate:.2f}",
                f"{avg_latency:.2f}",
                f"{latency_std:.2f}",
                f"{avg_bus:.2f}",
                peak_queue,
                elapsed_time_ms,
                f"{throughput:.2f}",
            ])

    @staticmethod
    def export_baseline(records: Iterable[BenchmarkRecord], n_msg_sent: int) -> str:
        records = list(records)
        file_name = BenchmarkCsvExporter.build_file_name(records)
        first_record = next(iter(records), None)
        protocol_pair = first_record.protocol_pair if first_record else "UNKNOWN"

        path = BenchmarkCsvExporter.get_base_dir(f"raw/{protocol_pair}_{n_msg_sent}", "baseline") / file_name

        header = [
            "id",
            "protocol_pair",
            "status",
            "acao",
            "origem",
            "destino",

            "end_to_end_latency_ms",
            "server_processing_ms",

            "client_sent",
            "server_received",
            "server_sent",
            "client_received",
        ]

        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, quoting=csv.QUOTE_MINIMAL, quotechar='"', doublequote=True)
            writer.writerow(header)

            for r in records:
                writer.writerow([
                    r.id,
                    r.protocol_pair,
                    r.status.name if r.status else "",
                    r.acao,
                    r.origem,
                    r.destino,
                    r.end_to_end_latency_ms,
                    r.server_processing_ms,
                    r.client_sent,
                    r.server_received,
                    r.server_sent,
                    r.client_received,
                ])

        return file_name


    @staticmethod
    def export_summary_baseline(
        file_name: str,
        protocol_pair: str,
        service_seed: int,
        sent_count: int,
        received_count: int,
        lost_count: int,
        receive_rate: float,
        lost_rate: float,
        avg_latency: float,
        latency_std: float,
        avg_server_processing: float,
        elapsed_time_ms: int,
        throughput: float
    ) -> None:
        path = BenchmarkCsvExporter.get_base_dir("summary", "baseline") / f"benchmark_{protocol_pair}_{sent_count}_summary.csv"

        header = [
            "file_name",
            "protocol_pair",
            "service_seed",
            "sent_count",
            "received_count",
            "lost_count",
            "receive_rate",
            "lost_rate",
            "avg_latency_ms",
            "latency_std_ms",
            "avg_server_processing_ms",
            "elapsed_time_ms",
            "throughput_msg_s",
        ]

        file_exists = path.exists() and path.stat().st_size > 0

        with path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)

            if not file_exists:
                writer.writerow(header)

            writer.writerow([
                Path(file_name).stem,
                protocol_pair,
                service_seed,
                sent_count,
                received_count,
                lost_count,
                f"{receive_rate:.2f}",
                f"{lost_rate:.2f}",
                f"{avg_latency:.2f}",
                f"{latency_std:.2f}",
                f"{avg_server_processing:.2f}",
                elapsed_time_ms,
                f"{throughput:.2f}",
            ])
