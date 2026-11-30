#!/usr/bin/env bash
# One-time (and repeatable) setup of a fresh Ubuntu VM for Drishti.
# Run on the VM:  bash setup.sh
# Then put the .env in ~/Drishti/deploy/azure and run update.sh.
set -euo pipefail

# 2 GB swap: the B1s VM has 1 GB RAM, and building the image needs headroom.
if ! swapon --show | grep -q /swapfile; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile >/dev/null
  sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

# Docker (starts on boot) and git.
if ! command -v docker >/dev/null; then
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker.io docker-compose-v2 git >/dev/null
  sudo systemctl enable --now docker
  sudo usermod -aG docker "$USER"
fi

# Azure drops full-size packets from Docker's bridge network (TLS from containers hangs),
# so give Docker networks a 1400-byte MTU.
if [ ! -f /etc/docker/daemon.json ]; then
  echo '{ "mtu": 1400 }' | sudo tee /etc/docker/daemon.json >/dev/null
  sudo systemctl restart docker
fi

# The code (public repo).
if [ ! -d "$HOME/Drishti/.git" ]; then
  git clone -q https://github.com/jainamd05/Drishti.git "$HOME/Drishti"
fi

echo "setup done: $(docker --version), $(sudo docker compose version)"
