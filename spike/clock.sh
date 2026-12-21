#!/bin/bash
# Big seconds.hundredths clock for timing the delay.
while :; do printf '\033[H\033[2J\n\n     %s\n' "$(date +%S.%2N)"; sleep 0.01; done
