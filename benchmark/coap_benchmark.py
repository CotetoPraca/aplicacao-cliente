import asyncio
import time
from uuid import uuid4
from threading import Thread

from mensagem.mensagem import Mensagem
from protocolo.coap_server import CoapServer
from utils.custom_logger import CustomLogger
from utils.config_loader import ConfigLoader

from benchmark.message_loader import MessageLoader
from benchmark.benchmark_metrics import BenchmarkMetrics

class CoapBenchmark:
    def __init__(self, stop_event) -> None:
        self.stop_event = stop_event
        self.coap_server = CoapServer(self._on_message)
        
        self.loop = asyncio.new_event_loop()

        self.thread = Thread(target=self._run_loop, daemon=True)
        self.thread.start()

        self.coap_server.start_event.wait()

    def _run_loop(self):
        asyncio.set_event_loop(self.loop)
        self.task = self.loop.create_task(self.coap_server.start())

        try:
            self.loop.run_forever()
        finally:
            self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            self.loop.close()

    def _on_message(self, payload: str):
        try:
            msg = Mensagem.from_json_string(payload)
            msg.adicionar_ao_metadata("timestamp_client_received", int(time.time() * 1000))
            BenchmarkMetrics.record(msg)
        except Exception as e:
            CustomLogger.error(f"Erro ao processar benchmark: {e}")
    
    def run(self, file: str, total_messages: int, rate: int, seed: int, destination: str, mode: str):
        BenchmarkMetrics.mode = mode
        messages = MessageLoader.load(file)

        if not messages:
            CustomLogger.error("Messages file is empty.")
            raise ValueError()
        
        CustomLogger.info(f"Starting benchamark with {total_messages} messages at {rate} msg/s")

        interval_ns = 1_000_000_000 // rate
        next_sent_time = time.perf_counter_ns()

        BenchmarkMetrics.set_expected_count(total_messages)
        BenchmarkMetrics.set_start_time(int(time.time() * 1000))

        for i in range(total_messages):
            if self.stop_event.is_set():
                CustomLogger.info("Benchmark interrupted during send phase.")
                break

            while time.perf_counter_ns() < next_sent_time:
                if self.stop_event.is_set():
                    break

            if self.stop_event.is_set():
                break
            
            template = messages[i % len(messages)]

            acao = template.get_acao()
            origem = self.build_coap_uri("client")
            
            msg = Mensagem(
                acao=acao,
                origem=origem,
                destino=destination,
                conteudo=template.get_conteudo()
            )

            msg.adicionar_ao_metadata("service_seed", seed)
            msg.adicionar_ao_metadata("benchmark_id", str(uuid4()))
            msg.adicionar_ao_metadata("timestamp_client_sent", int(time.time() * 1000))

            BenchmarkMetrics.register_sent(msg, "COAP")

            asyncio.run_coroutine_threadsafe(CoapServer.post(msg), self.loop)

            next_sent_time += interval_ns
        
        CustomLogger.info("All messages sent. Waiting for responses...")

        while not BenchmarkMetrics.finished:
            if self.stop_event.is_set():
                CustomLogger.info("Benchmark interrupted during wait phase.")
                break
            time.sleep(1)
        
        CustomLogger.info("Benchmark finished or aborted.")
        self.shutdown()
    
    
    def shutdown(self):
        CustomLogger.info("Shutting down CoAP benchamrk...")

        self.stop_event.set()

        try:
            self.loop.call_soon_threadsafe(self.loop.stop)
        except Exception:
            pass

        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)
        
        CustomLogger.info("CoAP benchmark stopped.")


    def build_coap_uri(self, section: str, index=0):
        host = ConfigLoader.get(f"coap.{section}.host")
        port = ConfigLoader.get(f"coap.{section}.port")

        resources = ConfigLoader.get(f"coap.{section}.resources", [])

        if not resources:
            CustomLogger.error(f"Nenhum recurso configurado para coap.{section}.resources")
            raise ValueError()
        
        path = resources[index]
        return f"coap://{host}:{port}/{'/'.join(path)}"