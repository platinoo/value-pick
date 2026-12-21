#!/bin/sh
# Run after changing the apps (docs/index.html or docs/stocks/index.html) so phones reload to the new version.
V=$(date -u +%Y%m%d%H%M%S)
for f in docs/index.html docs/stocks/index.html; do
  [ -f "$f" ] && sed -i.bak -E "s/const APP_VERSION = \"[0-9A-Za-z_]+\"/const APP_VERSION = \"$V\"/" "$f" && rm -f "$f.bak"
done
echo "$V" > docs/version.txt
echo "app version $V"
