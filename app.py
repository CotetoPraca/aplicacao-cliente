import asyncio
import sys
import signal
from threading import Thread, Event

from mensagem.mensagem import Mensagem
from utils.custom_logger import CustomLogger
from gui.menu_principal import MenuPrincipal

from gui.menu_coap import MenuCoap
from protocolo.coap_server import CoapServer
from benchmark.coap_benchmark import CoapBenchmark

from gui.menu_mqtt import MenuMqtt
from protocolo.mqtt_client import MqttClient
from benchmark.mqtt_benchmark import MqttBenchmark

try:
    import customtkinter as ctk
except ImportError:
    raise RuntimeError(
        "This application requires 'customtkinter' package. "
        "Install it with: pip install customtkinter"
    )

class App:
    def __init__(self, parent: ctk.CTk):
        """
        Configura a interface da aplicação e a inicializa no menu principal

        :param parent: A janela em que a interface será configurada
        """
        # Configurações da janela
        self.master = parent
        self.master.title("Aplicação Cliente")
        self.master.geometry("300x600")
        self.master.protocol("WM_DELETE_WINDOW", self.on_close)

        # Inicializa os frames dos menus
        menu_principal = MenuPrincipal(parent=self.master, switch_frame=self.mudar_frame)
        menu_coap = MenuCoap(parent=self.master, switch_frame=self.mudar_frame, send_message=self._send_coap_message)
        menu_mqtt = MenuMqtt(parent=self.master, switch_frame=self.mudar_frame, send_message=self._send_mqtt_message)

        # Oculta todos os frames inicialmente
        menu_principal.pack_forget()
        menu_coap.pack_forget()
        menu_mqtt.pack_forget()

        self.frames = {
            "menu-principal": menu_principal,
            "menu-mqtt": menu_mqtt,
            "menu-coap": menu_coap
        }

        # Configurações para o servidor Coap
        self.coap_thread = None
        self.coap_loop = None
        self.stop_thread_event = Event()

        self.coap_server = CoapServer(menu_coap.update_text_box)
        self._start_coap_server()

        # Configurações para o servidor MQTT
        self.mqtt_client = MqttClient()
        self.mqtt_client.registrar_message_callback(menu_mqtt.update_text_box)
        self.mqtt_client.connect()

        self.frame_atual = None
        self.mudar_frame("menu-principal")

    def mudar_frame(self, frame_id: str) -> None:
        """
        Função auxiliar para alternar entre os menus da interface.

        :param frame_id: O ID do frame a ser mostrado.
        """
        if self.frame_atual is not None:
            self.frame_atual.pack_forget()

        # Atualiza o título e o tamanho da janela conforme o frame
        match frame_id:
            case "menu-principal":
                self.master.title("Aplicação Cliente - Menu")
                self.master.geometry("320x100")
            case "menu-coap":
                self.master.title("Aplicação Cliente - CoAP")
                self.master.geometry("400x700")
            case "menu-mqtt":
                self.master.title("Aplicação Cliente - MQTT")
                self.master.geometry("400x700")

        self.frame_atual = self.frames[frame_id]
        self.frame_atual.pack(expand=True, fill="both")

    def _send_mqtt_message(self, msg: Mensagem) -> None:
        """
        Aciona o envio da mensagem via protocolo MQTT ao barramento.

        :param msg: A mensagem a ser enviada.
        """
        self.mqtt_client.publish(msg, "topico/barramento")

    def _send_coap_message(self, msg: Mensagem) -> None:
        """
        Aciona o envio da mensagem via protocolo CoAP ao barramento.

        :param msg: A mensagem a ser enviada.
        """
        try:
            CustomLogger.info(f"Enviando mensagem: {msg.to_json_string()}")
            future_loop = self.coap_server.get_running_future_loop
            if msg and self.coap_thread and self.coap_thread.is_alive() and future_loop:
                asyncio.run_coroutine_threadsafe(self.coap_server.post(msg), future_loop)
        except Exception as e:
            CustomLogger.error(f"Erro ao enviar mensagem: {e}")

    def _start_coap_server(self) -> None:
        """Inicializa o servidor CoAP para receber mensagens via CoAP do barramento"""
        # Verifica se já existe uma thread do servidor em execução
        if not self.coap_thread or not self.coap_thread.is_alive():
            CustomLogger.info("Iniciando uma nova thread do servidor COAP...")
            self.coap_thread = Thread(target=self._run_coap_server, daemon=True)
            self.coap_thread.start()
            self.coap_server.start_event.wait()
        else:
            CustomLogger.info("A thread do servidor COAP já está em execução.")

    def _run_coap_server(self):
        """Auxiliar para iniciar o servidor CoAP de forma paralela à aplicação"""
        self.coap_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.coap_loop)
        self.coap_loop.run_until_complete(self.coap_server.start())
        self.coap_loop.run_forever()

    def _stop_coap_server(self):
        """Interrompe o servidor CoAP"""
        if self.coap_loop:
            future = asyncio.run_coroutine_threadsafe(self.coap_server.stop(), self.coap_loop)
            future.result()

            # Interrompe o loop do asyncio e aguarda tarefas pendentes
            self.coap_loop.call_soon_threadsafe(self.coap_loop.stop)

            # Aguarda a finalização das tarefas pendentes
            for task in asyncio.all_tasks(self.coap_loop):
                task.cancel()

            check_for_infinite_loop = 0
            if isinstance(self.coap_thread, Thread):
                while self.coap_thread.is_alive():
                    CustomLogger.warning(f"Aguardando Thread do servidor encerrar... ({check_for_infinite_loop+1}/5)")
                    self.coap_thread.join(timeout=3)
                    check_for_infinite_loop += 1
                    if check_for_infinite_loop > 4:
                        CustomLogger.critical("Possível loop infinito detectado. Tentando forçar encerramento...")
                        self.master.destroy()
                        sys.exit(-1)

            CustomLogger.info("Thread do servidor encerrada.")
            self.coap_loop = None # Limpa a referência para evitar o uso indevido

    def on_close(self):
        """Configura a janela para encerrar a aplicação ao fechar a interface"""
        CustomLogger.info("Encerrando a aplicação...")

        try:
            stop_event.set()

            # Desconecta o cliente MQTT
            if hasattr(self, "mqtt_client") and self.mqtt_client:
                self.mqtt_client.disconnect()
            
            # Desconecta o servidor CoAP
            self._stop_coap_server()
            if self.coap_thread and self.coap_thread.is_alive():
                self.coap_thread.join(timeout=3)
        
        except Exception as e:
            CustomLogger.error(f"Erro no shutdown: {e}")
        
        finally:
            # Encerra a interface do TKinter
            self.master.destroy()

        CustomLogger.info("Aplicação encerrada.")


