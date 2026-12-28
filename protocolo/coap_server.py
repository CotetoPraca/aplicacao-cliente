import asyncio
from asyncio import AbstractEventLoop
import time

import aiocoap
from aiocoap import Message, CREATED, POST, Context
from aiocoap.resource import Resource, Site
from collections.abc import Callable
from threading import Event

from mensagem.mensagem import Mensagem
from utils.custom_logger import CustomLogger
from utils.config_loader import ConfigLoader


class CoapServer(Resource):
    MAX_ATTEMPTS = ConfigLoader.get("coap.client.retry.max_attempts", 5)
    RETRY_DELAY = ConfigLoader.get("coap.client.retry.delay", 1)

    _shared_client_context : Context | None = None

    def __init__(self, update_callback:Callable[[str], None]):
        """Configurações iniciais do servidor CoAP"""
        super().__init__()
        self._context = None
        self._running_future = None
        self._textbox_update_callback = update_callback
        self.start_event = Event()


    async def start(self) -> None:
        """Configura a incialização do servidor CoAP. Por padrão configura com a URI localhost:5684/coap/cliente."""
        site = Site()
        try:
            resources = ConfigLoader.get("coap.client.resources", ["coap", "cliente"])

            for resource in resources:
                site.add_resource(resource, self)
            
            host = ConfigLoader.get("coap.client.host", "127.0.0.1")
            port = ConfigLoader.get("coap.client.port", 5684)
            
            self._context = await aiocoap.Context.create_server_context(site, bind=(host, port))
            
            CustomLogger.info("Servidor CoAP iniciado.")
            self.start_event.set()
            
            asyncio.create_task(self.post(Mensagem("CADASTRAR_ENDPOINT", self.build_coap_uri("client"), "", {})))
            
            self._running_future = asyncio.get_running_loop().create_future()
            await self._running_future
        except Exception as e:
            CustomLogger.error(f"Falha ao iniciar o servidor CoAP: {e}")

    async def stop(self) -> None:
        """Encerra o servidor CoAP."""
        await asyncio.sleep(0.5)
        await self.shutdown_client_context()

        if self._context:
            await self._context.shutdown()

        if self._running_future and not self._running_future.done():
            self._running_future.set_result(None)
        
        CustomLogger.info("Servidor encerrado.")

    async def render_post(self, request: aiocoap.Message) -> aiocoap.Message:
        """
        Rendereriza requisições de POST, aciona a função de callback, o que permite o processamento de mensagens
        recebidas, e retorna o ACK informando que a mensagem foi recebida.

        :param request: Mensagem do protocolo CoAP.
        :return: A mensagem ACK com a confirmação do recebimento.
        """
        payload = request.payload.decode()
        CustomLogger.info(f"Mensagem recebida no servidor CoAP: {payload}")

        if self._textbox_update_callback:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self._textbox_update_callback, payload)

        return Message(code=CREATED, payload=b'Mensagem recebida.', token=request.token)

    @classmethod
    async def _get_client_context(cls) -> Context:
        if cls._shared_client_context is None:
            cls._shared_client_context = await Context.create_client_context()
        return cls._shared_client_context
    
    @classmethod
    async def shutdown_client_context(cls) -> None:
        if cls._shared_client_context is not None:
            try:
                await cls._shared_client_context.shutdown()
            except Exception as e:
                CustomLogger.warning(f"Erro ao encerrar contexto CoAP: {e}")
            finally:
                cls._shared_client_context = None
            
            cls._shared_client_context = None

    @classmethod
    async def post(cls, msg: Mensagem) -> None:
        """Realiza a requisição POST ao servidor CoAP do S3B"""
        if "timestamp_client_sent" not in msg.get_metadata():
            msg.adicionar_ao_metadata("timestamp_client_sent", int(time.time() * 1000))
        
        client_context = await cls._get_client_context()

        for attempt in range(1, cls.MAX_ATTEMPTS + 1):
            try:
                request = Message(code=POST, uri=cls.build_coap_uri("s3b"), payload=msg.to_json_string().encode())
                response = await client_context.request(request).response                
                CustomLogger.info(f"Confirmação de envio recebida: {response}")
                return
            
            except Exception as e:
                CustomLogger.warning(f"Tentativa {attempt}/{cls.MAX_ATTEMPTS} falhou: {e}")

                if attempt < cls.MAX_ATTEMPTS:
                    await asyncio.sleep(cls.RETRY_DELAY)

        CustomLogger.error(f"Falha ao enviar mensagem após {cls.MAX_ATTEMPTS} tentativas.")


    @property
    def get_running_future_loop(self) -> AbstractEventLoop | None:
        """Auxiliar para identificar a thread em que o CoAP está sendo executado"""
        if self._running_future:
            return self._running_future.get_loop()
        return None
    
    @classmethod
    def build_coap_uri(cls, section: str, index=0):
        host = ConfigLoader.get(f"coap.{section}.host")
        port = ConfigLoader.get(f"coap.{section}.port")

        resources = ConfigLoader.get(f"coap.{section}.resources", [])

        if not resources:
            CustomLogger.error(f"Nenhum recurso configurado para coap.{section}.resources")
            raise ValueError()
        
        path = resources[index]
        return f"coap://{host}:{port}/{'/'.join(path)}"