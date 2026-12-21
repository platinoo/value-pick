#!/bin/sh
# Run after changing docs/index.html so phones reload to the new version.
V=$(date -u +%Y%m%d%H%M%S)
sed -i.bak -E "s/const APP_VERSION = \"[0-9A-Za-z_]+\"/const APP_VERSION = \"$V\"/" docs/index.html && rm -f docs/index.html.bak
echo "$V" > docs/version.txt
echo "app version $V"
