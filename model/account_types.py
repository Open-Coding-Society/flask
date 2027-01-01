"""Account types and their verification rules, read from dataconfigs/account_types.json so a fork of
OCS changes data, not code.

Each account type has:
  role                     the User role an account of this type is created with
  google_verified_domains  email domains Google can verify for this type. If set, the account
                           is activated at sign-up when Google verifies an email in one of them.
                           If empty, the account is created inactive until a Teacher/Admin
                           activates it. A Teacher/Admin can activate any account.
  staff_created            whether a Teacher/Admin may create this type directly
  resets_by_student_check  optional. A forgotten password of this type may be reset with the student check. Any
                           type without it (and any role that is not a type) is refused.
  verification_days        optional. How many days a Teacher/Admin's activation covers for this
                           type (a Mentor's 365). Without it the Teacher/Admin is asked, and
                           default_verification_days is the suggested answer.
  github_check             optional, true by default. Whether the uid must be a real GitHub account
                           at sign-up. A type that turns it off must have allowed_requests, and its
                           role cannot be an admin or staff role.
  active_on_signup         optional, false by default. The account is active as soon as it is created.
  lifetime_hours           optional. The account is refused this many hours after it was activated,
                           and made inactive. Its record is kept.
  requires_open_window     optional, false by default. The account can be created, or come back after
                           its lifetime, only while a Teacher or Admin has the Guest Window open
                           (see model/guest_window.py). A type that skips the GitHub check needs it.
  window_max_minutes       how long the Guest Window can be opened for. Needed with requires_open_window.
  requests_per_minute      optional. The most requests one account of this type can make in a minute.
  signup_label             optional. The type is offered on the sign-up form, with this text. A type
                           without one is not offered (a staff-created type). default_account_type
                           must have one.
  signup_note              optional. A note the sign-up form shows when this type is chosen.
  asks_school              optional, true by default. The sign-up form asks for a Student ID and school.
  email_required           optional, true by default. The sign-up form requires an email.
  spring_account           optional, true by default. The sign-up form also creates a Spring account.
  The sign-up form also verifies with Google first when the type has google_verified_domains.
  google_signin_domains    optional, with google_verified_domains. The email domains the form accepts at that
                           Google step, when more than the ones that activate the account at once (an email in
                           the others is accepted and the account waits for a Teacher/Admin). Without it, the
                           form accepts the google_verified_domains.
  google_prompt            optional, with google_verified_domains. What the form says at the Google step.
  spring_role              optional. The role Spring is told these accounts have, at login (see model/role_attestation.py):
                           granted while the account is active, taken away when it is not. A name like ROLE_MENTOR, and
                           never an Admin or Teacher role.
  allowed_requests         optional. When present the account can only make these requests, written
                           "METHOD /path" (for example "GET /api/id"), and is refused everything else.
verification_interval_days is how long a verification stays current, and the most a Teacher/Admin
can grant. verification_exempt_roles are never re-verified. default_account_type is used when a
signup names no type, or one that is not listed. essential_roles are the roles of which at least
one active account must always remain. admin_role is the one role that can do everything, and the
only one that can make another account the same. staff_roles are the roles that manage accounts:
they see the staff controls in the Account Administration screen.

Kits. Every OCS-in-a-Kit site has the same roles and calls them by its own names: staff is a Teacher at a
school, a Manager at a business and an Owner on a website. The KIT setting says which kit this server is.
Without it nothing below applies.
  role_definitions         each role's name in the kits (admin, staff, member, collaborator, guest), and the
                           role that is stored on the accounts. What an account may do follows the stored role,
                           so it is the same in every kit, and a server can change kits without changing accounts.
  kits                     for each kit, its roles: the name people see, and the role_definitions entry it is.
                           A role that is not listed is not in the kit: nobody can sign up as it or be given it.
  asks_school              optional, false by default. The kit's sign-up form asks for a Student ID and school,
                           for the types that ask for them.
  google_sign_in           optional, false by default. The kit verifies emails with Google, for the types that
                           have google_verified_domains. Without it a Teacher/Admin approves every member.
"""
import json
import os
import re


