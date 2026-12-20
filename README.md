# ClipGigantinho

Aplicativo desktop para exibir duas câmeras RTSP e salvar clips retroativos ao pressionar ENTER.

## Pré-requisitos

- Python 3.10+ (Tkinter disponível)
- FFmpeg instalado e acessível no `PATH`
- Dependências Python em `requirements.txt` (`opencv-python`, `pillow`, `ffmpeg-python`)
- Áudio habilitado nas streams RTSP de gravação das duas câmeras

## Configuração

Crie um arquivo `.env` local (não versionado) ou exporte variáveis no sistema:

- `CAM1_RTSP_URL` (**obrigatória**): URL RTSP da câmera 1
- `CAM2_RTSP_URL` (**obrigatória**): URL RTSP da câmera 2
- `PREVIEW_CAM1_RTSP_URL` (opcional): URL RTSP usada apenas no preview da câmera 1 (fallback: `CAM1_RTSP_URL`)
- `PREVIEW_CAM2_RTSP_URL` (opcional): URL RTSP usada apenas no preview da câmera 2 (fallback: `CAM2_RTSP_URL`)
- `CLIP_LOG_FILE` (opcional, padrão `clipgigantinho.log`): caminho do arquivo de log
- `CLIP_LOG_LEVEL` (opcional, padrão `INFO`): nível de log (`DEBUG`, `INFO`, `WARNING`, `ERROR`)
- `CLIP_DURATION_SECONDS` (opcional, padrão `10`): duração retroativa desejada
- `MAX_BUFFER_SECONDS` (opcional, padrão `40`): limite de segmentos por câmera (deve ser `>= CLIP_DURATION_SECONDS`)
- `BUFFER_DIR_CAM1` (opcional, padrão `clips_buffer_cam1`)
- `BUFFER_DIR_CAM2` (opcional, padrão `clips_buffer_cam2`)
- `CLIP_OUTPUT_DIR` (opcional, padrão `clips`)
- `ENABLE_CLIP_NAMING` (opcional, padrão `false`): `true/false` para habilitar popup de prefixo
- `CLIP_NAME_PREFIX_MAX_LENGTH` (opcional, padrão `48`)

## Execução

```powershell
python ui.py
```

## Comportamento

- A tela exibe CAM1 e CAM2 empilhadas na área direita (~80%).
- A área esquerda (~20%) lista nomes de clips finais já existentes e novos.
- Ao pressionar `ENTER`:
  - Com `ENABLE_CLIP_NAMING=false`, salva automaticamente os clips.
  - Com `ENABLE_CLIP_NAMING=true`, abre popup para prefixo opcional.
- O clip salvo concatena todos os segmentos finalizados disponíveis no buffer da câmera no momento do ENTER.
- Ao pressionar `ESC`, encerra o programa.
- Nomes gerados sempre incluem timestamp e sufixo obrigatório `CAM1`/`CAM2`.
- Segmentos incompletos não são usados na montagem do clip.
- Cada câmera gera resultado independente (sucesso completo, parcial ou falha).
- Os clips incluem o áudio da respectiva câmera, convertido para AAC a 32 kb/s durante a gravação dos segmentos. O preview permanece sem áudio.
- Se uma stream de gravação não fornecer áudio, a captura dessa câmera falhará; consulte o log do FFmpeg. A outra câmera continua independente.

## Dependências de runtime

- FFmpeg para segmentação contínua (1s) e concatenação dos clips
- OpenCV/Pillow/Tkinter para renderização da interface e feeds

## Dica de desempenho para preview

- Prefira usar `PREVIEW_CAM1_RTSP_URL`/`PREVIEW_CAM2_RTSP_URL` com substream da câmera (ex.: menor resolução/bitrate), mantendo `CAM1_RTSP_URL`/`CAM2_RTSP_URL` no stream principal para gravação.

## Diagnóstico de captura

- Os erros de captura e FFmpeg são registrados no arquivo definido em `CLIP_LOG_FILE`.





