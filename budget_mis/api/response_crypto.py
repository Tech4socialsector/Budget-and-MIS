"""AES-GCM response obfuscation + auth gating for budget_mis API methods.

Encryption hides plain JSON from a casual glance at the browser Network tab.
It is NOT a substitute for authentication/authorization: the AES key is
per-site (site_config.json) and handed to logged-in browsers by get_response_key,
so any logged-in user can still decrypt their own responses. Real access control
is enforced by require_login().

There is no unauthenticated/"testing" bypass: every @guest_api endpoint requires a
logged-in session (use an API key/secret token header from Postman) and every
direct response is encrypted.
"""

import base64
import functools
import hashlib
import hmac
import inspect
import json
import os

import frappe
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from frappe import _
from frappe.utils.password import get_encryption_key

_KEY_LABEL = b"budget_mis.response_crypto.v1"


def _session_binding():
	"""What the key is bound to: the login session id (cookie logins) or, for API-token
	calls that have no session id, the user. A different user - or the same user after
	logging out and back in - therefore gets a different key."""
	sid = frappe.session.get("sid")
	if sid and sid != "Guest":
		return f"sid:{sid}"
	return f"user:{frappe.session.user}"


def _get_key():
	"""AES-256 key for response envelopes - never stored in source.

	Taken from site_config.json `budget_mis_response_key` (64 hex chars; rotate with
	`bench --site SITE set-config budget_mis_response_key $(openssl rand -hex 32)`).
	If unset, derived per site from the site's own `encryption_key` (HMAC-SHA256), so
	every site still gets a different key with no extra setup.
	"""
	configured = frappe.conf.get("budget_mis_response_key")
	if configured:
		master = bytes.fromhex(str(configured).strip())
		if len(master) != 32:
			frappe.throw(_("budget_mis_response_key must be 64 hex characters (32 bytes)."))
	else:
		# Frappe generates and saves site_config.json's encryption_key on first use, so
		# every site (including a fresh one) has a stable per-site secret to derive from.
		master = get_encryption_key().encode()
	# Per-session key: HMAC(master, label | session binding). The master secret never
	# leaves the server; a captured response/key pair from one session is useless in another.
	return hmac.new(master, _KEY_LABEL + b"|" + _session_binding().encode(), hashlib.sha256).digest()


@frappe.whitelist(methods=["GET", "POST"])
def get_response_key() -> str:
	"""Hex key (bound to the caller's session) the browser needs to decrypt envelopes. Logged-in users only; returned
	plain (never inside an envelope). Delivered per session, not shipped in any JS bundle.
	This is obfuscation of the Network tab, not access control - require_login() is."""
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required."), frappe.PermissionError, title=_("Not Permitted"))
	frappe.local.response.setdefault("http_status_code", 200)
	frappe.local.response_headers["Cache-Control"] = "no-store"
	return _get_key().hex()


def require_login():
	if frappe.session.user == "Guest":
		frappe.throw(_("Authentication required."), frappe.PermissionError, title=_("Not Permitted"))


def _default(obj):
	if hasattr(obj, "isoformat"):
		return obj.isoformat()
	return str(obj)


def encrypt_payload(data):
	plaintext = json.dumps(data, default=_default).encode("utf-8")
	nonce = os.urandom(12)
	ciphertext = AESGCM(_get_key()).encrypt(nonce, plaintext, None)
	return {
		"__enc__": True,
		"iv": base64.b64encode(nonce).decode("ascii"),
		"data": base64.b64encode(ciphertext).decode("ascii"),
	}


def encrypted_response(fn):
	"""Wrap a whitelisted endpoint's return value in an AES-GCM envelope.

	Only use this on functions that are never called directly by other
	Python code in this app — internal callers would receive an envelope
	instead of the real data. For functions that are both a whitelisted
	endpoint and called internally, use encrypted_response_if_direct_call.
	"""

	@functools.wraps(fn)
	def wrapper(*args, **kwargs):
		return encrypt_payload(fn(*args, **kwargs))

	return wrapper


_V2_METHOD_PREFIX = "/api/v2/method/"


def _requested_method_path():
	"""Dotted method path the current HTTP request is dispatched to, or None
	when there is no HTTP request (console, scheduler, background job) or it
	is not a method call.

	v1 (/api/method/<path>, /?cmd=<path>) puts it in form_dict.cmd; the v2
	handler (/api/v2/method/<path>) never sets cmd, so it is read from the
	request path instead.
	"""
	local = getattr(frappe, "local", None)
	if not local or getattr(local, "request", None) is None:
		return None

	path = getattr(local.request, "path", "") or ""
	if path.startswith(_V2_METHOD_PREFIX):
		return path[len(_V2_METHOD_PREFIX) :].strip("/") or None

	cmd = (getattr(local, "form_dict", None) or {}).get("cmd")
	return cmd if isinstance(cmd, str) and cmd else None


def is_direct_http_call(fn):
	"""Whether the currently-executing request is an actual HTTP dispatch to
	fn, as opposed to fn being called from other Python code in this app.

	Compares FUNCTION IDENTITY, not name strings: the requested path is
	resolved exactly like Frappe does (override hooks + get_attr), so a
	re-exported alias (/api/method/other_module.fn) and the v2 route are both
	recognised as a call to fn. Decorator wrappers are unwrapped on both
	sides. Anything that is not an HTTP method request returns False.
	"""
	cmd = _requested_method_path()
	if not cmd:
		return False

	try:
		cmd = frappe.override_whitelisted_method(cmd)
		target = frappe.get_attr(cmd)
	except Exception:
		return False

	return inspect.unwrap(target) is inspect.unwrap(fn)


def encrypted_response_if_direct_call(fn):
	"""Like encrypted_response, but only encrypts when reached via an actual
	HTTP dispatch (frappe.local.form_dict.cmd matches this function), not
	when called directly from other Python code in this app.
	"""

	@functools.wraps(fn)
	def wrapper(*args, **kwargs):
		result = fn(*args, **kwargs)
		if not is_direct_http_call(fn):
			return result
		return encrypt_payload(result)

	return wrapper


def resolve_scope_flag(fn, override=None):
	"""Whether fn must scope its result to the caller's allowed units.

	`override` is the internal `_force_scope_to_allowed_units` argument that
	public wrappers pass down. It is also a plain function parameter, so an
	HTTP client can send it too - therefore it is IGNORED whenever the
	request is dispatched to fn itself (scoping is then always on), and only
	honoured for internal Python calls.
	"""
	if is_direct_http_call(fn):
		return True
	return bool(override)
