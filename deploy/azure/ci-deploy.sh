#!/usr/bin/env bash
# Forced command for the CI/CD deploy key. In ~/.ssh/authorized_keys on the server:
#   restrict,command="bash /home/azureuser/Drishti/deploy/azure/ci-deploy.sh" ssh-ed25519 AAAA... drishti-ci
# Whatever the client asks to run arrives in SSH_ORIGINAL_COMMAND; only these actions are allowed.
set -euo pipefail
DIR="$HOME/Drishti/deploy/azure"

case "${SSH_ORIGINAL_COMMAND:-}" in
  deploy)
    # Pull the latest main, rebuild and restart the containers.
    exec bash "$DIR/update.sh"
    ;;
  upload-apk)
    # The APK arrives on stdin; publish it at https://<host>/download/Drishti.apk atomically.
    mkdir -p "$DIR/downloads"
    part="$DIR/downloads/.Drishti.apk.part"
    cat > "$part"
    if [ "$(head -c 2 "$part")" != "PK" ] || [ "$(stat -c %s "$part")" -lt 1000000 ]; then
      rm -f "$part"; echo "rejected: not an APK" >&2; exit 1
    fi
    mv -f "$part" "$DIR/downloads/Drishti.apk"
    sha256sum "$DIR/downloads/Drishti.apk"
    ;;
  *)
    echo "allowed commands: deploy | upload-apk" >&2
    exit 1
    ;;
esac
