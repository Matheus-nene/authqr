# AuthQR

Aplicativo gráfico para macOS e Linux que seleciona uma região da tela, lê um QR code de autenticação TOTP e mostra o código temporário. A imagem e o segredo são processados em memória no próprio computador; nada é salvo ou enviado pela rede.

## Visual e instaladores\n\nA interface usa a identidade visual do AuthQR em vinho, vermelho e tons claros. A versão mais recente inclui ícones personalizados para macOS e Linux.\n\n## Baixar e instalar

Os instaladores são publicados na seção **Releases** deste repositório:

- **macOS Apple Silicon:** `AuthQR-macOS-arm64.dmg`
- **macOS Intel:** `AuthQR-macOS-x86_64.dmg`
- **Linux x86_64:** `AuthQR-Linux-x86_64.AppImage`

No Mac, abra o `.dmg` e arraste **AuthQR** para **Applications**. O app é assinado ad hoc no empacotamento para preservar a integridade do bundle, mas não é notarizado pela Apple. Como não há certificado Apple Developer ID configurado, o Gatekeeper ainda pode pedir que você autorize a abertura em **Ajustes do Sistema → Privacidade e Segurança**.

No Linux, abra as propriedades do `.AppImage`, habilite **Permitir execução como programa** e dê dois cliques no arquivo. A imagem é construída em Ubuntu 22.04 para Linux x86_64; distribuições muito antigas podem não ter as bibliotecas base necessárias.

Cada push para `main` também cria artefatos de instalação temporários na aba **Actions**. Eles ficam disponíveis por 30 dias. Uma publicação marcada com uma tag `v*` anexa os três instaladores à Release correspondente. A partir da correção de assinatura, use a release mais recente para baixar o instalador do macOS.

## Usar

1. Abra o AuthQR.
2. Deixe o QR code visível na tela e clique em **Selecionar área da tela**.
3. Arraste sobre o QR code, incluindo a margem branca ao redor. Pressione **Esc** para cancelar.
4. O código TOTP e o tempo restante aparecem na janela. Use **Copiar código** para copiá-lo.

Também é possível usar **Abrir imagem…** se a captura da tela estiver indisponível.

## Permissões de captura

- **macOS:** autorize **Gravação de Tela** em **Ajustes do Sistema → Privacidade e Segurança** e reabra o AuthQR. O sistema pode solicitar a autorização no primeiro uso.
- **Linux:** a seleção direta funciona quando o ambiente gráfico permite que o aplicativo capture a tela. Algumas sessões Wayland restringem a captura por segurança; nesse caso, use **Abrir imagem…** ou uma sessão X11.

## QR codes aceitos

O AuthQR lê QR codes `otpauth://totp/` com segredo Base32 e os algoritmos SHA1, SHA256 ou SHA512. QR codes de migração/exportação do Google Authenticator (`otpauth-migration://`) e códigos HOTP ainda não são aceitos.

Trate o QR code de configuração como uma senha: quem tiver acesso a ele poderá gerar códigos de autenticação para a conta.

## Desenvolvimento

O empacotamento é feito pelo GitHub Actions nos arquivos `.github/workflows/build-installers.yml`. Para executar a interface a partir do código-fonte, instale Python 3.10 ou mais recente e as dependências do projeto.
