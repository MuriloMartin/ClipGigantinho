# Implementation Plan: Captura de Clips de Partidas

**Branch**: `001-football-clip-capture` | **Date**: 2026-12-13 | **Spec**: [spec.md](./spec.md)

## Summary

Implementar a captura simultânea de duas câmeras RTSP em um aplicativo desktop Python. Cada câmera terá um processo FFmpeg que grava segmentos de aproximadamente 1 segundo em um buffer circular separado no disco; ao pressionar ENTER, os segmentos finalizados mais recentes serão concatenados em um clip independente por câmera. A interface Tkinter exibirá os dois feeds empilhados à direita, o histórico de nomes à esquerda e, quando habilitado por configuração, o popup para prefixo do arquivo.

## Technical Context

**Language/Version**: Python 3.x

**Primary Dependencies**: FFmpeg instalado no sistema, `ffmpeg-python`, OpenCV, Pillow, Tkinter

**Storage**: Sistema de arquivos local; diretórios separados para buffers CAM1/CAM2 e clips finais

**Testing**: Testes unitários para configuração, seleção/rotação de segmentos e nomes; validação manual/integrada com feeds RTSP e FFmpeg

**Target Platform**: Windows desktop conectado à mesma rede local das câmeras

**Project Type**: Aplicativo desktop de captura de vídeo

**Performance Goals**: Iniciar a montagem dos dois clips em até 2 segundos após ENTER e manter os dois feeds visíveis durante a captura contínua

**Constraints**: Buffer em disco, segmentos de 1 segundo, limite configurável, sem sobrescrita de clips, operação com duas câmeras e falha parcial explícita

**Scale/Scope**: Duas câmeras, um operador, uma máquina local e uma sessão de partida por execução

## Constitution Check

O arquivo de constituição contém apenas placeholders e não define gates aplicáveis. Não há violações conhecidas; o plano mantém a estrutura simples do aplicativo existente e evita introduzir serviços ou armazenamento externos.

## Project Structure

### Documentation

```text
specs/001-football-clip-capture/
├── spec.md
├── plan.md
├── tasks.md
└── checklists/
    └── requirements.md
```

### Source Code

```text
main.py                  # configuração, FFmpeg, buffers, montagem e persistência de clips
ui.py                    # janela Tkinter, feeds, histórico, popup e atalhos
requirements.txt         # dependências Python
.env                     # fontes e credenciais das câmeras; não deve ser versionado
clips_buffer_cam1/       # buffer circular local da CAM1
clips_buffer_cam2/       # buffer circular local da CAM2
clips/                   # clips finais
```

**Structure Decision**: manter o aplicativo single-project existente. A primeira implementação pode permanecer em `main.py` e `ui.py`, mas funções de configuração, buffer, montagem e UI devem ter responsabilidades separadas para permitir testes isolados e evitar estado global desnecessário.

## Design Details

### Configuration

- Carregar as fontes e credenciais das câmeras das variáveis de ambiente existentes.
- Validar no início as variáveis de conexão, duração retroativa do clip, limite do buffer, diretórios e feature toggle de nomeação.
- A duração X e o limite do buffer devem ser lidos no início do programa; valores inválidos devem impedir a inicialização da câmera afetada ou do programa com mensagem explícita.

### Disk Buffer and FFmpeg

- Iniciar um processo FFmpeg por câmera usando transporte RTSP apropriado e diretório próprio.
- Gravar segmentos de 1 segundo com nomes ordenáveis e estado temporário que não seja confundido com segmento finalizado.
- Um gerenciador de rotação deve considerar apenas segmentos finalizados, remover os mais antigos e preservar no máximo o limite configurado.
- Ao encerrar, parar os processos FFmpeg de forma controlada e não deixar arquivos temporários órfãos.

### Clip Assembly

- Capturar um instante comum para CAM1 e CAM2.
- Selecionar somente segmentos finalizados até esse instante, em ordem cronológica, cobrindo X segundos ou o conteúdo disponível.
- Gerar listas temporárias de concatenação e executar FFmpeg para produzir um arquivo final por câmera.
- Usar nomes únicos com prefixo opcional, timestamp e `CAM1`/`CAM2`; somente adicionar arquivos concluídos ao histórico.
- Reportar sucesso, sucesso parcial e falha sem apagar clips já concluídos.

### User Interface

- Usar layout de duas colunas aproximadamente 20%/80%.
- Exibir os feeds CAM1 e CAM2 empilhados na coluna direita, com atualização independente e indicação de desconexão.
- Listar somente nomes de clips na coluna esquerda e recarregar a lista no início e após cada conclusão.
- No ENTER, salvar automaticamente quando a feature toggle estiver desligada; quando ligada, abrir popup focado com entrada de prefixo.
- Normalizar prefixos antes de montar o nome e manter ENTER como confirmação do popup.

## Risks and Mitigations

- **Segmentos parcialmente gravados**: usar extensão/arquivo temporário e selecionar apenas arquivos finalizados.
- **Relógio ou nomes colidentes**: incluir precisão suficiente no timestamp e verificar existência antes de criar o destino.
- **Falha de uma câmera**: executar montagem e estado por câmera, sem mascarar falha parcial.
- **Credenciais expostas**: manter valores somente no ambiente e remover URLs hardcoded do código.
- **Bloqueio da UI durante FFmpeg**: executar ingestão, montagem e atualização de estado fora do callback principal do Tkinter.
