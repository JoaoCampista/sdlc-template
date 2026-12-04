#!/usr/bin/env bash
# UserPromptSubmit: as pendências abertas (documentos de cima, desenho de tela e de arquitetura, IaC sem apply,
# reconciliação) vão ao agente a cada pedido. Só lembra: nunca bloqueia o pedido do humano.
command -v python3 >/dev/null || { echo 'Python 3 ausente: lembrete de pendências não rodou' >&2; echo '{}'; exit 0; }
python3 "$(dirname "$0")/team.py" prompt-reminder || { echo 'Lembrete de pendências falhou; o pedido segue' >&2; echo '{}'; }
exit 0
