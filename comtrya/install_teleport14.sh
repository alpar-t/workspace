#!/usr/bin/env bash
set -e

if which teleport > /dev/null ; then
 echo "Teleport allready installed"
 exit 0
fi

ARCH=$(uname -m)
if [[ "$ARCH" == "arm64" ]]; then
  PLATFORM="darwin-arm64"
else
  PLATFORM="darwin-amd64"
fi

VERSION="14.3.3"
FILENAME="teleport-v$VERSION-$PLATFORM-bin.tar.gz"

mkdir -p /tmp/teleport 
cd /tmp/teleport

curl -L "https://get.gravitational.com/$FILENAME" -o teleport14.tar.gz
tar -xzf teleport14.tar.gz
sudo ./teleport/install

cd -

rm -rf /tmp/teleport

