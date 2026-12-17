FROM node:22-bookworm-slim
ENV NODE_ENV=production
WORKDIR /app
COPY package*.json ./
RUN npm install --omit=dev
COPY src ./src
RUN mkdir -p /data/baileys
ENV BAILEYS_AUTH_DIR=/data/baileys
EXPOSE 3001
CMD ["npm", "start"]
