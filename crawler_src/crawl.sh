#!/bin/bash

# Variables
crawl_modes="accept reject block"
path_to_sites="lists/site_list.csv"

# Setup
# source .venv/bin/activate
# pip install requirements.txt

# python3 crawl.py -m "accept" -l $path_to_sites
# python3 crawl.py -m "reject" -l $path_to_sites
# python3 crawl.py -m "block" -l $path_to_sites

# Run
for mode in $crawl_modes; do
    python3 crawl.py -m $mode -l $path_to_sites
done