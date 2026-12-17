import makeWASocket, {
  DisconnectReason,
  useMultiFileAuthState,
} from '@whiskeysockets/baileys';
import pino from 'pino';
import { config } from './config.js';

export async function startWhatsApp({ onState, onMessage, logger = pino() }) {
  const { state, saveCreds } = await useMultiFileAuthState(config.authDir);
  const sock = makeWASocket({
    auth: state,
    logger: logger.child({ component: 'baileys' }),
    printQRInTerminal: true,
    markOnlineOnConnect: false,
    syncFullHistory: false,
  });

  sock.ev.on('creds.update', saveCreds);
  sock.ev.on('connection.update', ({ connection, lastDisconnect }) => {
    if (connection) onState(connection);
    if (connection === 'close') {
      const code = lastDisconnect?.error?.output?.statusCode;
      if (code !== DisconnectReason.loggedOut) {
        logger.warn('WhatsApp disconnected; process supervisor should restart gateway');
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
          message_id: message.key.id || crypto.randomUUID(),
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
