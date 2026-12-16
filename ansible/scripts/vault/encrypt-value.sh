#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  cat <<'EOF'
Usage:
  encrypt-value.sh <yaml_key>

Examples:
  encrypt-value.sh internal_dns_zone

The value is requested privately and passed to Ansible Vault on standard input.
This prints an inline !vault YAML fragment ready to paste into a vars file.
For nested mappings, pass the leaf key name and paste the result under the
parent mapping with the correct indentation.
EOF
  exit 1
fi

key="$1"
read -r -s -p "Value: " value </dev/tty
printf '\n' >&2

printf '%s' "$value" | ansible-vault encrypt_string --stdin-name "$key"