stop_event = Event()

def handle_shutdown(signum, frame):
    stop_event.set()

def iniciar_gui():
    global app_instance

    root = ctk.CTk()
    app_instance = App(root)
    root.mainloop()

def iniciar_headless(protocol: str):
    if protocol.lower() == "mqtt":
        client = MqttClient()
        client.connect()

        CustomLogger.info("Cliente iniciado em modo headless MQTT.")
        
        stop_event.wait()

        client.disconnect()
        CustomLogger.info("Headless MQTT encerrado.")
    
    elif protocol.lower() == "coap":
        def _coap_on_message(payload: str):
            CustomLogger.info("Message received: {payload}")
        
        server = CoapServer(_coap_on_message)

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        async def runner():
            await server.start()

        loop.create_task(runner())

        while not stop_event.is_set():
            loop.run_until_complete(asyncio.sleep(0.2))

        loop.stop()
        loop.close()
    
    else:
        CustomLogger.error(f"Protocolo não suportado: {protocol}")
        raise ValueError()

def iniciar_benchmark(protocol: str, file: str, count: int, rate: int, seed: int, destination: str = "", mode: str = "s3b"):
    if protocol.lower() == "mqtt":
        benchmark = MqttBenchmark(stop_event)
        benchmark.run(
            file=file,
            total_messages=count,
            rate=rate,
            seed=seed,
            destination=destination,
            mode=mode
        )
    
    elif protocol.lower() == "coap":
        benchmark = CoapBenchmark(stop_event)
        benchmark.run(
            file=file,
            total_messages=count,
            rate=rate,
            seed=seed,
            destination=destination,
            mode=mode
        )

    else:
        CustomLogger.error(f"Protocolo não suportado: {protocol}")
        raise ValueError()


if __name__ == "__main__":
    app_instance = None

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    try:
        if len(sys.argv) == 1 or sys.argv[1].lower() == "gui":
            iniciar_gui()
        
        elif sys.argv[1].lower() == "headless":
            if len(sys.argv) < 3:
                CustomLogger.error("Usage: headless <protocol>")
                raise ValueError()
            
            iniciar_headless(sys.argv[2])
        
        elif sys.argv[1].lower() == "benchmark":
            if len(sys.argv) < 7:
                CustomLogger.error("Usage: benchmark <protocol> <file> <count> <rate> <seed> [destination] [mode]")
                raise ValueError()
        
            protocol = sys.argv[2]
            file = sys.argv[3]
            count = int(sys.argv[4])
            rate = int(sys.argv[5])
            seed = int(sys.argv[6])

            destination = sys.argv[7] if len(sys.argv) > 7 else ""
            mode = sys.argv[8] if len(sys.argv) > 8 else ""

            iniciar_benchmark(protocol, file, count, rate, seed, destination, mode)
        
        else:
            CustomLogger.error("Invalid execution mode.")
            raise ValueError()
    
    except KeyboardInterrupt:
        CustomLogger.warning("Aplicação interrompida.")
    
    except Exception as e:
        CustomLogger.error(str(e))
        sys.exit(1)