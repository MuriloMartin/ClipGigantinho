# ClipGigantinho

# Rede
## Get-NetIPConfiguration lista todas as interfaces
## Interface Ethernet tem que estar na mesma faixa de IP das cameras

## Configuração do setup:
### Garantir que o switch não está em WLAN


Quero criar um programa para gerar clips de partidas de futebol. Tenho 2 cameras de segurança e um switch POE não gerenciavel a disposição. A ideia é que o programa exiba o feed ao vivo das duas cameras e, ao acontecer um lance relevate na patida, o usuario aperta a tecla ENTER no teclado e isso faz com que os ultimos X segundos de feed sejam salvos na forma de um clip. Ao apertar enter, os ultimos X segundos de ambas as câmeras viram um clip. A interface deve ter os dois feeds um sobre o outro na parte direta da tela (ocupando aproximadamente 80%) da largura da tela. A parte da esquerda da tela deve listar os clips salvos anteriomente (mostrar apenas uma lista com os nomes dos arquivos). AO cliclar enter para salvar o clip, quero que o progama exiba um popup com uma caixa de texto. O conteúdo dessa caixa de texto deve ser usado como prefixo para o nome do arquivo. o sufixo do nome do arquivo é sempre o timestamp de quando o arquivo foi salvo. Em outras palarvas, se o usuário clicar enter e não alterar nada na caixa de texto a aperta enter de novo, o nome do arquivo será apenas o timestamp. Caso o usuário preencha a caixa de texto, o nome do arquivo será NOME_CAIXA_DE_TEXTO_TIMESTAMP. Essa funcionalidade de escrever o nome na caixa de texto deve ser controlado por uma feature toggle. Caso a feature toggle esteja desligada, ao usuario clicar ENTER, o clip é automaticamente salvo com o timestamp. Vale lembrar que como são duas cameras e sempre vamos salcar ambos os clips, o sufixo CAM1 ou CAM2 também é obrigatório em qualquer cenário