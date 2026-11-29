FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# The base image ships a Yarn apt source whose signing key has expired, which makes
# `apt-get update` (and so the docker-in-docker feature install) fail. We don't need Yarn.
RUN grep -l yarnpkg /etc/apt/sources.list.d/* 2>/dev/null | xargs -r rm -f
