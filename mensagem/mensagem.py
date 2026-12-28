import json


class Mensagem:
    def __init__(self, acao: str, origem: str, destino: str, conteudo: dict):
        """Define os campos esperados de uma mensagem"""
        self.acao = acao
        self.origem = origem
        self.destino = destino
        self.conteudo = conteudo
        self.metadata = {}

    def to_json_string(self) -> str:
        """Converte os dados do objeto em uma string json"""
        return json.dumps({
            "acao": self.acao,
            "origem": self.origem,
            "destino": self.destino,
            "conteudo": self.conteudo,
            "metadata": self.metadata
        })

    @classmethod
    def from_json_string(cls, json_str: str):
        """Converte uma string json em um objeto Mensagem"""
        json_obj = json.loads(json_str)
        msg = cls(
            acao=json_obj["acao"],
            origem=json_obj["origem"],
            destino=json_obj["destino"],
            conteudo=json_obj["conteudo"]
        )
        msg.metadata = json_obj.get("metadata", {})
        return msg

    def get_acao(self) -> str:
        return self.acao

    def get_origem(self) -> str:
        return self.origem

    def get_destino(self) -> str:
        return self.destino

    def get_conteudo(self) -> dict:
        return self.conteudo

    def get_metadata(self) -> dict:
        return self.metadata

    def adicionar_ao_metadata(self, campo: str, valor) -> None:
        """Adiciona um campo e valor ao 'metadata' da mensagem."""
        self.metadata[campo] = valor

    def copiar_metadata_de(self, outra: Mensagem) -> None:
        """
        Copia o metadta de outra mensagem.
        Sobrescreve chaves existentes ou adiciona novas.

        :param outra: Objeto Mensagem cujo metadata será copiado.
        """
        self.metadata.update(outra.get_metadata())