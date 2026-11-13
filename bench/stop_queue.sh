#!/usr/bin/env bash
# Stop any running benchmark queue (keeps completed result files).
pkill -f "run_s004.sh"
pkill -f "requeue_v5.sh"
pkill -f "bench/mix.sh"
pkill -f "bench/h2h.sh"
pkill -f "poker-agent play"
pkill -f "poker_agent_sdk.guest"
sleep 2
ps -eo args | grep -c "poker-agent pla[y]"
