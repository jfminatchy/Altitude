# SPDX-License-Identifier: AGPL-3.0-only
"""Demandes entrantes par e-mail (5.2) : relève IMAP, lecture des messages, création des demandes.

Une seule boîte, configurée par variables d'environnement (voir la fiche du lot) :
    PLANE_PLUS_INTAKE_IMAP_HOST, PLANE_PLUS_INTAKE_IMAP_PORT (993), PLANE_PLUS_INTAKE_IMAP_USER,
    PLANE_PLUS_INTAKE_IMAP_PASSWORD, PLANE_PLUS_INTAKE_IMAP_SSL (true), PLANE_PLUS_INTAKE_IMAP_FOLDER (INBOX),
    PLANE_PLUS_INTAKE_EMAIL_ADDRESS (adresse de la boîte, ex. demandes@exemple.fr),
    PLANE_PLUS_INTAKE_IMAP_BATCH (50 messages par relève), PLANE_PLUS_INTAKE_MAX_ATTACHMENT_MB (10).

Chaque projet a son adresse : demandes+<tag>@exemple.fr (sous-adressage, accepté par la plupart des
messageries), ou une adresse dédiée qui arrive dans la même boîte. Le destinataire choisit le projet.
Les messages traités sont marqués comme lus ; le Message-ID évite tout doublon, même si un message
est relu.
"""

import hashlib
import imaplib
import logging
import os
import uuid
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import getaddresses, parseaddr
from io import BytesIO

from django.db import IntegrityError, transaction

from plane.db.models import FileAsset

from . import services
from .models import IntakeEmailMessage, IntakeEmailSettings

logger = logging.getLogger("plane.plus.intake")

MAX_ATTACHMENTS = 10
RECIPIENT_HEADERS = ("to", "cc", "delivered-to", "x-original-to", "envelope-to")


class MailboxNotConfigured(services.IntakeError):
    pass


# --- Lecture d'un message ---------------------------------------------------------------------


def parse_message(raw):
    """Octets d'un message -> dict (message_id, subject, sender_email, sender_name, recipients, text, html,
    attachments [(nom, type, octets)])."""
    msg: EmailMessage = BytesParser(policy=policy.default).parsebytes(raw)
    message_id = (msg.get("message-id") or "").strip()
    if not message_id:
        message_id = "sha256:" + hashlib.sha256(raw).hexdigest()
    sender_name, sender_email = parseaddr(str(msg.get("reply-to") or msg.get("from") or ""))
    recipients = []
    for header in RECIPIENT_HEADERS:
        values = [str(v) for v in msg.get_all(header, [])]
        recipients += [addr.lower() for _, addr in getaddresses(values) if addr]
    text_part = msg.get_body(preferencelist=("plain",))
    html_part = msg.get_body(preferencelist=("html",))
    attachments = []
    for part in msg.iter_attachments():
        filename = part.get_filename()
        if not filename:
            continue
        try:
            content = part.get_payload(decode=True) or b""
        except Exception:  # pièce jointe illisible : ignorée
            continue
        attachments.append((filename, part.get_content_type(), content))
    return {
        "message_id": message_id[:998],
        "subject": str(msg.get("subject") or "").strip(),
        "sender_email": sender_email.lower(),
        "sender_name": sender_name,
        "recipients": list(dict.fromkeys(recipients)),
        "text": text_part.get_content() if text_part is not None else "",
        "html": html_part.get_content() if html_part is not None else "",
        "attachments": attachments,
    }


def route(recipients):
    """Projets destinataires : adresse <boîte>+<tag>@domaine ou adresse dédiée."""
    base = services.base_address()
    tags, exact = set(), set()
    for address in recipients:
        exact.add(address)
        if base and "@" in address:
            local, domain = address.split("@", 1)
            base_local, base_domain = base.split("@", 1)
            if domain == base_domain and local.startswith(base_local + "+"):
                tags.add(local[len(base_local) + 1 :])
    found = IntakeEmailSettings.objects.filter(is_enabled=True).select_related("project")
    return [s for s in found if s.tag in tags or (s.custom_address and s.custom_address in exact)]


