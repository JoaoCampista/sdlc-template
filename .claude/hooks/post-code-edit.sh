#!/usr/bin/env bash
# PostToolUse: o formatador ou o lint do projeto (.claude/harness.json, post_edit) no arquivo de código editado.
# Só avisa: nunca bloqueia a edição, que já aconteceu. Inerte sem configuração.
command -v python3 >/dev/null || { echo 'Python 3 ausente: adaptador pós-edição não rodou' >&2; echo '{}'; exit 0; }
python3 "$(dirname "$0")/post_code_edit.py" || { echo 'Adaptador pós-edição falhou; a edição segue' >&2; echo '{}'; }
exit 0
