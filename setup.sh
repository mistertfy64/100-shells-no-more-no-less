#!/bin/bash
for step in {1..2}; do
	python3 -u "scripts/setup/$step/main.py"
done
