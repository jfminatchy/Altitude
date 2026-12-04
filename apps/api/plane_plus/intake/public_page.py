# SPDX-License-Identifier: AGPL-3.0-only
"""Page HTML du formulaire public (sans connexion, sans JavaScript), servie par l'API du fork.

Une page autonome plutôt qu'une page du front : elle marche derrière le même proxy que l'API
(chemin /api/plus/intake/public/forms/<jeton>/), sans compte et sans construire le front.
"""

from django.utils.html import escape

from .services import HONEYPOT, PRIORITIES, PRIORITY_LABELS

STYLE = """
:root{color-scheme:light dark;--bg:#f5f6f8;--card:#fff;--text:#1d1f24;--muted:#60646c;--border:#dfe1e6;
--accent:#3f76ff;--danger:#d92d20;--ok:#16794c}
@media (prefers-color-scheme:dark){:root{--bg:#141518;--card:#1c1d21;--text:#e6e7ea;--muted:#9a9ca3;
--border:#2f3137;--accent:#5b8cff;--danger:#f97066;--ok:#47cd89}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);
font:15px/1.5 Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:640px;margin:0 auto;padding:40px 16px}
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:28px}
h1{font-size:22px;margin:0 0 6px}.project{color:var(--muted);font-size:13px;margin:0 0 16px}
.intro{white-space:pre-line;color:var(--muted);margin:0 0 20px}
label{display:block;font-weight:600;font-size:13px;margin:16px 0 6px}.req{color:var(--danger)}
input,textarea,select{width:100%;padding:9px 11px;border:1px solid var(--border);border-radius:8px;
background:transparent;color:inherit;font:inherit}textarea{min-height:140px;resize:vertical}
input:focus,textarea:focus,select:focus{outline:2px solid var(--accent);outline-offset:1px}
.err{color:var(--danger);font-size:13px;margin-top:4px}.alert{border:1px solid var(--danger);color:var(--danger);
border-radius:8px;padding:10px 12px;margin-bottom:12px}
button{margin-top:24px;background:var(--accent);color:#fff;border:0;border-radius:8px;padding:10px 18px;
font:inherit;font-weight:600;cursor:pointer}.ok{color:var(--ok);font-weight:600;font-size:18px}
.hp{position:absolute;left:-10000px;width:1px;height:1px;overflow:hidden}
footer{color:var(--muted);font-size:12px;text-align:center;margin-top:16px}
"""


def _page(title, body):
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="robots" content="noindex">'
        f"<title>{escape(title)}</title><style>{STYLE}</style></head>"
        f'<body><main><div class="card">{body}</div><footer>Demande transmise à l\'équipe du projet</footer>'
        "</main></body></html>"
    )


def _err(errors, key):
    return f'<div class="err">{escape(errors[key])}</div>' if key in errors else ""


def _input(name, label, value, errors, required=False, kind="text", textarea=False, options=None):
    star = ' <span class="req">*</span>' if required else ""
    attrs = f'id="f-{name}" name="{escape(name)}"' + (" required" if required else "")
    if textarea:
        control = f"<textarea {attrs}>{escape(value)}</textarea>"
    elif options is not None:
        choices = "".join(
            f'<option value="{escape(v)}"{" selected" if v == value else ""}>{escape(text)}</option>'
            for v, text in options
        )
        control = f"<select {attrs}>{choices}</select>"
    else:
        control = f'<input {attrs} type="{kind}" value="{escape(value)}">'
    return f'<label for="f-{name}">{escape(label)}{star}</label>{control}{_err(errors, name)}'


def form_page(form, ticket, values=None, errors=None, message=""):
    values, errors = values or {}, errors or {}
    head = f'<h1>{escape(form.name)}</h1><p class="project">{escape(form.project.name)}</p>'
    if form.description:
        head += f'<p class="intro">{escape(form.description)}</p>'
    alert = f'<div class="alert">{escape(message)}</div>' if message else ""
    parts = [
        _input("title", "Objet de la demande", values.get("title", ""), errors, required=True),
        _input("description", "Description", values.get("description", ""), errors, textarea=True),
        _input("name", "Votre nom", values.get("name", ""), errors),
        _input("email", "Votre adresse e-mail", values.get("email", ""), errors, required=True, kind="email"),
    ]
    if form.ask_priority:
        options = [(p, PRIORITY_LABELS[p]) for p in PRIORITIES]
        parts.append(
            _input("priority", "Priorité", values.get("priority", form.default_priority), errors, options=options)
        )
    for field in form.fields:
        kind = field["type"]
        options = None
        if kind == "select":
            options = [("", "—")] + [(o, o) for o in field["options"]]
        parts.append(
            _input(
                field["key"],
                field["label"],
                values.get(field["key"], ""),
                errors,
                required=field["required"],
                kind={"email": "email", "number": "text", "date": "date"}.get(kind, "text"),
                textarea=kind == "textarea",
                options=options,
            )
        )
    honeypot = (
        f'<div class="hp" aria-hidden="true"><label for="f-hp">Ne pas remplir</label>'
        f'<input id="f-hp" name="{HONEYPOT}" tabindex="-1" autocomplete="off"></div>'
    )
    body = (
        f'{head}{alert}<form method="post" novalidate>'
        f'<input type="hidden" name="ticket" value="{escape(ticket)}">{"".join(parts)}{honeypot}'
        '<button type="submit">Envoyer la demande</button></form>'
    )
    return _page(form.name, body)


def success_page(form):
    text = form.success_message or "Merci, votre demande a bien été reçue. L'équipe vous répondra par e-mail."
    body = f'<h1>{escape(form.name)}</h1><p class="ok">Demande envoyée</p><p class="intro">{escape(text)}</p>'
    return _page(form.name, body)


def unavailable_page(message="Ce formulaire n'accepte plus de demandes."):
    return _page("Formulaire indisponible", f'<h1>Formulaire indisponible</h1><p class="intro">{escape(message)}</p>')
