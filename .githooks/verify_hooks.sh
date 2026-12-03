#!/bin/sh
# Prints whether the local guard is installed.
if [ "$(git config core.hooksPath)" = ".githooks" ]; then echo "OK: core.hooksPath=.githooks"; else echo "NOT INSTALLED: run 'make hooks'"; exit 1; fi
