# ---------- build the static site ----------
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Backend URL is baked in at build time, e.g. https://pytutor-api-xxxx.a.run.app
ARG VITE_API_URL=""
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# ---------- serve with nginx ----------
FROM nginx:1.29-alpine
# Cloud Run sends traffic to $PORT (8080). The official image runs envsubst on /etc/nginx/templates/*.template.
ENV PORT=8080
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
