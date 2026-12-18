"""Sign-in for the hosted live screen: password hash, sessions and the limit on guesses.

Standard library only. One user, one password. Sessions live in memory: restarting the
server signs everybody out, and nothing on disk can be replayed as a session.
"""
import base64
import hashlib
import hmac
import ipaddress
import math
import secrets
import socket
import threading
import time

MIN_PASSWORD = 12
SCRYPT = (2 ** 16, 8, 2)  # 64 MiB and about 0.3 s per guess
SCRYPT_MEM = 160 * 1024 * 1024
IDLE = 12 * 3600
LIFETIME = 7 * 24 * 3600


def _b64(raw):
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def _unb64(text):
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))


def hash_password(password):
    """`scrypt:n:r:p:salt:key`. Colons, not dollars: Compose would expand `$` in .env files."""
    if len(password) < MIN_PASSWORD:
        raise ValueError(f'The password needs at least {MIN_PASSWORD} characters.')
    n, r, p = SCRYPT
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode('utf-8'), salt=salt, n=n, r=r, p=p, maxmem=SCRYPT_MEM, dklen=32)
    return f'scrypt:{n}:{r}:{p}:{_b64(salt)}:{_b64(key)}'


def parse_hash(text):
    """Return (n, r, p, salt, key); ValueError for anything weaker than what hash_password writes."""
    try:
        kind, n, r, p, salt, key = text.strip().split(':')
        n, r, p, salt, key = int(n), int(r), int(p), _unb64(salt), _unb64(key)
    except ValueError:
        raise ValueError('not a password hash made by `offdesk serve --hash-password`') from None
    if kind != 'scrypt' or (n, r, p) != SCRYPT or len(salt) < 16 or len(key) != 32:
        raise ValueError('not a password hash made by `offdesk serve --hash-password`')
    return n, r, p, salt, key


def verify_password(password, stored):
    n, r, p, salt, key = parse_hash(stored)
    got = hashlib.scrypt(password.encode('utf-8'), salt=salt, n=n, r=r, p=p, maxmem=SCRYPT_MEM, dklen=32)
    return hmac.compare_digest(got, key)


class Throttle:
    """Slows guessing down. Five wrong passwords from one place start a wait that doubles up to
    15 minutes. All unknown places together get 50 wrong passwords per 15 minutes. A browser that
    signed in before carries a device cookie and has its own count, so a stranger who burns the
    common limit cannot lock the owner out."""

    FREE, FIRST_WAIT, MAX_WAIT, FORGET = 5, 30, 900, 3600
    ALL_LIMIT, ALL_WINDOW = 50, 900

    def __init__(self, clock=time.monotonic):
        self.clock, self.lock = clock, threading.Lock()
        self.places = {}  # place -> [failures, blocked until, last failure]
        self.all = []

    def attempt(self, place, known):
        """Seconds to wait (0 = go ahead). An allowed attempt counts as a failure until ok() is
        called, so parallel requests cannot slip through while a password is being checked."""
        now = self.clock()
        with self.lock:
            self.places = {k: v for k, v in self.places.items() if now - v[2] < self.FORGET}
            self.all = [t for t in self.all if now - t < self.ALL_WINDOW]
            row = self.places.get(place, [0, 0, now])
            if row[1] > now:
                return math.ceil(row[1] - now)
            if not known and len(self.all) >= self.ALL_LIMIT:
                return math.ceil(self.ALL_WINDOW - (now - self.all[0]))
            row = [row[0] + 1, 0, now]
            if row[0] >= self.FREE:
                row[1] = now + min(self.MAX_WAIT, self.FIRST_WAIT * 2 ** min(row[0] - self.FREE, 10))
            self.places[place] = row
            if not known:
                self.all.append(now)
            return 0

    def ok(self, place, known):
        with self.lock:
            self.places.pop(place, None)
            if not known and self.all:
                self.all.pop()


class Session:
    def __init__(self, now):
        self.csrf = secrets.token_urlsafe(32)
        self.created = self.seen = now
        self.streams = set()  # sockets of open event streams, cut when the session ends


class Auth:
    def __init__(self, password_hash, clock=time.monotonic):
        parse_hash(password_hash)
        self.stored, self.clock = password_hash, clock
        self.device_key = hashlib.sha256(b'offdesk-device:' + password_hash.encode()).digest()
        self.throttle = Throttle(clock)
        self.sessions, self.lock, self.checking = {}, threading.Lock(), threading.Lock()

    # ---------- devices ----------
    def new_device(self):
        name = secrets.token_urlsafe(16)
        return f'{name}.{self._device_mac(name)}'

    def _device_mac(self, name):
        return _b64(hmac.new(self.device_key, name.encode('utf-8', 'replace'), hashlib.sha256).digest())

    def known_device(self, cookie):
        name, _, mac = (cookie or '').partition('.')
        return name if name and hmac.compare_digest(mac.encode('utf-8', 'replace'), self._device_mac(name).encode()) else None

    # ---------- sign in / out ----------
    def sign_in(self, password, ip, device=None):
        """Return (session token or None, seconds to wait)."""
        name = self.known_device(device)
        place = f'device:{name}' if name else f'ip:{network(ip)}'
        wait = self.throttle.attempt(place, bool(name))
        if wait:
            return None, wait
        if not self.checking.acquire(timeout=10):  # one hash at a time: 64 MiB each
            return None, 5
        try:
            good = len(password) <= 1024 and verify_password(password, self.stored)
        finally:
            self.checking.release()
        if not good:
            return None, 0
        self.throttle.ok(place, bool(name))
        token = secrets.token_urlsafe(32)
        with self.lock:
            self.sessions[self._key(token)] = Session(self.clock())
        return token, 0

    @staticmethod
    def _key(token):
        return hashlib.sha256((token or '').encode('utf-8', 'replace')).hexdigest()

    def _expired(self, s, now):
        return now - s.seen > IDLE or now - s.created > LIFETIME

    def session(self, token):
        now = self.clock()
        with self.lock:
            s = self.sessions.get(self._key(token)) if token else None
            if not s or self._expired(s, now):
                return None
            s.seen = now
            return s

    def sign_out(self, token):
        with self.lock:
            s = self.sessions.pop(self._key(token), None)
        self._cut(s)

    def sweep(self):
        """Drop expired sessions and close their event streams."""
        now = self.clock()
        with self.lock:
            dead = [k for k, s in self.sessions.items() if self._expired(s, now)]
            dead = [self.sessions.pop(k) for k in dead]
        for s in dead:
            self._cut(s)

    def open_stream(self, s, sock):
        """Register an event stream; False when the session ended in the meantime."""
        with self.lock:
            if s not in self.sessions.values():
                return False
            s.streams.add(sock)
            return True

    def close_stream(self, s, sock):
        with self.lock:
            s.streams.discard(sock)

    def _cut(self, s):
        for sock in list(s.streams) if s else []:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def network(ip):
    """One household = one place: an IPv6 visitor owns a whole /64."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return 'unknown'
    if a.version == 6:
        return str(a.ipv4_mapped or ipaddress.ip_network((a, 64), strict=False))
    return str(a)
