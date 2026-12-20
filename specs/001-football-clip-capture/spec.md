# Feature Specification: Captura de Clips de Partidas

**Feature Branch**: `001-football-clip-capture`

**Created**: 2026-12-13

**Status**: Draft

**Input**: User description: "Criar um programa para exibir duas câmeras de futebol e salvar clips retroativos ao pressionar ENTER, com nomes opcionais e feature toggle."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Capturar o lance nas duas câmeras (Priority: P1)

Durante a partida, o operador acompanha simultaneamente os feeds ao vivo das duas câmeras e, ao identificar um lance relevante, pressiona ENTER para montar e salvar o trecho recente de ambas a partir dos segmentos mantidos em disco.

**Why this priority**: Esta é a finalidade principal do programa e permite registrar o lance sem interromper o acompanhamento da partida.

**Independent Test**: Com dois feeds de teste ativos e segmentos de 1 segundo sendo gravados em disco, pressionar ENTER deve produzir exatamente um arquivo da CAM1 e um arquivo da CAM2 contendo o intervalo retroativo configurado.

**Acceptance Scenarios**:

1. **Given** os dois feeds estão ativos e existe conteúdo recente suficiente no buffer em disco, **When** o operador pressiona ENTER, **Then** o sistema concatena os segmentos necessários de cada câmera e inicia a criação dos dois clips correspondentes ao mesmo lance.
2. **Given** a captura foi concluída, **When** o operador consulta a lista de clips, **Then** são exibidos dois novos nomes, um identificado como CAM1 e outro como CAM2.
3. **Given** um feed está indisponível no momento do acionamento, **When** o operador pressiona ENTER, **Then** o sistema informa qual câmera falhou e não apresenta a captura como concluída para essa câmera.

---

### User Story 2 - Nomear o lance capturado (Priority: P2)

Quando a opção de nomeação estiver habilitada, o operador informa um prefixo opcional antes de concluir a captura. O programa usa o prefixo, o timestamp do salvamento e o identificador obrigatório da câmera para gerar nomes distinguíveis.

**Why this priority**: Nomes contextualizados facilitam localizar os lances depois da partida, sem impedir capturas rápidas quando não houver um nome a informar.

**Independent Test**: Habilitar a opção, pressionar ENTER, confirmar sem texto e repetir com um prefixo; verificar os quatro nomes gerados.

**Acceptance Scenarios**:

1. **Given** a nomeação está habilitada, **When** o operador pressiona ENTER, **Then** o sistema exibe um popup com uma caixa de texto e aguarda a confirmação do operador.
2. **Given** o popup está aberto e o texto está vazio, **When** o operador confirma, **Then** os nomes seguem o formato `TIMESTAMP_CAM1` e `TIMESTAMP_CAM2`.
3. **Given** o popup está aberto e o texto contém `Final`, **When** o operador confirma, **Then** os nomes seguem o formato `Final_TIMESTAMP_CAM1` e `Final_TIMESTAMP_CAM2`.
4. **Given** o texto contém caracteres inválidos para nomes de arquivo, **When** o operador confirma, **Then** o sistema remove ou substitui esses caracteres e preserva um nome válido sem perder a distinção entre as câmeras.

---

### User Story 3 - Consultar clips anteriores (Priority: P3)

O operador visualiza, durante a partida, uma lista simples com os nomes dos clips já salvos para confirmar que os registros foram produzidos.

**Why this priority**: A confirmação visual reduz o risco de o operador perder um lance e oferece acesso rápido ao histórico da sessão.

**Independent Test**: Colocar clips existentes na pasta configurada e abrir o programa; a lista deve mostrar somente os nomes dos arquivos, sem exigir reprodução.

**Acceptance Scenarios**:

1. **Given** existem clips salvos, **When** o programa é aberto, **Then** a área esquerda lista os nomes dos arquivos encontrados.
2. **Given** um novo par de clips é salvo, **When** a captura termina, **Then** os dois nomes são adicionados à lista sem reiniciar o programa.
3. **Given** não existem clips salvos, **When** o programa é aberto, **Then** a área de histórico aparece vazia com uma indicação clara de que nenhum clip foi salvo.

---

### Edge Cases