def _description(parsed):
    if parsed["text"].strip():
        body = services.text_to_html(parsed["text"])
    elif parsed["html"].strip():
        body = parsed["html"]
    else:
        body = "<p></p>"
    sender = parsed["sender_email"]
    if parsed["sender_name"]:
        sender = f"{parsed['sender_name']} <{sender}>"
    return body + services.text_to_html(f"Reçu par e-mail de {sender}")


def _save_attachments(intake_issue, attachments):
    """Pièces jointes déposées dans le stockage de Plane, comme celles ajoutées depuis l'application."""
    from plane.settings.storage import S3Storage
    from plane.utils.path_validator import sanitize_filename

    limit = services.env_int("PLANE_PLUS_INTAKE_MAX_ATTACHMENT_MB", 10) * 1024 * 1024
    saved = 0
    storage = None
    for filename, content_type, content in attachments[:MAX_ATTACHMENTS]:
        if not content or len(content) > limit:
            continue
        name = sanitize_filename(filename) or "piece-jointe"
        key = f"{intake_issue.workspace_id}/{uuid.uuid4().hex}-{name}"
        try:
            storage = storage or S3Storage()
            if not storage.upload_file(BytesIO(content), key, content_type=content_type):
                continue
        except Exception:
            logger.exception("Pièce jointe « %s » non enregistrée", filename)
            continue
        FileAsset.objects.create(
            attributes={"name": name, "type": content_type, "size": len(content)},
            asset=key,
            size=len(content),
            workspace_id=intake_issue.workspace_id,
            project_id=intake_issue.project_id,
            issue_id=intake_issue.issue_id,
            entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
            is_uploaded=True,
        )
        saved += 1
    return saved


def _log(parsed, status, project=None, reason="", intake_issue=None, attachments=0):
    try:
        with transaction.atomic():
            return IntakeEmailMessage.objects.create(
                workspace_id=project.workspace_id if project else None,
                project=project,
                message_id=parsed["message_id"],
                sender=parsed["sender_email"][:255],
                subject=parsed["subject"][:255],
                status=status,
                reason=reason,
                intake_issue=intake_issue,
                attachment_count=attachments,
            )
    except IntegrityError:  # déjà journalisé (relève concurrente)
        return None


def process_message(raw):
    """Traite un message : une demande par projet destinataire, jamais deux pour le même Message-ID."""
    parsed = parse_message(raw)
    targets = route(parsed["recipients"])
    if not targets:
        if IntakeEmailMessage.objects.filter(message_id=parsed["message_id"], project__isnull=True).exists():
            return []
        entry = _log(parsed, IntakeEmailMessage.IGNORED, reason="Aucune adresse de projet parmi les destinataires.")
        return [entry] if entry else []
    results = []
    for email_settings in targets:
        project = email_settings.project
        if IntakeEmailMessage.objects.filter(message_id=parsed["message_id"], project=project).exists():
            continue  # doublon : déjà traité pour ce projet
        if not parsed["sender_email"]:
            results.append(_log(parsed, IntakeEmailMessage.REFUSED, project, "Expéditeur introuvable."))
            continue
        try:
            with transaction.atomic():
                intake_issue = services.create_intake_request(
                    project,
                    name=parsed["subject"] or "(sans objet)",
                    description_html=_description(parsed),
                    priority=email_settings.default_priority,
                    source="EMAIL",
                    source_email=parsed["sender_email"],
                    extra={
                        "requester_name": parsed["sender_name"],
                        "message_id": parsed["message_id"],
                        "recipients": parsed["recipients"][:10],
                    },
                )
                attachments = _save_attachments(intake_issue, parsed["attachments"])
                entry = IntakeEmailMessage.objects.create(
                    workspace_id=project.workspace_id,
                    project=project,
                    message_id=parsed["message_id"],
                    sender=parsed["sender_email"][:255],
                    subject=parsed["subject"][:255],
                    status=IntakeEmailMessage.CREATED,
                    intake_issue=intake_issue,
                    attachment_count=attachments,
                )
            results.append(entry)
        except IntegrityError:
            continue  # traité au même moment par une autre relève
        except services.IntakeError as exc:
            results.append(_log(parsed, IntakeEmailMessage.REFUSED, project, str(exc)))
        except Exception as exc:
            logger.exception("Message %s : demande non créée", parsed["message_id"])
            results.append(_log(parsed, IntakeEmailMessage.ERROR, project, str(exc)[:500]))
    return [r for r in results if r is not None]


