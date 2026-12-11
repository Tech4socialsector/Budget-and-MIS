// Transparently decrypts budget_mis API responses wrapped by
// budget_mis.api.response_crypto.encrypted_response /
// encrypted_response_if_direct_call, mirroring the Desk-side decrypt bundle
// at budget_mis/public/js/response_decrypt.bundle.js (same key, same
// AES-GCM envelope shape) so this Vue app's calls work the same way the
// Desk's frappe.call() calls already do.
//
// This only obfuscates the Network tab; it is not real secrecy. The key is not
// in this bundle: it is fetched once per page load (login required) from
// budget_mis.api.response_crypto.get_response_key. See api/response_crypto.py.
import { call as frappeCall } from 'frappe-ui'

function hexToBytes(hex) {
  const bytes = new Uint8Array(hex.length / 2)
  for (let i = 0; i < bytes.length; i++) {
    bytes[i] = parseInt(hex.substr(i * 2, 2), 16)
  }
  return bytes
}

function base64ToBytes(b64) {
  const bin = atob(b64)
  const bytes = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i)
  }
  return bytes
}

// crypto.subtle is only exposed by browsers in a "secure context" (HTTPS,
// or localhost) - opening this app over plain http:// at a LAN IP (e.g.
// http://10.1.3.172:8008) leaves it undefined. A top-level
// crypto.subtle.importKey() call here would then throw at MODULE LOAD
// TIME, before any component using this file's call() even mounts - so
// this is deferred into a lazily-created promise instead, so a page that
// never receives an encrypted response never touches crypto.subtle.
let cryptoKeyPromise = null
async function getCryptoKey() {
  if (!crypto?.subtle?.importKey) {
    throw new Error('crypto.subtle is unavailable (insecure context) - cannot decrypt an encrypted response')
  }
  if (!cryptoKeyPromise) {
    cryptoKeyPromise = frappeCall('budget_mis.api.response_crypto.get_response_key')
      .then((keyHex) =>
        crypto.subtle.importKey('raw', hexToBytes(keyHex), { name: 'AES-GCM' }, false, ['decrypt']),
      )
      .catch((e) => {
        cryptoKeyPromise = null // retry on the next encrypted response
        throw e
      })
  }
  return cryptoKeyPromise
}

function isEncryptedEnvelope(value) {
  return (
    !!value &&
    typeof value === 'object' &&
    value.__enc__ === true &&
    typeof value.iv === 'string' &&
    typeof value.data === 'string'
  )
}

async function decryptWith(key, envelope) {
  const plaintextBuf = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv: base64ToBytes(envelope.iv) },
    key,
    base64ToBytes(envelope.data),
  )
  return JSON.parse(new TextDecoder().decode(plaintextBuf))
}

async function decryptEnvelope(envelope) {
  try {
    return await decryptWith(await getCryptoKey(), envelope)
  } catch (e) {
    // The key is bound to the login session: after a re-login in this same page the
    // cached key is stale, so fetch a fresh one and retry once.
    cryptoKeyPromise = null
    return decryptWith(await getCryptoKey(), envelope)
  }
}

// Drop-in replacement for frappe-ui's call() - resolves to the same shape
// (the decoded `message`), just decrypting first when the response is one
// of budget_mis's AES-GCM envelopes. Falls through untouched for plain
// (unencrypted / testing-mode / core Frappe) responses.
export async function call(method, args, options) {
  const result = await frappeCall(method, args, options)
  if (isEncryptedEnvelope(result)) {
    return decryptEnvelope(result)
  }
  return result
}