def _check(data):
    """Refuse data that would leave nobody able to administer, so a typo fails at startup."""
    if data["default_account_type"] not in data["account_types"]:
        raise ValueError("account_types.json: default_account_type is not a listed account type")
    for key in ("verification_interval_days", "default_verification_days", "verification_exempt_roles",
                "admin_role", "essential_roles", "staff_roles"):
        if key not in data:
            raise ValueError(f"account_types.json: {key} is missing")
    if data["admin_role"] not in data["staff_roles"]:
        raise ValueError("account_types.json: admin_role must be one of the staff_roles")
    roles = [t["role"] for t in data["account_types"].values()]
    if len(set(roles)) != len(roles):
        raise ValueError("account_types.json: every account type needs its own role")
    if "signup_label" not in data["account_types"][data["default_account_type"]]:
        raise ValueError("account_types.json: default_account_type needs a signup_label, so the sign-up form offers it")
    privileged = set(data["staff_roles"]) | {data["admin_role"]}
    for name, account_type in data["account_types"].items():
        allowed = account_type.get("allowed_requests")
        if allowed is not None and not (isinstance(allowed, list) and allowed and all(
                isinstance(item, str) and re.fullmatch(r"(GET|POST|PUT|PATCH|DELETE) /\S*", item) for item in allowed)):
            raise ValueError(f"account_types.json: {name}.allowed_requests must be a list of 'METHOD /path' entries")
        if account_type.get("github_check", True) is False:
            if allowed is None:
                raise ValueError(f"account_types.json: {name} skips the GitHub check, so it needs allowed_requests")
            if account_type["role"] in privileged:
                raise ValueError(f"account_types.json: {name} skips the GitHub check, so its role cannot be a staff role")
            if account_type.get("requires_open_window") is not True:
                raise ValueError(f"account_types.json: {name} skips the GitHub check, so it needs requires_open_window")
        for flag in ("github_check", "active_on_signup", "requires_open_window", "asks_school", "email_required", "spring_account"):
            if flag in account_type and not isinstance(account_type[flag], bool):
                raise ValueError(f"account_types.json: {name}.{flag} must be true or false")
        if "spring_role" in account_type:
            spring_role = account_type["spring_role"]
            if not (isinstance(spring_role, str) and re.fullmatch(r"ROLE_[A-Z]+(_[A-Z]+)*", spring_role)):
                raise ValueError(f"account_types.json: {name}.spring_role must be a role name such as ROLE_MENTOR")
            if spring_role in ("ROLE_ADMIN", "ROLE_TEACHER") or account_type["role"] in privileged:
                raise ValueError(f"account_types.json: {name}.spring_role cannot give Spring an Admin or Teacher role")
        for key in ("lifetime_hours", "window_max_minutes", "requests_per_minute"):
            number = account_type.get(key)
            if key in account_type and (not isinstance(number, int) or isinstance(number, bool) or number < 1):
                raise ValueError(f"account_types.json: {name}.{key} must be a whole number, 1 or more")
        verified = account_type.get("google_verified_domains") or []
        signin = account_type.get("google_signin_domains")
        if (signin is not None or "google_prompt" in account_type) and not verified:
            raise ValueError(f"account_types.json: {name} has google_signin_domains or google_prompt but no google_verified_domains")
        if signin is not None:
            if not (isinstance(signin, list) and signin and all(isinstance(d, str) and d.strip() and "@" not in d for d in signin)):
                raise ValueError(f"account_types.json: {name}.google_signin_domains must be a list of domains such as school.example, without an @")
            if not set(verified) <= set(signin):
                raise ValueError(f"account_types.json: {name}.google_signin_domains must include every google_verified_domains")
        for key in ("signup_label", "signup_note", "google_prompt"):
            if key in account_type and (not isinstance(account_type[key], str) or not account_type[key].strip()):
                raise ValueError(f"account_types.json: {name}.{key} must be text that is not blank")
        if not isinstance(account_type.get("resets_by_student_check", False), bool):
            raise ValueError(f"account_types.json: {name}.resets_by_student_check must be true or false")
        if account_type.get("requires_open_window") and "window_max_minutes" not in account_type:
            raise ValueError(f"account_types.json: {name} needs window_max_minutes")
    for kit in _kits(data):
        _check(_for_kit(data, kit))


def _roles(data):
    return {t["role"] for t in data["account_types"].values()} | set(data["staff_roles"])


