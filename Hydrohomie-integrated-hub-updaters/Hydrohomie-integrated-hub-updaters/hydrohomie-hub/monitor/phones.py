import re


def normalize_phone(raw):
    """Philippine mobile numbers to +639XXXXXXXXX. Returns None when it does not look right."""
    digits = re.sub(r"[\s\-().]", "", str(raw or ""))
    if re.fullmatch(r"\+639\d{9}", digits):
        return digits
    if re.fullmatch(r"09\d{9}", digits):
        return "+63" + digits[1:]
    if re.fullmatch(r"639\d{9}", digits):
        return "+" + digits
    if re.fullmatch(r"9\d{9}", digits):
        return "+63" + digits
    return None


def mask_phone(raw):
    """For logs: +63917****567. Never log a full number."""
    text = str(raw or "")
    return text[:5] + "****" + text[-3:] if len(text) > 9 else "****"