- O operador pressiona ENTER enquanto uma captura anterior ainda está em andamento: o sistema não deve sobrescrever arquivos nem iniciar uma captura ambígua; deve informar que a captura anterior ainda está em processamento.
- O operador pressiona ENTER antes de existir conteúdo suficiente para o intervalo retroativo: o sistema salva apenas o conteúdo disponível e informa a condição, ou sinaliza a captura como incompleta sem gerar um arquivo enganoso.
- O buffer atinge seu limite: o sistema deve remover o segmento mais antigo antes de manter o segmento mais recente, preservando a continuidade e o tamanho máximo configurado.
- Um segmento temporário está sendo escrito quando o limite é atingido ou quando ENTER é pressionado: o sistema deve evitar concatenar arquivo incompleto e evitar removê-lo antes de sua finalização.
- Uma câmera perde conexão durante a captura: o arquivo da câmera afetada deve ser sinalizado como falho e o arquivo da outra câmera deve manter seu resultado independente.
- O diretório de destino não está disponível ou não há espaço suficiente: a captura deve falhar com mensagem explícita e sem adicionar nomes inexistentes à lista.
- O prefixo informado é vazio, contém apenas espaços ou é muito longo: deve ser tratado como prefixo vazio ou limitado a um tamanho seguro, mantendo o timestamp e o identificador da câmera.
- Os dois feeds usam taxas ou formatos diferentes: cada clip deve permanecer reproduzível e manter a identificação correta da câmera.
- Uma variável de ambiente obrigatória está ausente ou inválida: o sistema deve informar qual configuração está incorreta e não iniciar a câmera afetada.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O sistema deve exibir os feeds ao vivo das duas câmeras simultaneamente, em uma disposição vertical, na área direita da interface.
- **FR-002**: A área dos feeds deve ocupar aproximadamente 80% da largura da janela, e a área esquerda deve ocupar aproximadamente 20% para o histórico de clips.
- **FR-003**: O sistema deve manter um buffer contínuo de cada feed para permitir a recuperação do intervalo retroativo configurado.
- **FR-004**: O sistema deve usar FFmpeg para receber cada feed e gravar continuamente segmentos de vídeo de exatamente 1 segundo, ou do intervalo efetivamente disponível em uma falha de conexão, em um diretório de buffer separado para cada câmera.
- **FR-005**: O buffer de cada câmera deve ser mantido em disco, nunca depender exclusivamente de memória, e ter limite máximo configurável em segundos ou quantidade equivalente de segmentos.
- **FR-006**: Ao atingir o limite do buffer, o sistema deve remover o segmento finalizado mais antigo antes de manter o segmento mais recente, garantindo que o buffer não ultrapasse o limite e permaneça cronologicamente contínuo.
- **FR-007**: O sistema deve permitir configurar por variável de ambiente a duração retroativa X de cada clip, sem exigir alteração no código, e rejeitar valores ausentes, não numéricos ou menores que 1 segundo.
- **FR-008**: Ao pressionar ENTER, o sistema deve usar o mesmo instante de acionamento e selecionar os segmentos finalizados mais recentes de cada buffer para montar os dois clips.
- **FR-009**: A montagem de cada clip deve concatenar os segmentos selecionados na ordem cronológica e produzir no máximo um arquivo para CAM1 e um arquivo para CAM2 por acionamento confirmado, sem sobrescrever arquivos existentes.
- **FR-010**: As fontes, credenciais, endereços e demais parâmetros de conexão das câmeras devem ser carregados das variáveis de ambiente já existentes, sem exigir que sejam duplicados na interface.
- **FR-011**: O sistema deve incluir o identificador `CAM1` ou `CAM2` no nome de todo arquivo gerado.
- **FR-012**: O timestamp do salvamento deve aparecer em todo nome de arquivo e usar uma representação ordenável e livre de caracteres inválidos.
- **FR-013**: O sistema deve oferecer uma feature toggle persistente que habilite ou desabilite a etapa de nomeação por popup.
- **FR-014**: Quando a feature toggle estiver desabilitada, ENTER deve salvar automaticamente os dois clips usando timestamp e identificador de câmera, sem exibir popup.
- **FR-015**: Quando a feature toggle estiver habilitada, ENTER deve exibir um popup focado na caixa de texto, e a confirmação deve iniciar a montagem com o prefixo informado.
- **FR-016**: Quando o prefixo estiver vazio, os nomes devem conter somente timestamp e identificador da câmera; quando houver prefixo válido, devem conter prefixo, timestamp e identificador da câmera.
- **FR-017**: O sistema deve validar e normalizar o prefixo para impedir separadores de diretório, caracteres reservados e nomes vazios.
- **FR-018**: O sistema deve listar somente os nomes dos arquivos de clips existentes na área esquerda e atualizar a lista após cada salvamento bem-sucedido.
- **FR-019**: O sistema deve apresentar estado de processamento, sucesso parcial ou falha de cada câmera de forma compreensível ao operador.
- **FR-020**: O sistema deve informar e registrar falhas do FFmpeg, ausência de fonte, segmento inválido, erro de concatenação e falha de armazenamento sem apresentar o clip como concluído.
- **FR-021**: O sistema deve preservar os arquivos já salvos ao reiniciar e recarregar seus nomes na lista, sem tratar segmentos do buffer como clips finais.

