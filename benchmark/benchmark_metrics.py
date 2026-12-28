import time
import threading
import statistics

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from utils.custom_logger import CustomLogger
from mensagem.mensagem import Mensagem

from benchmark.benchmark_record import BenchmarkRecord
from benchmark.benchmark_status import BenchmarkStatus
from benchmark.benchmark_csv_exporter import BenchmarkCsvExporter


class BenchmarkMetrics:
    TIMEOUT_MS = 30000 # 30 seconds

    scheduler = ThreadPoolExecutor(max_workers=1)
    timeout_task = None

    records: dict[str, BenchmarkRecord] = {}

    finished: bool = False
    expected_count: int = 0
    start_time: int = 0
    mode: str = "s3b"

    @classmethod
    def get_received_count(cls) -> int:
        return sum(1 for r in cls.records.values() if r.status == BenchmarkStatus.RECEIVED)
    
    @classmethod
    def get_lost_count(cls) -> int:
        return sum(1 for r in cls.records.values() if r.status == BenchmarkStatus.LOST)
    
    @classmethod
    def get_average_latency(cls):
        values = [r.end_to_end_latency_ms for r in cls.records.values() if r.end_to_end_latency_ms]
        return statistics.mean(values) if values else 0
    
    @classmethod
    def get_average_bus_time(cls):
        values = [r.s3b_total_ms for r in cls.records.values() if r.s3b_total_ms]
        return statistics.mean(values) if values else 0

    @classmethod
    def get_average_server_processing(cls):
        values = [r.server_processing_ms for r in cls.records.values() if r.server_processing_ms]
        return statistics.mean(values) if values else 0
    
    @classmethod
    def get_latency_std_dev(cls):
        values = [r.end_to_end_latency_ms for r in cls.records.values() if r.end_to_end_latency_ms]
        
        if len(values) < 2:
            return 0
        
        return statistics.stdev(values)
    
    @classmethod
    def get_peak_queue_size(cls):
        values = [r.peak_queue_size for r in cls.records.values() if r.peak_queue_size]
        return max(values, default=0)
    
    @classmethod
    def get_protocol_pair(cls):
        first = next(iter(cls.records.values()), None)
        return first.protocol_pair if first else "UNKNOWN"
    
    @classmethod
    def get_service_seed(cls):
        first = next(iter(cls.records.values()), None)
        return first.service_seed if first else 0

    @classmethod
    def set_expected_count(cls, count: int):
        cls.expected_count = count

    @classmethod
    def set_start_time(cls, timestamp: int):
        cls.start_time = timestamp

    @classmethod
    def register_sent(cls, msg: Mensagem, protocol: str):
        benchmark_id = msg.get_metadata().get("benchmark_id")
        service_seed = msg.get_metadata().get("service_seed")

        if benchmark_id is None or service_seed is None:
            return

        protocol_pair = cls.build_protocol_pair(protocol, msg.get_destino())

        cls.records[benchmark_id] = BenchmarkRecord(
            id=benchmark_id,
            protocol_pair=protocol_pair,
            service_seed=service_seed,
            acao=msg.get_acao(),
            origem=msg.get_origem(),
            destino=msg.get_destino(),

            end_to_end_latency_ms=None,
            server_processing_ms=None,
            s3b_ingress_ms=None,
            s3b_egress_ms=None,
            s3b_total_ms=None,

            peak_queue_size=None,

            client_sent=msg.get_metadata().get("timestamp_client_sent"),
            client_received=None,

            s3b_received_client=None,
            s3b_sent_server=None,
            s3b_received_server=None,
            s3b_sent_client=None,

            server_received=None,
            server_sent=None,

            status=BenchmarkStatus.SENT
        )
    
    @classmethod
    def start_timeout(cls, timeout_ms: int):
        if cls.finished:
            return
        
        if cls.timeout_task:
            cls.timeout_task.cancel()

        CustomLogger.debug(f"Scheduling timeout in {timeout_ms} ms")

        def timeout_callback():
            CustomLogger.debug("Timeout task fired")
            cls.force_finish()

        cls.timeout_task = threading.Timer(timeout_ms / 1000.0, timeout_callback)
        cls.timeout_task.start()
        
    
    @classmethod
    def record(cls, msg: Mensagem):
        if cls.timeout_task:
            cls.timeout_task.cancel()
        
        cls.start_timeout(cls.TIMEOUT_MS)

        try:
            metadata = msg.get_metadata()
            benchmark_id = str(metadata.get("benchmark_id"))
            service_seed = metadata.get("service_seed")

            original = cls.records.get(benchmark_id)
            if original is None or service_seed is None:
                return
            
            s3b_server_sent = metadata.get("timestamp_s3b_sent_server") or metadata.get("timestamp_s3b_sent_embedded")
            s3b_server_received = metadata.get("timestamp_s3b_received_server") or metadata.get("timestamp_s3b_received_embedded")

            end_to_end_latency = None
            server_processing = None
            s3b_ingress = None
            s3b_egress = None
            s3b_total = None

            if metadata.get("timestamp_client_sent") and metadata.get("timestamp_client_received"):
                end_to_end_latency = metadata["timestamp_client_received"] - metadata["timestamp_client_sent"]
            
            if metadata.get("timestamp_server_sent") and metadata.get("timestamp_server_received"):
                server_processing = metadata["timestamp_server_sent"] - metadata["timestamp_server_received"]

            if metadata.get("timestamp_s3b_received_client") and s3b_server_sent:
                s3b_ingress = s3b_server_sent - metadata["timestamp_s3b_received_client"]

            if s3b_server_received and metadata.get("timestamp_s3b_sent_client"):
                s3b_egress = metadata["timestamp_s3b_sent_client"] - s3b_server_received
            

            if s3b_ingress is not None and s3b_egress is not None:
                s3b_total = s3b_ingress + s3b_egress

            updated = BenchmarkRecord(
                id=original.id,
                protocol_pair=original.protocol_pair,
                service_seed=service_seed,
                acao=original.acao,
                origem=original.origem,
                destino=original.destino,

                end_to_end_latency_ms=end_to_end_latency,
                server_processing_ms=server_processing,
                s3b_ingress_ms=s3b_ingress,
                s3b_egress_ms=s3b_egress,
                s3b_total_ms=s3b_total,

                peak_queue_size=metadata.get("s3b_peak_queue_size"),

                client_sent=original.client_sent,
                client_received=metadata.get("timestamp_client_received"),

                s3b_received_client=metadata.get("timestamp_s3b_received_client"),
                s3b_sent_server=s3b_server_sent,
                s3b_received_server=s3b_server_received,
                s3b_sent_client=metadata.get("timestamp_s3b_sent_client"),

                server_received=metadata.get("timestamp_server_received"),
                server_sent=metadata.get("timestamp_server_sent"),

                status=BenchmarkStatus.RECEIVED
            )

            cls.records[benchmark_id] = updated

            if cls.get_received_count() >= cls.expected_count and not cls.finished:
                cls.finished = True
                cls.finish()

        except Exception as e:
            CustomLogger.error(f"Benchamrk record failed: {str(e)}")

    @classmethod
    def print_report(cls, sent_count: int, total_time_ms: int):
        protocol_pair = cls.get_protocol_pair()
        service_seed = cls.get_service_seed()
        
        received_count = cls.get_received_count()
        lost_count = cls.get_lost_count()

        receive_rate = 0 if sent_count == 0 else (received_count * 100 / sent_count)
        lost_rate = 0 if sent_count == 0 else (lost_count * 100 / sent_count)
        throughput = 0 if sent_count == 0 else (sent_count * 1000 / total_time_ms)

        average_latency = cls.get_average_latency()
        latency_std_dev = cls.get_latency_std_dev()
        average_bus_time = cls.get_average_bus_time()
        peak_queue_size = cls.get_peak_queue_size()
        
        BenchmarkCsvExporter.export_summary(
            file_name=BenchmarkCsvExporter.build_file_name(cls.records.values()),
            protocol_pair=protocol_pair,
            service_seed=service_seed,
            sent_count=sent_count,
            received_count=received_count,
            lost_count=lost_count,
            receive_rate=receive_rate,
            lost_rate=lost_rate,
            avg_latency=average_latency,
            latency_std=latency_std_dev,
            avg_bus=average_bus_time,
            peak_queue=peak_queue_size,
            elapsed_time_ms=total_time_ms,
            throughput=throughput,
            mode=cls.mode
        )

        report = f"""
=========== BENCHMARK REPORT ===========
Protocol: {protocol_pair}
Service Seed: {service_seed}
Messages sent: {sent_count}
Messages received: {received_count}
Messages lost: {lost_count}
Receive rate: {receive_rate:.2f}%
Lost rate: {lost_rate:.2f}%
Average latency: {average_latency:.2f} ms
Latency std dev: {latency_std_dev:.2f} ms
Average S3B processing: {average_bus_time:.2f} ms
S3B peak queue size: {peak_queue_size}
Elapsed time: {total_time_ms} ms
Throughput: {throughput:.2f} msg/s
========================================
"""
        CustomLogger.info(f"\n{report}")
        cls.reset()

    @classmethod
    def print_report_baseline(cls, sent_count: int, total_time_ms: int):
        protocol_pair = cls.get_protocol_pair()
        service_seed  = cls.get_service_seed()

        received_count = cls.get_received_count()
        lost_count     = cls.get_lost_count()

        receive_rate = 0 if sent_count == 0 else (received_count * 100 / sent_count)
        lost_rate    = 0 if sent_count == 0 else (lost_count     * 100 / sent_count)
        throughput   = 0 if sent_count == 0 else (sent_count     * 100 / total_time_ms)

        average_latency = cls.get_average_latency()
        latency_std_dev = cls.get_latency_std_dev()
        server_processing = cls.get_average_server_processing()

        BenchmarkCsvExporter.export_summary_baseline(
            file_name=BenchmarkCsvExporter.build_file_name(cls.records.values()),
            protocol_pair=protocol_pair,
            service_seed=service_seed,
            sent_count=sent_count,
            received_count=received_count,
            lost_count=lost_count,
            receive_rate=receive_rate,
            lost_rate=lost_rate,
            avg_latency=average_latency,
            latency_std=latency_std_dev,
            avg_server_processing=server_processing,
            elapsed_time_ms=total_time_ms,
            throughput=throughput
        )

        report = f"""
=========== BASELINE REPORT ===========
Protocol: {protocol_pair}
Service Seed: {service_seed}
Messages sent: {sent_count}
Messages received: {received_count}
Messages lost: {lost_count}
Receive rate: {receive_rate:.2f}%
Lost rate: {lost_rate:.2f}%
Average latency: {average_latency:.2f} ms
Latency std dev: {latency_std_dev:.2f} ms
Average server processing: {server_processing:.2f} ms
Elapsed time: {total_time_ms} ms
Throughput: {throughput:.2f} msg/s
========================================
"""
        CustomLogger.info(f"\n{report}")
        cls.reset()

        
    @classmethod
    def finish(cls):
        if cls.timeout_task:
            cls.timeout_task.cancel()
            cls.timeout_task = None
        
        for k, record in list(cls.records.items()):
            if record.status != BenchmarkStatus.RECEIVED:
                cls.records[k] = BenchmarkRecord(
                    id=record.id,
                    protocol_pair=record.protocol_pair,
                    service_seed=record.service_seed,
                    acao=record.acao,
                    origem=record.origem,
                    destino=record.destino,
                    end_to_end_latency_ms=record.end_to_end_latency_ms,
                    server_processing_ms=record.server_processing_ms,
                    s3b_ingress_ms=record.s3b_ingress_ms,
                    s3b_egress_ms=record.s3b_egress_ms,
                    s3b_total_ms=record.s3b_total_ms,
                    peak_queue_size=record.peak_queue_size,
                    client_sent=record.client_sent,
                    client_received=record.client_received,
                    s3b_received_client=record.s3b_received_client,
                    s3b_sent_server=record.s3b_sent_server,
                    s3b_received_server=record.s3b_received_server,
                    s3b_sent_client=record.s3b_sent_client,
                    server_received=record.server_received,
                    server_sent=record.server_sent,
                    status=BenchmarkStatus.LOST
                )

        try:
            if cls.mode == "baseline":
                file_name = BenchmarkCsvExporter.export_baseline(cls.records.values(), cls.expected_count)
            else:
                file_name = BenchmarkCsvExporter.export(cls.records.values(), cls.expected_count, cls.mode)

            CustomLogger.info(f"CSV report saved: {file_name}")
        
        except Exception as e:
            CustomLogger.error(f"Failed to export benchmark CSV: {str(e)}")

        total_time = int(time.time() * 1000) - cls.start_time

        if cls.mode == "baseline":
            cls.print_report_baseline(cls.expected_count, total_time)
        else:
            cls.print_report(cls.expected_count, total_time)
    
    @classmethod
    def build_protocol_pair(cls, protocol: str, destination: str) -> str:
        return f"{protocol}_{cls.get_destination_protocol(destination)}"

    @classmethod
    def get_destination_protocol(cls, dest: str) -> str:
        if not dest:
            return "UNKNOWN"
        
        dest = dest.lower()

        if "/coap/" in dest:
            return "COAP"
        
        if "topico/" in dest:
            return "MQTT"
        
        return "UNKNOWN"


    @classmethod
    def force_finish(cls):
        if not cls.records:
            return
        
        if not cls.finished:
            cls.finished = True
            CustomLogger.warning("No response in the last 10 seconds.")
            cls.finish()

    @classmethod
    def reset(cls):
        cls.records.clear()

        cls.finished = False
        cls.expected_count = 0
        cls.start_time = 0

        if cls.timeout_task:
            cls.timeout_task.cancel()
            cls.timeout_task = None