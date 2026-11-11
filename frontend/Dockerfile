# syntax=docker/dockerfile:1
#
# Bitrex frontend image (Next.js).
#
# Build from the repository root:
#     docker build -t bitrex-frontend ./frontend
#
# IMPORTANT — `NEXT_PUBLIC_*` values are compiled into the browser bundle at BUILD time, not read at
# run time. `NEXT_PUBLIC_API_BASE_URL` must therefore be a URL the *browser* can reach, and changing
# it requires rebuilding the image. It cannot be supplied by a runtime environment variable.
#
# This project has no `next.config` and does not use `output: "standalone"`, so the image ships the
# built `.next` directory and runs `next start`.

FROM node:22-alpine AS deps
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS builder
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Baked into the client bundle — see the note above.
ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api
ARG NEXT_PUBLIC_DATA_MODE=api
ARG NEXT_PUBLIC_ALLOW_MOCK=false
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL} \
    NEXT_PUBLIC_DATA_MODE=${NEXT_PUBLIC_DATA_MODE} \
    NEXT_PUBLIC_ALLOW_MOCK=${NEXT_PUBLIC_ALLOW_MOCK}

RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1

RUN addgroup --system --gid 1001 nodejs \
    && adduser --system --uid 1001 --ingroup nodejs nextjs

COPY --from=builder --chown=nextjs:nodejs /app/package.json ./package.json
COPY --from=builder --chown=nextjs:nodejs /app/node_modules ./node_modules
COPY --from=builder --chown=nextjs:nodejs /app/.next ./.next
COPY --from=builder --chown=nextjs:nodejs /app/public ./public

USER nextjs

EXPOSE 3000

# Bind explicitly: `next start` does not consistently honour HOSTNAME, and a server bound to
# 127.0.0.1 would be unreachable from outside the container.
CMD ["npm", "run", "start", "--", "-H", "0.0.0.0", "-p", "3000"]
