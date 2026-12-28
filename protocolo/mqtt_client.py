import time
import queue
import threading
from typing import Callable

import paho.mqtt.client as mqtt

from mensagem.mensagem import Mensagem
from utils.custom_logger import CustomLogger
from utils.config_loader import ConfigLoader


class MqttClient:
    def __init__(self):
        """Carrega as configurações para o cliente MQTT"""
        self._broker_host = ConfigLoader.get("mqtt.broker.host")
        self._broker_port = ConfigLoader.get("mqtt.broker.port")
        self._topico_barramento = ConfigLoader.get("mqtt.s3b.topic")
        self._client_id = ConfigLoader.get("mqtt.client.id")
        self._client_default_topic = ConfigLoader.get("mqtt.client.topic")

        # Inicializa o cliente MQTT
        self.client = mqtt.Client(client_id=self._client_id, clean_session=True)

        # Configura as funções de callback
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message

        # Lista de callbacks de mensagem registrados
        self.message_callbacks = []

        # Fila interna
        self._queue = queue.Queue(maxsize=10000)  # aumentar para o volume de mensagens
        self._worker = None
        self._lock = threading.Lock()
        self._running = False

    def _ensure_worker(self):
        with self._lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._process_queue, daemon=True)
                self._worker.start()

    def on_connect(self, _client, _userdata, _flags, rc):
        """Informa o status de conexão com o broker MQTT."""
        if rc == 0:
            CustomLogger.info(f"Conectando ao broker {self._broker_host} na porta {self._broker_port}.")
        else:
            CustomLogger.error(f"Falha ao conectar. Código de erro: {rc}")

    def on_message(self, _client, _userdata, msg):
        """Define a lógica de callback para quando receber uma mensagem."""
        payload = msg.payload.decode()
        CustomLogger.info(f"Mensagem recebida no tópico '{msg.topic}': {payload}")
        try:
            self._queue.put_nowait((msg.topic, payload))
        except queue.Full:
            CustomLogger.warning(f"Fila cheia ({self._queue.qsize()}), mensagem descartada.")
    
    def _process_queue(self):
        while self._running:
            try:
                task = self._queue.get(timeout=1)
                if task is None:
                    break
                topic, payload = task
                CustomLogger.info(f"Mensagem processada do tópico '{topic}': {payload}")
                for callback in self.message_callbacks:
                    callback(payload)
            except queue.Empty:
                continue
            except Exception as e:
                CustomLogger.error(f"Erro processando mensagem: {e}")

    def registrar_message_callback(self, callback: Callable[[str], None]):
        """Registra um novo callback para mensagens recebidas."""
        self.message_callbacks.append(callback)

    def connect(self):
        """Conecta o cliente MQTT ao broker e inicia o loop da aplicação MQTT."""
        self.client.max_inflight_messages_set(500)
        self.client.max_queued_messages_set(10000)
        self.client.connect(self._broker_host, self._broker_port)
        self._running = True
        self._worker = threading.Thread(target=self._process_queue, daemon=True)
        self._worker.start()
        self.client.loop_start()
        self.subscribe(self._client_default_topic)
        self.publish(Mensagem("CADASTRAR_ENDPOINT", "topico/cliente", "", {}))
        CustomLogger.info("Cliente MQTT iniciado e aguardando por mensagens.")

    def disconnect(self):
        """Interrompe o loop da aplicação e encerra a conexão com o broker."""
        self._running = False
        self._queue.put(None)  # sinaliza encerramento
        if self._worker:
            self._worker.join(timeout=5)
        self.client.loop_stop()
        self.client.disconnect()
        CustomLogger.info("Cliente MQTT parado e desconectado.")

    def publish(self, message:Mensagem, topico=None):
        """Publica uma mensagem no tópico do barramento por padrão."""
        if topico is None:
            topico = self._topico_barramento

        if "timestamp_client_sent" not in message.get_metadata():
            message.adicionar_ao_metadata("timestamp_client_sent", int(time.time() * 1000))

        message_string = message.to_json_string()
        result = self.client.publish(topico, message_string, qos=1)

        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            CustomLogger.error(f"Falha ao publicar mensagem MQTT no tópico {topico}: {result.rc}")
        else:
            CustomLogger.info(f"Mensagem publicada no tópico {topico}: {message_string}")

    def subscribe(self, topic):
        """Se inscreve no tópico especificado do broker MQTT."""
        self.client.subscribe(topic)
        CustomLogger.info(f"Inscrito no tópico '{topic}'")