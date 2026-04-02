# Aplicação Cliente (S3B)

Aplicação cliente usada para testar as funcionalidades do Small Scale Service Bus (S3B)

## Dependências

Esse projeto utiliza os pacotes:

- aiocoap: para configurar o protocolo CoAP
- paho-mqtt: para configurar o protocolo MQTT
- customtkinter: apenas para personalização da interface

## Execução

Ao iniciar, o cliente se conecta ao broker MQTT do S3B. Portanto, o barramento deve estar em execução
antes de iniciar o cliente. 

A aplicação é iniciada pela classe `App`, localizada no arquivo: `app.py`.

Execução com poetry:
```bash
poetry run python app.py
```

## Funcionamento

O cliente se comunica com o S3B enviando mensagens usando um dos protocolos configurados (MQTT ou CoAP).
 
## Cadastro de Protocolo

Se a aplicação de destino usar um protocolo diferente do configurado no cliente,
é preciso que a aplicação de destino envie uma mensagem com ação `CADASTRAR_ENDPOINT`
ao S3B usando o protocolo que deseja cadastrar como padrão para comunicações futuras.

O mesmo para atualizar o protocolo de algum endereço. Quando o S3B recebe uma
mensagem de um novo endereço, ele automaticamente armazena o protocolo usado como
a preferência para comunicações futuras. Para alterar essa configuração, basta
enviar o `CADASTRAR_ENDPOINT` usando o novo endereço e protocolo.