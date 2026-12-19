# Frontend HOME CCTV CENTER: build React (Vite) lalu sajikan dengan nginx non-root.

FROM node:24-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.28-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY proxy-common.conf /etc/nginx/snippets/proxy-common.conf
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 8080
