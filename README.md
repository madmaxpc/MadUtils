# MadUtils

Utilitário de mesa, em português, para olhar a rede de casa. Ele mostra a rede em que a máquina está, quem responde nela, quais portas comuns estão abertas e se um endereço responde ao ping.

A janela é um painel escuro. Os dados desta máquina ficam em fichas no topo. As abas são Ativos, Portas e Ping.

Este repositório é o registro público do desenvolvimento. O programa já é usado no dia a dia; o GitHub guarda o que ele faz hoje e o limite que ele não atravessa.

## Para quem é

Para quem cuida de uma rede pequena e quer ver o estado dela numa janela, sem montar um comando a cada consulta.

## O que o programa faz

A tela inicial informa a máquina em que o MadUtils está aberto:

- a rede IPv4 local
- o endereço desta máquina
- a interface de rede
- o gateway
- o servidor DNS: no Linux, lido de `/etc/resolv.conf`; no Windows, lido do adaptador de rede
- se esta máquina alcança a internet, com um ping para 1.1.1.1

Há três sessões:

| Sessão | O que faz |
| --- | --- |
| Ativos | Varre a sub-rede e mostra o andamento, como 42 de 254. Recusa uma rede com mais de 1024 endereços. Depois lista o endereço, o estado, o rótulo, o nome DNS e o MAC. O estado compara com a leitura anterior: Novo, Presente ou Ausente. O rótulo fica gravado neste computador. |
| Portas | Examina as portas mais comuns e descreve a exposição de cada uma que responde. A coluna Estado diz se a porta está aberta ou fechada. O campo Porta examina só o número escrito, ainda na rede local. |
| Ping | Mede quatro pacotes para um endereço ou um nome, dentro ou fora da rede. A leitura final traz perda e tempo mínimo, médio e máximo. Repetir refaz a medição. |

Um duplo clique num endereço leva o IP para Portas e para Ping, com o rótulo ao lado. O botão Copiar leitura, em Ativos e em Portas, leva a lista da tela para a área de transferência.

Ativos e Portas só aceitam endereços da sub-rede atual. Ping aceita IPv4, IPv6 ou um nome em qualquer lugar.

## O que ele não faz

O MadUtils observa. Ele não entra em serviço, não testa senha e não corrige o que encontra. O texto da sessão Portas descreve a exposição; não é um relatório de invasão.

A busca de portas não sai da rede local.

## Como executar

A versão deste código é a 2.0. No Arch Linux é preciso Python 3, GTK 3, PyGObject e os comandos `ping` e `ip`.

```bash
python3 madutils.py
```

Na área de trabalho, o atalho se chama MadUtils.

Os dois aplicativos da build 2.0 ficam em `dist/`, depois de `python3 empacotar.py`:

| Aplicativo | Onde está | Como abre |
| --- | --- | --- |
| Arch Linux x64 | `dist/MadUtils-2.0-archlinux-x64/` | `./MadUtils` |
| Windows x64 | `dist/MadUtils-2.0-windows-x64.zip` | `MadUtils.exe` |

No Windows o pacote já traz o Python e o GTK. O ping usa o comando do próprio Windows. Não é preciso instalar nada além de abrir o `MadUtils.exe`.

## Direção

O MadUtils continua como um programa de mesa claro: ver a rede local, entender o que está exposto e testar se um endereço responde. Cada mudança entra neste repositório, para o histórico do programa ficar visível.
