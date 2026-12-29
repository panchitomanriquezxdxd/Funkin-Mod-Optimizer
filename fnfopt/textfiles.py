"""Minificado de JSON y XML sin alterar su contenido."""
import json
import re
import xml.etree.ElementTree as ET

_JSON_TOKEN = re.compile(r'("(?:\\.|[^"\\])*")|[ \t\r\n]+')
_XML_TOKEN = re.compile(r"(<!\[CDATA\[.*?\]\]>)|<!--.*?-->|(?<=>)\s+(?=<)", re.S)
_BOM = b"\xef\xbb\xbf"


def _split_bom(data):
    if data.startswith(_BOM):
        return _BOM, data[len(_BOM):]
    return b"", data


def minify_json(data):
    """Quita solo espacios fuera de cadenas. Si no es JSON estricto, no se toca."""
    bom, body = _split_bom(data)
    try:
        text = body.decode("utf-8")
        json.loads(text)
    except (UnicodeDecodeError, ValueError, RecursionError):
        return data
    out = _JSON_TOKEN.sub(lambda m: m.group(1) or "", text)
    return bom + out.encode("utf-8")


def minify_xml(data):
    """Quita comentarios e indentación entre etiquetas."""
    bom, body = _split_bom(data)
    try:
        text = body.decode("utf-8")
        before = ET.fromstring(body)
    except (UnicodeDecodeError, ET.ParseError):
        return data
    if "xml:space" in text:
        return data
    out = _XML_TOKEN.sub(lambda m: m.group(1) or "", text).encode("utf-8")
    try:
        after = ET.fromstring(out)
    except ET.ParseError:
        return data
    # Mismas etiquetas, atributos y texto no vacío.
    def shape(root):
        return [(e.tag, e.attrib, (e.text or "").strip()) for e in root.iter()]
    return bom + out if shape(before) == shape(after) else data
