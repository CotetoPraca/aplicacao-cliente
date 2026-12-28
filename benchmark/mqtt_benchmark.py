import time
from uuid import uuid4

from mensagem.mensagem import Mensagem
from protocolo.mqtt_client import MqttClient
from utils.custom_logger import CustomLogger
from utils.config_loader import ConfigLoader

from benchmark.message_loader import MessageLoader
from benchmark.benchmark_metrics import BenchmarkMetrics

class MqttBenchmark:

    def __init__(self, stop_event) -> None:
        self.stop_event = stop_event
        
        self.client = MqttClient()
        self.client.registrar_message_callback(self._on_message)
        self.client.connect()


    def _on_message(self, payload: str):
        try:
            msg = Mensagem.from_json_string(payload)
            msg.adicionar_ao_metadata("timestamp_client_received", int(time.time() * 1000))
            BenchmarkMetrics.record(msg)
        except Exception as e:
            CustomLogger.error(f"Erro ao processar resposta: {e}")


    def run(self, file: str, total_messages: int, rate: int, seed: int, destination: str, mode: str):
        BenchmarkMetrics.mode = mode
        messages = MessageLoader.load(file)

        if not messages:
            CustomLogger.error("Messages file is empty.")
            raise ValueError()
        
        CustomLogger.info(f"Starting benchmark with {total_messages} messages at {rate} msg/s")

        BenchmarkMetrics.set_expected_count(total_messages)
        BenchmarkMetrics.set_start_time(int(time.time() * 1000))

        CustomLogger.info(f"Expected count set to: {BenchmarkMetrics.expected_count}")

        interval_ns = 1_000_000_000 // rate
        next_send_time = time.perf_counter_ns()

        for i in range(total_messages):
            if self.stop_event.is_set():
                CustomLogger.info("Benchmark interrupted during send phase.")
                break

            while time.perf_counter_ns() < next_send_time:
                if self.stop_event.is_set():
                    break
            
            if self.stop_event.is_set():
                break

            template = messages[i % len(messages)]

            acao = template.get_acao()
            origem = ConfigLoader.get("mqtt.client.topic")
            
            msg = Mensagem(
                acao=acao,
                origem=origem,
                destino=destination,
                conteudo=template.get_conteudo()
            )

            msg.adicionar_ao_metadata("service_seed", seed)
            msg.adicionar_ao_metadata("benchmark_id", str(uuid4()))
            msg.adicionar_ao_metadata("timestamp_client_sent", int(time.time() * 1000))

            BenchmarkMetrics.register_sent(msg, "MQTT")

            self.client.publish(msg, ConfigLoader.get("mqtt.s3b.topic"))

            next_send_time += interval_ns
        
        CustomLogger.info("All messages sent. Waiting for responses...")

        while not BenchmarkMetrics.finished:
            if self.stop_event.is_set():
                CustomLogger.info("Benchmark interrupted during wait phase.")
                break

            time.sleep(1)
        
        CustomLogger.info("Benchmark finished or aborted.")

        try:
            self.client.disconnect()
        except Exception:
            pass