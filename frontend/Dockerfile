# Stage 1: Build LWC OSS static bundle
FROM node:20-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

ARG CRM_API_BASE_URL=/api/v1
ARG HOSPITAL_DISPLAY_NAME="Healthcare CRM"
ARG HOSPITAL_SHORT_NAME="Care CRM"

ENV NODE_ENV=production \
    CRM_API_BASE_URL=$CRM_API_BASE_URL \
    HOSPITAL_DISPLAY_NAME=$HOSPITAL_DISPLAY_NAME \
    HOSPITAL_SHORT_NAME=$HOSPITAL_SHORT_NAME

RUN npm run build

# Stage 2: Serve SPA & reverse-proxy /api/ to backend
FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD wget -qO- http://127.0.0.1/healthz || exit 1
