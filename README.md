# authqr

CLI local para Linux e macOS. Lê um QR code de configuração TOTP salvo como imagem e mostra o código de seis ou oito dígitos, com os segundos restantes.

O programa aceita QR codes `otpauth://totp/` com segredo Base32 e os algoritmos SHA1, SHA256 ou SHA512. A imagem e o segredo são processados localmente; o segredo não é impresso nem enviado pela rede. Trate a imagem do QR code como uma senha: quem tiver acesso a ela pode gerar códigos de autenticação.

QR codes de exportação/migração do Google Authenticator (`otpauth-migration://`) e HOTP não são aceitos nesta versão.

## Requisitos

- Python 3.10 ou mais recente
- Uma imagem PNG ou JPEG com o QR code visível

## Instalação

Na pasta deste projeto:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

## Uso

```sh
authqr ~/Pictures/qr-2fa.png
```

O código vai para a saída padrão; o tempo restante aparece no erro padrão. Também pode executar sem instalar o comando:

```sh
python -m authqr ~/Pictures/qr-2fa.png
```

Se a imagem tiver mais de um QR code, recorte-a para deixar apenas o código que deseja ler:

```sh
authqr qr-recortado.png
```

Se a leitura falhar, recorte a imagem para deixar o QR code maior e nítido, incluindo a margem branca em volta.
