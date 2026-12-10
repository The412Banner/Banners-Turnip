#!/usr/bin/env bash
# GitHub runner bug actions/runner-images#15501 (opened 2026-12-09): on some ubuntu-26.04 machines
# with image 20261207.23.1, /etc/apt/sources.list.d/ubuntu.sources is empty, so apt sees no Ubuntu
# archive and every install fails ("Unable to locate package ninja-build"; our runs 48576210621
# and 48578200055). Writing the deb822 source again fixes such a machine (workaround from the
# issue). Does nothing when the file is missing or has content. APT_SOURCES_FILE is for testing.
set -eu
f="${APT_SOURCES_FILE:-/etc/apt/sources.list.d/ubuntu.sources}"
{ [ -e "$f" ] && [ ! -s "$f" ]; } || exit 0

. /etc/os-release
c="${VERSION_CODENAME:?no VERSION_CODENAME in /etc/os-release}"
if [ -s /etc/apt/apt-mirrors.txt ]; then
	uri=mirror+file:/etc/apt/apt-mirrors.txt
else
	uri=http://archive.ubuntu.com/ubuntu/
fi
signed=""
for k in /usr/share/keyrings/ubuntu-archive-keyring.gpg /usr/share/keyrings/ubuntu-archive-keyring.pgp; do
	[ -f "$k" ] && { signed="Signed-By: $k"; break; }
done

echo "::warning::$f is empty on this runner (actions/runner-images#15501); writing the Ubuntu sources again ($c, $uri)"
sudo tee "$f" >/dev/null <<EOF
Types: deb
URIs: $uri
Suites: $c $c-updates $c-backports
Components: main universe restricted multiverse
$signed

Types: deb
URIs: http://security.ubuntu.com/ubuntu/
Suites: $c-security
Components: main universe restricted multiverse
$signed
EOF
