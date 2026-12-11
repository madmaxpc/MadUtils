# MadUtils 2.0

Utilitário de mesa, em português, para quem cuida de uma rede pequena e quer ver o estado dela numa janela. Ele mostra quem responde, quais portas comuns estão abertas e se um endereço responde ao ping.

A janela é um painel escuro. O título é MadUtils 2.0. No topo, fichas descrevem esta máquina. As abas são Ativos, Portas e Ping.

O programa observa. Não entra em serviço, não testa senha e não corrige o que encontra. Este repositório guarda o que ele faz hoje.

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

O botão **Varrer a rede** percorre a sub-rede e mostra o andamento, como "42 de 254". Em seguida resolve os nomes de quem respondeu. O nome DNS é uma consulta reversa. O nome anunciado é o que o aparelho responde por mDNS. Nenhum dos dois prova a identidade do aparelho, e nenhum dos dois é enviado a um comando.

A varredura aceita no máximo 1024 endereços. Uma rede maior é recusada antes de qualquer ping. O endereço de rede e o de broadcast não entram na lista.

A tabela tem as colunas Endereço IP, Estado, Visto em, Tempo, Rótulo, Nome DNS, Nome anunciado e MAC.

O endereço deste computador leva a marca "esta máquina". O estado continua o da varredura, então na primeira leitura ele pode aparecer como novo. A marca não entra no rótulo. **Copiar leitura** e **Gravar leitura** guardam o endereço só com o IP.

Tempo é a resposta deste único ping da varredura. Quem não respondeu agora mostra "—". A aba Ping continua medindo um endereço com quatro pacotes.

Nome anunciado fica vazio quando o aparelho não responde ao anúncio. Quem ficou ausente conserva o último nome anunciado, como conserva o nome DNS e o MAC.

Visto em é o horário da última resposta daquele endereço. Quem ficou ausente conserva o horário da leitura em que ainda respondia. Uma leitura gravada antes desta coluna mostra "—" até o endereço responder de novo.

O estado compara com a leitura anterior, gravada neste usuário:

| Estado | Significado |
| --- | --- |
| — | Ainda não havia leitura anterior |
| Novo | Respondeu agora e não estava na leitura anterior |
| Presente | Já estava na leitura anterior e respondeu de novo |
| Ausente | Estava na leitura anterior e não respondeu agora |
| MAC trocado | Respondeu de novo, e o MAC lido agora é outro |

Quem ficou ausente continua na lista, com o nome e o MAC lembrados. A primeira varredura bem-sucedida registra a leitura. As seguintes dizem quantos endereços responderam e quantos estão novos, presentes ou ausentes. O resumo só cita MAC trocado quando isso acontece.

O MAC trocado aparece quando os dois valores foram lidos e diferem. Um MAC que ainda não tinha sido visto, ou que desta vez não veio, continua como Presente.

Se nessa leitura alguém é novo, ficou ausente ou trocou de MAC, a janela avisa o nome de cada um. O aviso usa o rótulo, quando existe, e o endereço. No MAC trocado, ele também mostra o valor anterior e o atual. Se a lista passa de oito, o resto entra como "e mais". Sem mudança, o aviso não aparece. A primeira leitura também não avisa. **Copiar leitura** inclui esse aviso.

**Mostrar** escolhe o que fica na tabela: Todos, Novos, Ausentes ou Com rótulo. Presentes e quem trocou de MAC aparecem em Todos. O resumo, o aviso, **Copiar leitura** e **Gravar leitura** continuam com a lista inteira. A varredura seguinte também compara a lista inteira. Com o endereço de Portas em branco, o exame segue usando quem respondeu, mesmo com a tabela em Ausentes.

O rótulo é um nome dado por quem usa o programa. Tem até 40 letras, números, espaços ou hífens. **Gravar rótulo** com o campo vazio retira o rótulo. Ele não é um nome DNS e não é enviado a nenhum comando.

**Exportar rótulos** grava esses nomes num arquivo JSON. O nome sugerido traz a data e a hora. Sem rótulos, o botão avisa e não cria arquivo. Cancelar a janela encerra sem gravar.

**Importar rótulos** lê um arquivo desses. No mesmo endereço, vale o rótulo do arquivo. Rótulos locais de outros endereços continuam. Um arquivo vazio ou inválido deixa os rótulos atuais como estão. A tabela passa a mostrar os nomes importados, e o mesmo vale ao lado dos campos de Portas e de Ping.

Um duplo clique copia o endereço para Portas e para Ping. Se houver rótulo, ele aparece ao lado desses campos.

**Copiar leitura** leva para a área de transferência a frase de resumo e a tabela, separada por tabulações. Antes de uma varredura concluída, o botão avisa que não há leitura e não altera a área de transferência. Durante a cópia o botão mostra "Copiada" por um instante. Em Portas o botão faz o mesmo, inclui a linha de uma porta fechada examinada sozinha e, quando houver, o aviso do que abriu ou fechou.

**Gravar leitura**, nas abas Ativos e Portas, grava esse mesmo texto num arquivo. O nome sugerido traz a data e a hora, para a observação poder ser guardada e aberta depois. Sem leitura concluída, o botão avisa e não cria arquivo. Cancelar a janela encerra sem gravar. O botão mostra "Gravada" por um instante.

