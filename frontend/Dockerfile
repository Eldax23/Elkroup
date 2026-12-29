FROM node:22-alpine AS build

WORKDIR /app

# installed before copying the code , so code changes don't reinstall everything
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY . .
RUN npm run build


# only the built files are in the final image , and nginx runs as a normal user
FROM nginxinc/nginx-unprivileged:1-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080
