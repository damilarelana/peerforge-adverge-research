#!/bin/sh
# PeerForge Adverge — hermes harness adapter (PART 320 §320.1).
#
# The round engine writes a prompt to the child's stdin. A harness CLI that takes
# its prompt as an argument needs an adapter, and this is that adapter: it reads
# stdin once and hands it to `hermes -z`. Extra flags can be supplied through
# HERMES_HARNESS_ARGS without editing this file.
#
# Nothing here reads a credential: the CLI resolves its own model and key.
set -eu
prompt=$(cat)
if [ -z "$prompt" ]; then
    echo "empty prompt on stdin" >&2
    exit 2
fi
exec hermes -z "$prompt" -t "" ${HERMES_HARNESS_ARGS:-}
