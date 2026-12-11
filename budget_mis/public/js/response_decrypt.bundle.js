// Transparently decrypts budget_mis API responses wrapped by
// budget_mis.api.response_crypto.encrypted_response, so existing
// frappe.call() callbacks across this app keep working unchanged.
//
// This only obfuscates the Network tab; it is not real secrecy. The key is
// NOT in this file: it is fetched once per page load from the login-gated
// budget_mis.api.response_crypto.get_response_key. See api/response_crypto.py.
(function () {
	"use strict";

	function hexToBytes(hex) {
		var bytes = new Uint8Array(hex.length / 2);
		for (var i = 0; i < bytes.length; i++) {
			bytes[i] = parseInt(hex.substr(i * 2, 2), 16);
		}
		return bytes;
	}

	function base64ToBytes(b64) {
		var bin = atob(b64);
		var bytes = new Uint8Array(bin.length);
		for (var i = 0; i < bin.length; i++) {
			bytes[i] = bin.charCodeAt(i);
		}
		return bytes;
	}

	// crypto.subtle is only exposed by browsers in a "secure context"
	// (HTTPS, or localhost) - opening this app over plain http:// at a LAN
	// IP (e.g. http://10.1.3.172:8008) leaves it undefined. A top-level
	// crypto.subtle.importKey() call here would throw the instant this
	// script loads on EVERY page (it's wired in via app_include_js), before
	// any frappe.call() even runs - so this is deferred into a lazily
	// created promise instead.
	var cryptoKeyPromise = null;
	function getCryptoKey() {
		if (!(window.crypto && window.crypto.subtle && window.crypto.subtle.importKey)) {
			return Promise.reject(new Error("crypto.subtle is unavailable (insecure context)"));
		}
		if (!cryptoKeyPromise) {
			cryptoKeyPromise = Promise.resolve(
				original_call.call(frappe, {
					method: "budget_mis.api.response_crypto.get_response_key",
					type: "GET",
				})
			)
				.then(function (r) {
					return crypto.subtle.importKey(
						"raw",
						hexToBytes(r.message),
						{ name: "AES-GCM" },
						false,
						["decrypt"]
					);
				})
				.catch(function (e) {
					cryptoKeyPromise = null; // retry on the next response
					throw e;
				});
		}
		return cryptoKeyPromise;
	}

	function isEncryptedEnvelope(value) {
		return (
			!!value &&
			typeof value === "object" &&
			value.__enc__ === true &&
			typeof value.iv === "string" &&
			typeof value.data === "string"
		);
	}

	async function decryptWith(key, envelope) {
		var plaintextBuf = await crypto.subtle.decrypt(
			{ name: "AES-GCM", iv: base64ToBytes(envelope.iv) },
			key,
			base64ToBytes(envelope.data)
		);
		return JSON.parse(new TextDecoder().decode(plaintextBuf));
	}

	async function decryptEnvelope(envelope) {
		try {
			return await decryptWith(await getCryptoKey(), envelope);
		} catch (e) {
			// The key is bound to the login session; refetch once if it went stale.
			cryptoKeyPromise = null;
			return decryptWith(await getCryptoKey(), envelope);
		}
	}

	async function decryptResponseInPlace(r) {
		if (r && isEncryptedEnvelope(r.message)) {
			r.message = await decryptEnvelope(r.message);
		}
		if (r && isEncryptedEnvelope(r.data)) {
			r.data = await decryptEnvelope(r.data);
		}
		return r;
	}

	var original_call = frappe.call;

	frappe.call = function (opts) {
		if (typeof opts === "string") {
			// legacy positional form: frappe.call(method, args, callback, ...)
			return original_call.apply(frappe, arguments);
		}

		var user_callback = opts && opts.callback;
		var patched_opts = opts;

		if (user_callback) {
			patched_opts = Object.assign({}, opts, {
				callback: function (r, response_text) {
					decryptResponseInPlace(r)
						.catch(function () {
							// Not one of our encrypted payloads (or a core/other-app
							// call) — fall through with r untouched.
						})
						.then(function () {
							user_callback(r, response_text);
						});
				},
			});
		}

		var promise = original_call.call(frappe, patched_opts);

		if (promise && typeof promise.then === "function") {
			var decorated = promise.then(function (r) {
				return decryptResponseInPlace(r).catch(function () {
					return r;
				});
			});
			// Preserve jQuery Deferred-style .done()/.fail() chaining used elsewhere.
			if (promise.fail) {
				decorated.fail = promise.fail.bind(promise);
			}
			return decorated;
		}

		return promise;
	};
})();
