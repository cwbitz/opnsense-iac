#!/usr/bin/env python3

import base64
import io
import json
import sys
import xml.etree.ElementTree as ET
import zipfile

payload = json.loads(base64.b64decode(sys.argv[1]).decode("utf-8"))
name = payload["name"]
expected = base64.b64decode(payload["index_b64"]).decode("utf-8")

tree = ET.parse("/conf/config.xml")
for node in tree.findall("./OPNsense/captiveportal/templates/template"):
    name_node = node.find("name")
    if name_node is None or (name_node.text or "") != name:
        continue
    content_node = node.find("content")
    raw = base64.b64decode((content_node.text or "") if content_node is not None else "")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            current = archive.read("index.html").decode("utf-8")
    except (KeyError, zipfile.BadZipFile, UnicodeDecodeError):
        print("update")
        sys.exit(0)
    print("match" if current == expected else "update")
    sys.exit(0)
print("missing")
