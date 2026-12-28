#!/bin/sh
# Downloads the laboratory data of Sun et al. (CC BY 4.0, about 1 GB) into data/sun2021/ and checks the md5 sums.
set -eu
cd "$(dirname "$0")"; mkdir -p sun2021
while read -r url name sum; do
  case $name in *.csv) ;; *) continue ;; esac
  [ -f "sun2021/$name" ] || curl -fL -o "sun2021/$name" "$url"
  got=$( (md5sum "sun2021/$name" 2>/dev/null || md5 -r "sun2021/$name") | cut -d' ' -f1)
  [ "$got" = "$sum" ] && echo "ok $name" || { echo "checksum differs: $name"; exit 1; }
done < sun2021_files.txt
