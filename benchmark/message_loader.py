from mensagem.mensagem import Mensagem

class MessageLoader:

    @staticmethod
    def load(file_name: str) -> list[Mensagem]: 
        mensagens = []

        with open(file_name, "r") as file:
            for line in file:
                line = line.strip()

                if line:
                    mensagens.append(
                        Mensagem.from_json_string(line)
                    )
        
        return mensagens
