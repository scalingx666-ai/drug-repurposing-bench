FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources

RUN apt-get update && apt-get install -y --no-install-recommends \
        bash \
        curl \
        ca-certificates \
        git \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
        requests==2.32.3 \
        numpy==2.1.3 \
        pandas==2.2.3 \
        scipy==1.14.1 \
openpyxl==3.1.5 \
        scikit-learn==1.5.2 \
        statsmodels==0.14.4 \
        networkx==3.4.2 \
        matplotlib==3.9.2 \
        seaborn==0.13.2 \
        biopython==1.85 \
        rdkit==2024.9.6

# The codex CLI is baked in so agent setup does not need apt/npm at trial time
# (the sandbox allowlist blocks both, and fetching them per trial is slow).
RUN apt-get update && apt-get install -y --no-install-recommends \
        nodejs \
        npm \
        ripgrep \
    && npm config set registry https://registry.npmmirror.com && npm install -g @openai/codex@0.174.0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN mkdir -p /app/proof /app/data/raw /app/analysis/tables /app/analysis/figures /app/analysis/logs
RUN useradd --create-home --uid 1000 agent && chown -R agent:agent /app
USER agent

CMD ["sleep", "infinity"]
