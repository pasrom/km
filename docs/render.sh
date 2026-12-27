#!/usr/bin/env bash
# Renders the README pictures: each docs/<name>.html to <name>-light.png and <name>-dark.png, 1600x1000.
# Needs Node. Run it after a change to a page and commit the images with it. Fonts differ between
# systems, so look at the result; CI does not compare the images.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
pw=playwright@1.66.1
npx -y "$pw" install chromium-headless-shell
for page in *.html; do
  for scheme in light dark; do
    npx -y "$pw" screenshot --browser chromium --viewport-size 1600,1000 --color-scheme "$scheme" \
      "file://$PWD/$page" "${page%.html}-$scheme.png"
  done
done
