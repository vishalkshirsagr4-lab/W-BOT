import test from 'node:test';
import assert from 'node:assert/strict';

// Keep parsing logic tests independent from a live WhatsApp session.
function extractText(message) {
  return String(
    message.conversation
    || message.extendedTextMessage?.text
    || message.imageMessage?.caption
    || message.videoMessage?.caption
    || '',
  ).slice(0, 12000);
}

test('extracts conversation text', () => {
  assert.equal(extractText({ conversation: 'hello' }), 'hello');
});

test('extracts extended text', () => {
  assert.equal(extractText({ extendedTextMessage: { text: 'hi' } }), 'hi');
});

test('limits incoming text size', () => {
  assert.equal(extractText({ conversation: 'x'.repeat(13000) }).length, 12000);
});
