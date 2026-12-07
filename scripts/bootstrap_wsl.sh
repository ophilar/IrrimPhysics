#!/usr/bin/env bash
set -euo pipefail

if ! command -v apt-get >/dev/null 2>&1; then
  echo "This bootstrap currently targets Ubuntu/Debian under WSL2." >&2
  exit 2
fi

sudo apt-get update
sudo apt-get install -y \
  build-essential \
  cmake \
  python3 \
  python3-pip \
  python3-venv \
  gfortran \
  openmpi-bin \
  libopenmpi-dev \
  libnetcdf-dev \
  libnetcdff-dev \
  netcdf-bin \
  git \
  curl \
  wget \
  unzip

echo "WSL scientific build dependencies installed."
echo "AGNI additionally requires Julia; install current Julia/juliaup before using agni mode."
