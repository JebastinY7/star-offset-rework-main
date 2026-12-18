"""Readable text for WhatsApp messages that are neither plain text nor a file."""
import json


def describe_message(msg):
    """One or more lines for an incoming WhatsApp message object. Never returns an empty string."""
    msg = msg or {}
    kind = msg.get("type") or ""

    if kind == "contacts":
        lines = []
        for c in msg.get("contacts") or []:
            name = (c.get("name") or {}).get("formatted_name") or "Contact"
            phones = ", ".join(p.get("phone") or p.get("wa_id") or "" for p in c.get("phones") or [])
            lines.append(f"\U0001F464 {name}: {phones}" if phones else f"\U0001F464 {name}")
        return "\n".join(lines) or "Contact card"

    if kind == "order":
        order = msg.get("order") or {}
        lines = ["Order from catalogue"]
        for item in order.get("product_items") or []:
            lines.append(f"{item.get('product_retailer_id', 'Item')} x {item.get('quantity', 1)} "
                         f"({item.get('currency', '')} {item.get('item_price', '')})")
        if order.get("text"):
            lines.append(order["text"])
        return "\n".join(lines)

    if kind == "interactive":
        reply = (msg.get("interactive") or {}).get("nfm_reply") or {}
        try:
            answers = json.loads(reply.get("response_json") or "{}")
            lines = [f"{k}: {v}" for k, v in answers.items() if k != "flow_token"]
        except (ValueError, AttributeError):
            lines = []
        return "\n".join(["Form reply"] + lines)

    if kind == "system":
        return (msg.get("system") or {}).get("body") or "WhatsApp system notice"

    if kind == "reaction":
        return "Reaction removed"

    if kind == "request_welcome":
        return "Customer opened the chat"

    if kind in ("unsupported", "unknown"):
        return ("This message type is not supported by the WhatsApp Business API. "
                "Ask the customer to send it as text, photo or document.")

    return f"Unsupported message ({kind or 'unknown type'})"