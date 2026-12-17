import 'dotenv/config';

function required(name) {
  const value = process.env[name];
  if (!value) throw new Error(`Missing required environment variable: ${name}`);
  return value;
}

export const config = {
  port: Number(process.env.WHATSAPP_PORT || 3001),
  backendUrl: process.env.BACKEND_URL || 'http://127.0.0.1:8000',
  serviceToken: required('SERVICE_TOKEN'),
  authDir: process.env.BAILEYS_AUTH_DIR || './.baileys_auth',
};
