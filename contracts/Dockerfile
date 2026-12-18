# One-shot LoanNote deploy for the local stack (US-341). Used by the `deploy` service in
# docker-compose.yml: waits for anvil, deploys, writes deployments/local.json, then exits.
FROM node:22-bookworm-slim
WORKDIR /contracts
COPY package.json package-lock.json ./
RUN npm ci
COPY hardhat.config.js ./
COPY contracts ./contracts
COPY scripts ./scripts
# Compile at build time (downloads solc once), so the deploy itself is fast and offline.
RUN npx hardhat compile
# deployments/ is a bind mount; make the file writable for the host user too, so a later
# `npm run deploy:local` on the host can overwrite it.
CMD ["sh", "-c", "npx hardhat run scripts/deploy.js --network anvil && chmod a+rw deployments/local.json"]