# --- Relève IMAP -------------------------------------------------------------------------------


def imap_settings():
    return {
        "host": os.environ.get("PLANE_PLUS_INTAKE_IMAP_HOST", "").strip(),
        "port": services.env_int("PLANE_PLUS_INTAKE_IMAP_PORT", 993),
        "user": os.environ.get("PLANE_PLUS_INTAKE_IMAP_USER", "").strip(),
        "password": os.environ.get("PLANE_PLUS_INTAKE_IMAP_PASSWORD", ""),
        "ssl": os.environ.get("PLANE_PLUS_INTAKE_IMAP_SSL", "true").strip().lower() not in ("0", "false", "no"),
        "folder": os.environ.get("PLANE_PLUS_INTAKE_IMAP_FOLDER", "INBOX").strip() or "INBOX",
        "batch": max(services.env_int("PLANE_PLUS_INTAKE_IMAP_BATCH", 50), 1),
    }


def _connect(config):
    if config["ssl"]:
        return imaplib.IMAP4_SSL(config["host"], config["port"], timeout=30)
    conn = imaplib.IMAP4(config["host"], config["port"], timeout=30)
    try:
        conn.starttls()
    except imaplib.IMAP4.error:
        pass  # serveur sans STARTTLS (réseau interne, tests)
    return conn


def poll_mailbox(connect=None):
    """Relève les messages non lus ; renvoie un bilan {fetched, created, ignored, refused, errors}."""
    config = imap_settings()
    if not services.mailbox_configured():
        raise MailboxNotConfigured(
            "Aucune boîte de réception configurée (PLANE_PLUS_INTAKE_IMAP_HOST, PLANE_PLUS_INTAKE_IMAP_USER)."
        )
    summary = {"fetched": 0, "created": 0, "ignored": 0, "refused": 0, "errors": 0}
    conn = (connect or _connect)(config)
    try:
        conn.login(config["user"], config["password"])
        status, _ = conn.select(config["folder"])
        if status != "OK":
            raise services.IntakeError(f"Dossier IMAP « {config['folder']} » introuvable.")
        status, data = conn.uid("SEARCH", None, "UNSEEN")
        uids = (data[0] or b"").split() if status == "OK" and data else []
        for uid in uids[: config["batch"]]:
            status, fetched = conn.uid("FETCH", uid, "(BODY.PEEK[])")
            raw = next((item[1] for item in fetched or [] if isinstance(item, tuple)), None)
            if status != "OK" or raw is None:
                summary["errors"] += 1
                continue
            summary["fetched"] += 1
            try:
                entries = process_message(raw)
            except Exception:
                logger.exception("Message IMAP %s illisible", uid)
                summary["errors"] += 1
                entries = []
            for entry in entries:
                key = {"created": "created", "ignored": "ignored", "refused": "refused"}.get(entry.status, "errors")
                summary[key] += 1
            conn.uid("STORE", uid, "+FLAGS", "(\\Seen)")
    finally:
        try:
            conn.logout()
        except Exception:
            pass
    return summary
