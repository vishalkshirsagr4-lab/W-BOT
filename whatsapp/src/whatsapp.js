import makeWASocket, {
  DisconnectReason,
  useMultiFileAuthState,
  fetchLatestWaWebVersion,
} from '@whiskeysockets/baileys';
import { randomUUID } from 'node:crypto';
import pino from 'pino';
import qrcode from 'qrcode-terminal';
import { config } from './config.js';

let reconnectAttempts = 0;

export async function startWhatsApp({ onState, onMessage, logger = pino() }) {
  const { state, saveCreds } = await useMultiFileAuthState(config.authDir);
  const { version, isLatest } = await fetchLatestWaWebVersion();
  logger.info({ version, isLatest }, 'Using WhatsApp Web version');

  const sock = makeWASocket({
    version,
    auth: state,
    logger: logger.child({ component: 'baileys' }),
    markOnlineOnConnect: false,
    syncFullHistory: false,
  });

  let reminderTimer;
  let reconnectTimer;
  let reminderPollRunning = false;

  async function pollReminders() {
    if (reminderPollRunning) return;
    reminderPollRunning = true;
    try {
      const response = await fetch(`${config.backendUrl}/internal/reminders/due`, {
        headers: { 'x-service-token': config.serviceToken },
      });
      if (!response.ok) throw new Error(`Reminder poll failed: ${response.status}`);
      const { reminders = [] } = await response.json();
      for (const reminder of reminders) {
        let status = 'sent';
        let deliveryError = '';
        try {
          await sock.sendMessage(reminder.whatsapp_id, {
            text: `⏰ Reminder\n\n${reminder.body}`,
          });
        } catch (error) {
          status = 'failed';
          deliveryError = String(error?.message || error).slice(0, 500);
          logger.error({ err: error, reminderId: reminder.id, attempt: reminder.attempt }, 'Reminder delivery failed');
        }
        try {
          await fetch(`${config.backendUrl}/internal/reminders/${encodeURIComponent(reminder.id)}/ack`, {
            method: 'POST',
            headers: {
              'content-type': 'application/json',
              'x-service-token': config.serviceToken,
            },
            body: JSON.stringify({ status, error: deliveryError }),
          });
        } catch (error) {
          logger.error({ err: error, reminderId: reminder.id }, 'Reminder acknowledgement failed');
        }
      }
    } catch (error) {
      logger.warn({ err: error }, 'Reminder polling unavailable');
    } finally {
      reminderPollRunning = false;
    }
  }

  sock.ev.on('creds.update', saveCreds);
  sock.ev.on('connection.update', ({ connection, lastDisconnect, qr }) => {
    if (qr) {
      logger.info('Scan this QR code with WhatsApp:');
      qrcode.generate(qr, { small: true });
    }
    if (connection) onState(connection);
    if (connection === 'open') {
      reconnectAttempts = 0;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      reconnectTimer = undefined;
      if (!reminderTimer) {
        void pollReminders();
        reminderTimer = setInterval(() => void pollReminders(), 30000);
      }
    }
    if (connection === 'close') {
      if (reminderTimer) clearInterval(reminderTimer);
      reminderTimer = undefined;
      const code = lastDisconnect?.error?.output?.statusCode;
      if (code !== DisconnectReason.loggedOut) {
        reconnectAttempts += 1;
        const delay = Math.min(5000 * (2 ** Math.min(reconnectAttempts - 1, 4)), 60000);
        logger.warn({ delay, reconnectAttempts }, 'WhatsApp disconnected; scheduling reconnect');
        reconnectTimer = setTimeout(() => {
          startWhatsApp({ onState, onMessage, logger }).catch((error) => {
            logger.error({ err: error }, 'WhatsApp reconnect failed');
          });
        }, delay);
        reconnectTimer.unref?.();
      } else {
        logger.error('WhatsApp session logged out; remove local auth state and pair again');
      }
    }
  });

  sock.ev.on('messages.upsert', async ({ messages, type }) => {
    if (type !== 'notify') return;
    for (const message of messages) {
      if (!message.message || message.key.fromMe) continue;
      const chatId = message.key.remoteJid || '';
      const senderId = message.key.participant || chatId;
      const text = extractText(message.message);
      if (!text.trim()) continue;

      try {
        const result = await onMessage({
          message_id: message.key.id || randomUUID(),
          chat_id: chatId,
          sender_id: senderId,
          sender_name: message.pushName || '',
          text,
          is_group: chatId.endsWith('@g.us'),
        });
        if (result?.reply) {
          await sock.sendMessage(chatId, { text: result.reply }, { quoted: message });
        }
      } catch (error) {
        logger.error({ err: error }, 'Failed to process incoming message');
      }
    }
  });

  return sock;
}

function extractText(message) {
  const content = message.conversation
    || message.extendedTextMessage?.text
    || message.imageMessage?.caption
    || message.videoMessage?.caption
    || '';
  return String(content).slice(0, 12000);
}
