#!/usr/bin/env bash
# UserPromptSubmit hook for the Orchestrator: any message counts as "looked" (spec §5.3).
mkdir -p "$HOME/.hermes/state"
date -Is > "$HOME/.hermes/state/orchestrator-looked"
