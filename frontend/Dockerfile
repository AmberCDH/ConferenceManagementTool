FROM node:24-bookworm-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
EXPOSE 5173
# Development-only image; Compose binds the source tree and exposes the port on 127.0.0.1.
# nosemgrep: dockerfile.security.missing-user.missing-user
CMD ["npm", "run", "dev"]
