# MadUtils

Utilitário de mesa, em português, para olhar a rede de casa. Ele mostra a rede em que a máquina está, quem responde nela, quais portas comuns estão abertas e se um endereço responde ao ping.

Este repositório é o registro público do desenvolvimento. O programa já é usado no dia a dia; o GitHub guarda o que ele faz hoje e o limite que ele não atravessa.

## Para quem é

Para quem cuida de uma rede pequena e quer ver o estado dela numa janela, sem montar um comando a cada consulta.

## O que o programa faz

A tela inicial informa três coisas da máquina em que o MadUtils está aberto:

- a rede IPv4 local
- o endereço desta máquina
- o servidor DNS lido de `/etc/resolv.conf`

Há três sessões:

| Sessão | O que faz |
| --- | --- |
| Ativos | Percorre a sub-rede com ping, e mostra o IP, o nome e o MAC de quem responde. |
| Portas | Tenta conectar nas portas mais comuns e descreve o risco de aquela porta ficar acessível. |
| Ping | Envia quatro pacotes para um IP ou um nome, dentro ou fora da rede. |

Um duplo clique num ativo copia o endereço para Portas e para Ping.

Ativos e Portas só aceitam endereços da sub-rede atual. Ping aceita IPv4, IPv6 ou um nome em qualquer lugar.

## O que ele não faz

O MadUtils observa. Ele não entra em serviço, não testa senha e não corrige o que encontra. O texto da sessão Portas descreve a exposição; não é um relatório de invasão.

A busca de portas não sai da rede local.

## Como executar

É preciso Python 3, GTK 3, PyGObject e os comandos `ping` e `ip`.

```bash
python3 madutils.py
```

Na área de trabalho, o atalho se chama MadUtils.

## Direção

O MadUtils continua como um programa de mesa claro: ver a rede local, entender o que está exposto e testar se um endereço responde. Cada mudança entra neste repositório, para o histórico do programa ficar visível.