def _kits(data):
    """The kits in the data, each checked, so a mistake in one stops every server and not only that kit's."""
    kits, definitions = data.get("kits", {}), data.get("role_definitions", {})
    for name in ("admin", "staff", "member"):  # every server names its starting accounts after these three
        if name not in definitions:
            raise ValueError(f"account_types.json: role_definitions needs {name}")
    known = _roles(data)
    for name, definition in definitions.items():
        if definition.get("role") not in known:
            raise ValueError(f"account_types.json: role_definitions.{name} has the role {definition.get('role')}, "
                             "which no account type or staff role has")
    for kit, chosen in kits.items():
        extra = set(chosen) - {"roles", "asks_school", "google_sign_in"}
        if extra:
            raise ValueError(f"account_types.json: {kit} has {', '.join(sorted(extra))}, which is not a setting of a kit")
        for flag in ("asks_school", "google_sign_in"):
            if not isinstance(chosen.get(flag, False), bool):
                raise ValueError(f"account_types.json: {kit}.{flag} must be true or false")
        if not isinstance(chosen.get("roles"), dict):
            raise ValueError(f"account_types.json: {kit}.roles must give each of the kit's names the role it is")
        used = list(chosen["roles"].values())
        for name, definition in chosen["roles"].items():
            if not name.strip():
                raise ValueError(f"account_types.json: {kit} has a role with a blank name")
            if definition not in definitions:
                raise ValueError(f"account_types.json: {kit} calls {name} a {definition}, which is not in role_definitions")
            if used.count(definition) > 1:
                raise ValueError(f"account_types.json: {kit} has two names for {definition}")
        for role in data["essential_roles"]:
            if role not in _kit_names(data, kit):
                raise ValueError(f"account_types.json: {kit} has no name for {role}, which every site needs")
    return kits


def _kit_names(data, kit):
    """{the role stored on accounts: what this kit calls it}, for the roles the kit has."""
    return {data["role_definitions"][definition]["role"]: name for name, definition in data["kits"][kit]["roles"].items()}


def _for_kit(data, kit):
    """The data as a server of this kit uses it. A type the kit does not have stays in the data, because
    permissions.json and accounts from before may name its role, but it is not offered."""
    chosen, names = data["kits"][kit], _kit_names(data, kit)
    types = {}
    for type_id, account_type in data["account_types"].items():
        changed = dict(account_type)
        if account_type["role"] not in names:
            changed.pop("signup_label", None)
            changed["staff_created"] = False
        elif "signup_label" in account_type:
            changed["signup_label"] = f"I am {with_article(names[account_type['role']])}"
        if not chosen.get("asks_school"):
            changed["asks_school"] = False
        if not chosen.get("google_sign_in"):
            changed["google_verified_domains"] = []
            changed["resets_by_student_check"] = False  # the check is a school Google sign-in
            changed.pop("google_signin_domains", None)
            changed.pop("google_prompt", None)
        types[type_id] = changed
    offered = [type_id for type_id, t in types.items() if "signup_label" in t]
    if not offered:
        raise ValueError(f"account_types.json: nobody can sign up to the {kit} kit: it has none of the roles that are offered")
    default = data["default_account_type"]
    without_kits = {key: value for key, value in data.items() if key != "kits"}
    return {**without_kits, "account_types": types, "default_account_type": default if default in offered else offered[0]}


def with_article(name):
    """A role's name in a sentence: a Manager, an Owner, an Advisor, a User."""
    return f"{'an' if name[0].upper() in 'AEIO' else 'a'} {name}"


def _read():
    """The data and the names of this server's kit: its own when KIT is set, else the data as it is and no names."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataconfigs", "account_types.json")
    with open(path) as fh:
        data = json.load(fh)
    _check(data)
    kit = os.environ.get("KIT", "").strip().lower()
    if not kit:
        return data, {}
    if kit not in data.get("kits", {}):
        raise ValueError(f"KIT is {kit}, which is not a kit in account_types.json: {', '.join(data.get('kits', {}))}")
    return _for_kit(data, kit), _kit_names(data, kit)


_data, _names = _read()


def is_kit():
    """Whether this server is one of the kits (KIT is set)."""
    return bool(_names)


def in_kit(role):
    """Whether this server has the role at all. A server that is not a kit has every role."""
    return not is_kit() or role in _names


def shown_name(role):
    """What people see for a role stored on an account: the kit's name for it (Manager), or the role itself (Teacher)."""
    return _names.get(role, role)


def name_of(definition):
    """What people see for a role_definitions entry, such as "staff"."""
    return shown_name(_data["role_definitions"][definition]["role"])


def known_roles():
    """Every role the data has, in this kit or not."""
    return _roles(_data)


def get(name):
    """The account type called name, or the default type when name is empty or unknown."""
    types = _data["account_types"]
    return types.get((name or "").lower()) or types[_data["default_account_type"]]


def google_domains(role):
    """The email domains Google can verify for accounts of this role. Empty when staff verify
    them instead."""
    return tuple(d for t in _data["account_types"].values() if t["role"] == role for d in t.get("google_verified_domains", ()))


def verification_exempt_roles():
    """Roles that are never re-verified: they do not need annual verification."""
    return tuple(_data["verification_exempt_roles"])


def default_verification_days():
    """The suggested number of days when a Teacher/Admin is asked how long to verify for."""
    return _data["default_verification_days"]


