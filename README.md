# MadUtils 2.0

Utilitário de mesa, em português, para olhar a rede em que o computador está. Ele mostra quem responde, quais portas comuns estão abertas e se um endereço responde ao ping.

A janela é um painel escuro. O título é MadUtils 2.0. No topo, fichas descrevem esta máquina. As abas são Ativos, Portas e Ping.

Este repositório é o registro público do desenvolvimento. O programa observa a rede local. Ele não entra em serviço, não testa senha e não corrige o que encontra.

## Para quem é

Para quem cuida de uma rede pequena e quer ver o estado dela numa janela, sem montar um comando a cada consulta.

## A máquina

As fichas do topo leem a rede no momento em que o programa abre:

| Ficha | O que mostra |
| --- | --- |
| Rede | A sub-rede IPv4 desta máquina |
| Host | O endereço desta máquina |
| Interface | O nome da interface usada |
| Gateway | O gateway da rota padrão |
| DNS | No Linux, os servidores de `/etc/resolv.conf`. No Windows, os servidores do adaptador |
| Internet | Começa em "verificando" e passa a "alcançável" ou "inalcançável", depois de um ping para 1.1.1.1 |

O texto completo dessas fichas também fica na dica do cabeçalho.

## Ativos

O botão **Varrer a rede** percorre a sub-rede e mostra o andamento, como "42 de 254". Em seguida resolve os nomes DNS de quem respondeu.

A varredura aceita no máximo 1024 endereços. Uma rede maior é recusada antes de qualquer ping. O endereço de rede e o de broadcast não entram na lista.

A tabela tem as colunas Endereço IP, Estado, Rótulo, Nome DNS e MAC.

O estado compara com a leitura anterior, gravada neste usuário:

| Estado | Significado |
| --- | --- |
| — | Ainda não havia leitura anterior |
| Novo | Respondeu agora e não estava na leitura anterior |
| Presente | Já estava na leitura anterior e respondeu de novo |
| Ausente | Estava na leitura anterior e não respondeu agora |

Quem ficou ausente continua na lista, com o nome e o MAC lembrados. A primeira varredura bem-sucedida registra a leitura. As seguintes dizem quantos endereços responderam e quantos estão novos, presentes ou ausentes.

O rótulo é um nome dado por quem usa o programa. Tem até 40 letras, números, espaços ou hífens. **Gravar rótulo** com o campo vazio retira o rótulo. Ele não é um nome DNS e não é enviado a nenhum comando.

Um duplo clique copia o endereço para Portas e para Ping. Se houver rótulo, ele aparece ao lado desses campos.

**Copiar leitura** leva para a área de transferência a frase de resumo e a tabela, separada por tabulações. Antes de uma varredura concluída, o botão avisa que não há leitura e não altera a área de transferência. Durante a cópia o botão mostra "Copiada" por um instante.

## Portas

**Examinar portas** testa uma lista fixa de portas TCP. O campo Porta é ignorado nesse exame. Com o endereço em branco, o teste usa os endereços da última varredura que não estão ausentes. Com um endereço escrito, testa só esse endereço, e ele precisa estar na sub-rede atual.

A lista comum só mostra portas que responderam. Cada linha traz Endereço, Porta, Estado, Serviço, Exposição e Nota. Aberta aparece em verde. A exposição usa o catálogo abaixo: Alto, Médio ou Baixo. Uma porta aberta que não está no catálogo entra como "Não identificado", exposição Média, com a nota de que o serviço não foi identificado.

**Examinar porta** testa só o número escrito, de 1 a 65535, nos mesmos endereços. A linha entra na tabela mesmo quando a porta está fechada. Fechada aparece em vermelho, a exposição fica "—" e a nota diz "Sem resposta."

O programa só tenta conectar. Não envia comando ao serviço e não sai da sub-rede atual.

**Copiar leitura** funciona como em Ativos e inclui a linha de uma porta fechada examinada sozinha.

| Porta | Serviço | Exposição |
| --- | --- | --- |
| 21 | FTP | Alto |
| 22 | SSH | Médio |
| 23 | Telnet | Alto |
| 25 | SMTP | Médio |
| 53 | DNS | Médio |
| 80 | HTTP | Baixo |
| 110 | POP3 | Médio |
| 135 | RPC | Alto |
| 139 | NetBIOS | Alto |
| 143 | IMAP | Médio |
| 443 | HTTPS | Baixo |
| 445 | SMB | Alto |
| 631 | IPP | Médio |
| 1433 | SQL Server | Alto |
| 3306 | MySQL | Alto |
| 3389 | RDP | Alto |
| 5432 | PostgreSQL | Alto |
| 5900 | VNC | Alto |
| 6379 | Redis | Alto |
| 8080 | HTTP alternativo | Médio |
| 8443 | HTTPS alternativo | Baixo |
| 11434 | Ollama | Médio |
| 27017 | MongoDB | Alto |

A nota de cada porta descreve a exposição. Não é um relatório de invasão.

## Ping

**Medir** envia quatro pacotes para um endereço IPv4, IPv6 ou um nome, dentro ou fora da rede. Os quatro resultados permanecem na tela. A última linha, "Leitura:", diz quantos voltaram, a perda e o tempo mínimo, médio e máximo. Se o nome não resolver, fica a mensagem do ping, sem essa linha. **Repetir** mede de novo o que está no campo. Os dois botões ficam desligados enquanto a medição corre.

## O que fica neste computador

Dois arquivos, na pasta de configuração do usuário que abriu o programa:

| Arquivo | Conteúdo |
| --- | --- |
| `~/.config/madutils/apelidos.json` | Rótulos, um por endereço |
| `~/.config/madutils/varredura.json` | A última varredura que teve resposta |

Eles não entram neste repositório. Outro usuário, com a própria cópia do programa, grava os arquivos na própria pasta e não vê os desta conta.

## O que ele não faz

O MadUtils não explora serviço, não testa senha e não altera o que encontra. Ativos e Portas recusam endereço fora da sub-rede IPv4 atual. O nome DNS é uma consulta reversa: ele aparece na tabela, mas não prova a identidade do aparelho.

## Como executar o código

No Arch Linux são necessários Python 3, GTK 3, PyGObject e os comandos `ping` e `ip`.

```bash
python3 madutils.py
```

## Os dois aplicativos

`python3 empacotar.py`, a partir desta pasta, gera a versão 2.0 para Arch Linux x64 e para Windows x64. A montagem baixa o ambiente de execução do Windows e pode levar alguns minutos. O resultado fica em `dist/` e o cache em `.pack-cache/`. Os dois ficam de fora do Git: o pacote compactado do Arch ultrapassa o tamanho de arquivo aceito pelo GitHub.

| Aplicativo | Pasta | Como abre |
| --- | --- | --- |
| Arch Linux x64 | `dist/MadUtils-2.0-archlinux-x64/` | `./MadUtils` |
| Windows x64 | `dist/MadUtils-2.0-windows-x64/` | `MadUtils.exe` |

Há também `dist/MadUtils-2.0-archlinux-x64.tar.gz` e `dist/MadUtils-2.0-windows-x64.zip`.

No Windows o zip já traz Python e GTK. Extraia e abra `MadUtils.exe`. O ping usa o comando do próprio Windows. Se a janela não abrir, o motivo fica em `madutils.log`, na mesma pasta do executável.

## Direção

O MadUtils continua como um programa de mesa: ver a rede local, entender o que está exposto e testar se um endereço responde. Cada mudança entra neste repositório, para o histórico do programa ficar visível.
