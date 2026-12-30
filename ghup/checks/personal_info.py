"""Personal info: username, PC name, real name, home folder, git name/email, home paths, emails, IPs.

The values are read from this machine when the check runs, so nothing personal is written here.
"""
import ipaddress
import re

from . import SAFE_EMAIL, mask

NAME = "personal_info"
TITLE = "No personal info (names, paths, emails, IPs)"

PATTERNS = [
    ("home folder path", re.compile(r"(/home/|/Users/|[A-Z]:\\Users\\)(?!(you|user|username|me|example|runner)\b)[\w.-]+")),
    ("email address", re.compile(r"\b[\w.+-]+@(gmail|googlemail|yahoo|outlook|hotmail|live|proton|protonmail|pm|icloud|me|gmx|aol|yandex|mail)\.\w+", re.I)),
    # a single address on a home network (not a range like 10.0.0.0/8, which code may need)
    ("home-network IP", re.compile(r"\b(192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b(?!/\d)")),
]

# four numbers with dots; versions with more parts or a part over 255 do not count
IPV4 = re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?!\w|\.\d)")
# the same for everyone, so they say nothing about you: Cloudflare, Google, Quad9, AdGuard and OpenDNS servers,
# Cloudflare WARP, and the placeholder 1.2.3.x
KNOWN_IP = re.compile(r"^(1\.[01]\.[01]\.\d|1\.2\.3\.\d+|8\.8\.[48]\.\d+|9\.9\.9\.(9|10|11)|"
                      r"149\.112\.112\.(112|10|11)|94\.140\.1[45]\.(14|15|140|141)|208\.67\.22[02]\.22[02]|"
                      r"162\.159\.\d+\.\d+|188\.114\.9[6-9]\.\d+)$")
ANY_EMAIL = re.compile(r"\b[\w.%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")
# not mail addresses: git's SSH login, systemd units
NOT_EMAIL = re.compile(r"(^git@|\.(service|timer|socket|mount|scope|slice|target)$)", re.I)


def public_ips(line):
    """Public addresses in a line that could belong to someone (well-known servers and examples left out)."""
    hits = []
    for m in IPV4.finditer(line):
        try:
            ip = ipaddress.ip_address(m.group(0))
        except ValueError:
            continue
        if ip.is_global and not ip.is_multicast and not KNOWN_IP.match(m.group(0)):
            hits.append(m.group(0))
    return hits


def other_emails(line):
    """Addresses at any domain, not only the big mail providers."""
    return [e for e in ANY_EMAIL.findall(line) if not SAFE_EMAIL.search(e) and not NOT_EMAIL.search(e)]


def run(ctx):
    found = []
    unsure = {"public IP address": {}, "email address (other domain)": {}}  # kind -> value -> first place
    for where, kind, line in ctx.texts():
        if where == "commit author/committer":
            if not SAFE_EMAIL.search(line):
                found.append(ctx.finding(NAME, where, "commit email is not a GitHub no-reply address", line))
            continue
        hits = ctx.personal_hits(line, where)
        if ctx.own_ip_rx and ctx.own_ip_rx.search(line):
            hits.append("IP address of this PC")
        for label, rx in PATTERNS:
            if ctx.encrypted and label == "home-network IP":
                continue
            for m in rx.finditer(line):
                if not (label == "email address" and SAFE_EMAIL.search(m.group(0))):
                    hits.append(label)
                    break
        others = {"public IP address": public_ips(line), "email address (other domain)": other_emails(line)}
        if ctx.encrypted:
            hits += [label for label, values in others.items() if values]
        elif not hits:
            for label, values in others.items():
                for value in values:
                    unsure[label].setdefault(value, where)
        if hits:
            found.append(ctx.finding(NAME, where, ", ".join(sorted(set(hits))), line))
    # may be harmless (a server in an example, a library's author), so: one question per kind, not one per line
    for label, values in unsure.items():
        if values:
            shown = ["%s at %s" % (mask(v), w) for v, w in list(values.items())[:5]]
            more = ", and %d more" % (len(values) - 5) if len(values) > 5 else ""
            found.append(ctx.finding(NAME, next(iter(values.values())), "%d different %s: %s%s" % (
                len(values), label, "; ".join(shown), more), level="confirm"))
    return found
