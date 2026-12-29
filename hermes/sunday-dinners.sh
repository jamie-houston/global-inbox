#!/usr/bin/env bash
# Sunday morning cron (no LLM): file the week's dinner card (meals.py, the meal planner's first plan).
# The cron runs scripts with no arguments, so this wrapper picks the subcommand.
exec /home/hermes/.hermes/hermes-agent/venv/bin/python /home/hermes/.hermes/scripts/meals.py propose
