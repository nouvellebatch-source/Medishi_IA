FROM node:24-alpine
WORKDIR /app
COPY package*.json ./
RUN npm ci --omit=dev --ignore-scripts
COPY server.js relay.js ./
USER node
ENV HOST=0.0.0.0 PORT=8010
EXPOSE 8010
CMD ["node", "server.js"]
