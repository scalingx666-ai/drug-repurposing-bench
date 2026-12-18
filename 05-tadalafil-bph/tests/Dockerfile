FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources

RUN apt-get update && apt-get install -y --no-install-recommends \
        bash \
        coreutils \
        util-linux \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# FreeHand is the agentic judge: the verifier hands it the declared
# artefacts (/app/proof, /app/analysis) and it opens them itself, then
# writes VERDICT.json. Pinned to the version used for reported scores.
RUN pip install --no-cache-dir freehand-ai==0.1.5

RUN mkdir -p /app /app/data/raw /tests /logs/verifier /logs/agent

WORKDIR /tests
COPY test.sh /tests/test.sh
COPY rubric.toml /tests/rubric.toml
COPY policy /tests/policy
COPY verify /tests/verify

RUN chmod 0755 /tests/test.sh
