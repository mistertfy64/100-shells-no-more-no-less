#!/bin/bash
mkdir output

for step in {1..2}; do
	uv run "scripts/setup/$step/main.py"
done
