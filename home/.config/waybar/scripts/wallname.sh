#!/bin/bash
wall=$(awww query | grep "image:" | sed 's/.*image: //')
name=$(basename "$wall")
echo "${name%.*}"
