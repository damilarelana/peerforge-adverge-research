# deploy/Dockerfile — a documented container recipe (UX-audit GAP-UI-09).
#
# This is a recipe, not a product dependency: nothing in adverge/, gui/ or
# peerforge/ imports it, and the shipped build has no container step. Build it
# from the repository root:
#
#   docker build -f deploy/Dockerfile -t peerforge-adverge-research:9.10 .
#
# The image runs the same stdlib router the tree runs, as an unprivileged user,
# with one writable state volume at /state. There is no build stage and no
# Python package to install: the product is standard-library only.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ADVERGE_CONFIG=/state/config.json \
    ADVERGE_STATE_DIR=/state/state

# The console reads its files relative to the tree and writes its state under
# the working directory, so the process gets one writable directory and the
# code stays read-only.
WORKDIR /opt/peerforge-adverge-research

COPY . /opt/peerforge-adverge-research

RUN groupadd --system --gid 10001 peerforge \
    && useradd --system --uid 10001 --gid peerforge --no-create-home peerforge \
    && mkdir -p /state/tasks /state/references /state/state \
    && chown -R peerforge:peerforge /state \
    && chmod -R a+rX /opt/peerforge-adverge-research

WORKDIR /state
USER 10001:10001

EXPOSE 8593

# GET /api/v3/deployment/status is the shipped read route: 200 and
# payload.healthy == true is the healthy answer this image asserts.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python3 -c "import json, urllib.request; \
r = urllib.request.urlopen('http://127.0.0.1:8593/api/v3/deployment/status', timeout=4); \
body = json.load(r); assert r.status == 200 and body.get('payload', {}).get('healthy') is True"

# Loopback by default. A deployment that puts a trusted reverse proxy in front
# may add --allow-remote-bind, but the console has no network authentication of
# its own; the default stays 127.0.0.1 unless the operator says otherwise.
CMD ["python3", "-m", "gui.backend.main"]