## Portas

**Examinar portas** testa a lista fixa abaixo, por conexão TCP, e ignora o campo Porta. Com o endereço em branco, o teste usa os endereços da última varredura que não estão ausentes. Com um endereço escrito, testa só esse endereço, desde que ele esteja na sub-rede atual. A lista mostra as portas que responderam e as que fecharam desde a leitura anterior.

**Examinar porta** testa só o número escrito, de 1 a 65535, nos mesmos endereços. A linha entra na tabela mesmo quando a porta está fechada: a exposição fica "—" e a nota diz "Sem resposta."

Cada linha traz Endereço, Porta, Estado, Mudança, Serviço, Exposição e Nota. Aberta aparece em verde e Fechada em vermelho. Mudança compara esta leitura com a anterior, gravada neste usuário. Abriu e Fechou marcam a diferença. A primeira vez que aquela porta é examinada naquele endereço fica "—", e o mesmo vale quando o estado não mudou. O exame grava também as portas fechadas que testou, mesmo as que não entram na lista, para a próxima leitura poder dizer Abriu. Endereços e portas que este exame não testou continuam como estavam. Se algo abriu ou fechou, a janela avisa, com o rótulo quando existe. Se a lista passa de oito, o resto entra como "e mais". **Copiar leitura** inclui esse aviso.

A exposição é Alta, Média ou Baixa. Uma porta aberta fora do catálogo entra como "Não identificado", exposição Média. A nota descreve a exposição. O programa não envia comando ao serviço.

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

## Ping

**Medir** envia quatro pacotes para um endereço IPv4, IPv6 ou um nome, dentro ou fora da rede. Os quatro resultados permanecem na tela. A última linha, "Leitura:", diz quantos voltaram, a perda e o tempo mínimo, médio e máximo. Se o nome não resolver, fica a mensagem do ping, sem essa linha. **Repetir** mede de novo o que está no campo. Os dois botões ficam desligados enquanto a medição corre.

## O que fica neste computador

Três arquivos, na pasta de configuração do usuário que abriu o programa:

| Arquivo | Conteúdo |
| --- | --- |
| `~/.config/madutils/apelidos.json` | Rótulos, um por endereço |
| `~/.config/madutils/varredura.json` | A última varredura que teve resposta |
| `~/.config/madutils/portas.json` | A última leitura de cada porta examinada |

Eles não entram neste repositório. Outro usuário, com a própria cópia do programa, grava os arquivos na própria pasta e não vê os desta conta. **Exportar rótulos** grava uma cópia à parte, no lugar escolhido. **Importar rótulos** atualiza os rótulos desta conta.

## Instalação

Os aplicativos prontos ficam em `dist/` e o cache da montagem em `.pack-cache/`. Os dois ficam de fora do Git: o pacote compactado do Arch ultrapassa o tamanho de arquivo aceito pelo GitHub. Para gerá-los, na pasta do código:

```bash
python3 empacotar.py
```

A montagem baixa o ambiente do Windows, instala o PyInstaller do Arch na primeira vez e pode levar alguns minutos. Ela produz `dist/MadUtils-2.0-archlinux-x64.tar.gz` e `dist/MadUtils-2.0-windows-x64.zip`.

### Linux, a partir do código

1. Instale Python 3, GTK 3, PyGObject e os comandos `ping` e `ip`. No Arch Linux:

```bash
sudo pacman -S python gtk3 python-gobject iputils iproute2
```

No Debian e no Ubuntu os pacotes correspondentes são `python3`, `python3-gi`, `gir1.2-gtk-3.0`, `iputils-ping` e `iproute2`. No Fedora: `python3`, `python3-gobject`, `gtk3`, `iputils` e `iproute`.

2. Obtenha esta pasta e abra o programa:

```bash
git clone https://github.com/madmaxpc/MadUtils.git
cd MadUtils
python3 madutils.py
```

### Arch Linux x64

1. Baixe o código em https://github.com/madmaxpc/MadUtils e entre na pasta criada:

```bash
git clone https://github.com/madmaxpc/MadUtils.git
cd MadUtils
```

2. Na pasta do código, gere o aplicativo e entre nele:

```bash
python3 empacotar.py
cd dist/MadUtils-2.0-archlinux-x64
```

Se o que você tem é só o arquivo compactado, extraia e entre na pasta criada:

```bash
tar -xzf MadUtils-2.0-archlinux-x64.tar.gz
cd MadUtils-2.0-archlinux-x64
```

3. Execute o programa:

```bash
./MadUtils
```

Esse aplicativo é para Arch Linux x64. Os comandos `ping` e `ip` continuam sendo os do sistema.

### Windows x64

1. Copie `dist/MadUtils-2.0-windows-x64.zip` para o computador Windows.
2. Clique com o botão direito no zip e escolha extrair tudo.
3. Abra a pasta `MadUtils-2.0-windows-x64` e, nela, `MadUtils.exe`.

Não há um instalador separado. O Python e o GTK já vêm nessa pasta. O ping usa o comando do próprio Windows. Se a janela não abrir, o motivo fica em `madutils.log`, na mesma pasta do executável.