def fixed_verification_days(role):
    """The days a Teacher/Admin's activation covers for this role when it is not their choice:
    the whole interval for a role that is never re-verified, or the account type's own number.
    None means the Teacher/Admin chooses."""
    if role in verification_exempt_roles():
        return verification_interval_days()
    for account_type in _data["account_types"].values():
        if account_type["role"] == role and account_type.get("verification_days"):
            return account_type["verification_days"]
    return None


def resets_by_student_check(role):
    """Whether an account with this role may be reset with the token from the student check (Spring's
    /mvc/person/reset/oauth/verify). The token names only a user id, so Flask asks its own record."""
    return any(t["role"] == role and t.get("resets_by_student_check") for t in _data["account_types"].values())


def staff_created():
    """Account type name -> role, for the types a Teacher or Admin may create directly."""
    return {name: t["role"] for name, t in _data["account_types"].items() if t["staff_created"]}


def verification_interval_days():
    return _data["verification_interval_days"]


def essential_roles():
    """Roles of which at least one active account must always remain."""
    return tuple(_data["essential_roles"])


def staff_roles():
    """Roles that manage accounts."""
    return tuple(_data["staff_roles"])


def assignable_roles():
    """Every role an existing account can be given: the account types' roles, then the staff roles.
    A type limited to a list of requests is for sign-up only: giving it to an existing account
    would limit that account at once, and its lifetime could end it. Only the roles this kit has."""
    roles = [t["role"] for t in _data["account_types"].values() if "allowed_requests" not in t]
    return tuple(r for r in roles + [r for r in _data["staff_roles"] if r not in roles] if in_kit(r))


def admin_role():
    """The role that can do everything, and the only one that can make another account the same."""
    return _data["admin_role"]


def needs_github_check(account_type):
    """Whether a sign-up of this account type must use a uid that is a real GitHub account."""
    return account_type.get("github_check", True)


def active_on_signup(account_type):
    """Whether an account of this type is active as soon as it is created."""
    return bool(account_type.get("active_on_signup", False))


def _type_for_role(role):
    return next((t for t in _data["account_types"].values() if t["role"] == role), None)


def allowed_requests(role):
    """The "METHOD /path" requests an account of this role is limited to, or None when it is not
    limited."""
    account_type = _type_for_role(role)
    allowed = account_type.get("allowed_requests") if account_type else None
    return None if allowed is None else tuple(allowed)


def lifetime_hours(role):
    """How many hours an account of this role lasts after it was activated, or None for no limit."""
    account_type = _type_for_role(role)
    return account_type.get("lifetime_hours") if account_type else None


def request_allowed(role, method, path):
    """False when an account of this role is limited to a list of requests and this one is not on
    it. A trailing slash on the path does not matter."""
    allowed = allowed_requests(role)
    return allowed is None or f"{method} {path.rstrip('/') or '/'}" in allowed



def requires_open_window(account_type):
    """Whether accounts of this type can be created, or come back, only during the Guest Window."""
    return bool(account_type.get("requires_open_window", False))


def role_requires_open_window(role):
    account_type = _type_for_role(role)
    return account_type is not None and requires_open_window(account_type)


def guest_roles():
    """The roles of the account types that need the Guest Window."""
    return tuple(t["role"] for t in _data["account_types"].values() if requires_open_window(t))


def window_max_minutes():
    """The longest the Guest Window can be opened for."""
    return max((t["window_max_minutes"] for t in _data["account_types"].values() if requires_open_window(t)), default=0)


def requests_per_minute(role):
    """The most requests one account of this role can make in a minute, or None for no limit."""
    account_type = _type_for_role(role)
    return account_type.get("requests_per_minute") if account_type else None


def signup_types():
    """The account types the sign-up form offers, in order, with what the form needs to show each
    and to know how it behaves. Nothing about roles, lifetimes or limits."""
    return [{
        "id": name,
        "label": t["signup_label"],
        "asks_school": t.get("asks_school", True),
        "email_required": t.get("email_required", True),
        "spring_account": t.get("spring_account", True),
        "google_step": bool(t.get("google_verified_domains")),
        "google_domains": list(t.get("google_signin_domains") or t.get("google_verified_domains") or []),
        "google_prompt": t.get("google_prompt"),
        "requires_open_window": requires_open_window(t),
        "note": t.get("signup_note"),
    } for name, t in _data["account_types"].items() if "signup_label" in t]


def default_account_type_id():
    return _data["default_account_type"]


def spring_role(role):
    """The role Spring is told an account of this role has, or None."""
    account_type = _type_for_role(role)
    return account_type.get("spring_role") if account_type else None