### Key Entities *(include if feature involves data)*

- **Configuração de captura**: Preferências das duas câmeras, duração X, diretório de destino e estado da feature toggle de nomeação.
- **Feed de câmera**: Fonte ao vivo e estado operacional de uma câmera identificada como CAM1 ou CAM2.
- **Clip**: Registro persistido de um trecho de uma câmera, com prefixo opcional, timestamp, identificador da câmera, duração efetiva e estado de conclusão.
- **Buffer recente em disco**: Conjunto circular de segmentos de 1 segundo de uma câmera, limitado por configuração e ordenado cronologicamente.
- **Configuração de ambiente**: Variáveis que definem as fontes das câmeras, duração X dos clips, limite do buffer e opções de operação.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Em condições normais, o operador consegue iniciar a montagem dos dois clips em até 2 segundos após pressionar ENTER.
- **SC-002**: Pelo menos 95% dos acionamentos com as duas câmeras conectadas produzem um par completo de clips sem intervenção adicional.
- **SC-003**: 100% dos arquivos gerados possuem timestamp e identificador CAM1 ou CAM2, sem colisão de nomes com clips existentes.
- **SC-004**: O operador consegue identificar visualmente os dois clips recém-salvos na lista em até 5 segundos após a conclusão.
- **SC-005**: Em um teste de 60 minutos, os feeds permanecem visíveis, os buffers em disco não ultrapassam seus limites configurados e cada buffer mantém sempre os segmentos mais recentes disponíveis, exceto durante falhas reais de conexão ou armazenamento.
- **SC-006**: Em teste com um limite de buffer configurado, a quantidade total de segmentos de cada câmera permanece dentro desse limite após pelo menos 10 rotações do buffer.
- **SC-007**: Alterar a variável de ambiente de duração X modifica a duração dos clips produzidos no próximo início do programa sem alteração de código.
- **SC-008**: Um operador novo consegue configurar as variáveis de ambiente, habilitar ou desabilitar a nomeação e salvar um clip de teste sem instrução adicional em até 5 minutos.

## Assumptions

- O público-alvo é um operador em um computador durante a partida; uso móvel e multiusuário ficam fora do escopo inicial.
- As duas câmeras fornecem feeds acessíveis pela rede local através do switch POE, e o computador está na mesma faixa de rede.
- FFmpeg é a ferramenta obrigatória para ingestão, segmentação e montagem dos vídeos.
- Os segmentos do buffer têm duração nominal de 1 segundo; o sistema tolera pequenas variações no último segmento produzido pelo FFmpeg quando houver interrupção ou perda de conexão.
- X é configurável por variável de ambiente e começa com 10 segundos; o sistema pode recuperar menos que X apenas quando não houver conteúdo suficiente.
- O limite do buffer é configurável por variável de ambiente e deve ser maior ou igual à duração X do clip, acrescida de margem operacional para o segmento em gravação.
- As configurações de conexão das câmeras já existem no arquivo de variáveis de ambiente e são a fonte única para os endereços e credenciais.
- O timestamp representa o momento em que o arquivo é salvo, e não necessariamente o instante do lance.
- A tecla ENTER é o atalho principal; controles alternativos e reprodução dos clips não fazem parte desta feature.
- O armazenamento local possui permissões e espaço suficientes durante a partida; falhas devem ser comunicadas explicitamente.
