import express from 'express';
import pino from 'pino';
import { config } from './config.js';
import { startWhatsApp } from './whatsapp.js';

const app = express();
const logger = pino({ level: process.env.LOG_LEVEL || 'info' });
app.disable('x-powered-by');
app.use(express.json({ limit: '32kb' }));

let connectionState = 'starting';

app.get('/health', (_req, res) => {
  res.json({ status: 'ok', whatsapp: connectionState });
});

const server = app.listen(config.port, '0.0.0.0', async () => {
  logger.info({ port: config.port }, 'WhatsApp gateway listening');
  try {
    await startWhatsApp({
      onState: (state) => { connectionState = state; },
      onMessage: async (message) => {
        const response = await fetch(`${config.backendUrl}/internal/message`, {
          method: 'POST',
          headers: {
            'content-type': 'application/json',
            'x-service-token': config.serviceToken,
          },
          body: JSON.stringify(message),
        });
        if (!response.ok) logger.warn({ status: response.status }, 'Backend rejected message');
        return response.ok ? response.json() : null;
      },
      logger,
    });
  } catch (error) {
    logger.error({ err: error }, 'WhatsApp startup failed');
    // Close the HTTP listener so Docker can observe the non-zero exit and restart the container.
    server.close(() => {
      process.exitCode = 1;
    });
  }
});
