# Build only the selected CLI. The build context is native/, never the dataset.
FROM node:24-bookworm AS base
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl unzip git python3 python3-numpy python3-scipy python3-pil \
    python3-opencv ffmpeg sox libsndfile1 python3-soundfile \
    && rm -rf /var/lib/apt/lists/*
RUN install -d -o node -g node /work
WORKDIR /work

FROM base AS qwen
ARG CLI_VERSION=0.31.0
RUN npm install -g "@qwen-code/qwen-code@$CLI_VERSION" && qwen --version
USER node

FROM base AS kimi
ARG CLI_VERSION=2.10.2
RUN npm install -g "@moonshot-ai/kimi-code@$CLI_VERSION" && kimi --version
USER node

FROM base AS minimax
ARG CLI_VERSION=0.9.2
RUN npm install -g "@minimax-ai/code@$CLI_VERSION" && mcode --version
USER node

FROM base AS deepseek
ARG CLI_VERSION=0.3.0-rc.4
RUN npm install -g "@deepseek-ai/dsh@$CLI_VERSION" && dsh --version
USER node

FROM base AS hy4
ARG CLI_VERSION=2.1.352
RUN npm install -g "@anthropic-ai/claude-code@$CLI_VERSION" && claude --version
USER node

FROM base AS gemini
USER node
ENV HOME=/home/node PATH=/home/node/.local/bin:$PATH
RUN curl -fsSL https://antigravity.google/cli/install.sh -o /tmp/install-agy.sh \
    && bash /tmp/install-agy.sh && agy --version

FROM base AS glm-build
ARG ZCODE_REF=82a618d43999f50b22115cfba5d602ec2c6b9e8b
WORKDIR /opt/zcode
RUN git init && git fetch --depth 1 https://github.com/zai-org/ZCode.git "$ZCODE_REF" && git checkout --detach FETCH_HEAD \
    && npm install -g pnpm@10.33.2 && CI=true ELECTRON_SKIP_BINARY_DOWNLOAD=1 pnpm install --frozen-lockfile \
    && CI=true pnpm --filter '@zcode/cli...' build

FROM base AS glm
COPY --from=glm-build /opt/zcode /opt/zcode
RUN printf '%s\n' '#!/bin/sh' 'exec node /opt/zcode/apps/zcode-cli/packages/cli/dist/zcode.cjs "$@"' \
    > /usr/local/bin/zcode && chmod 755 /usr/local/bin/zcode && zcode --version
USER node
