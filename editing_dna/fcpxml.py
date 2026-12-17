"""Bounded read-only FCPXML importer. Never follow URLs from a document."""
import hashlib
import os
import re
from fractions import Fraction
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
from xml.parsers import expat

from .catalog import CatalogError
from .playback import open_regular, fingerprint

MAX_BYTES = 32 * 1024 * 1024
MAX_NODES = 200000
MAX_DEPTH = 96
TIME = re.compile(r"(-?\d{1,20}(?:/\d{1,12}|\.\d{1,12})?)s")
STORY = {"asset-clip", "video", "audio", "clip", "ref-clip", "sync-clip",
         "mc-clip", "gap", "transition", "title", "caption", "audition",
         "generator", "spine"}


def seconds(value):
    if value is None:
        return None
    match = TIME.fullmatch(value)
    if not match:
        raise CatalogError("Invalid FCPXML time. Expected rational seconds.")
    try:
        return Fraction(match[1])
    except (ValueError, ZeroDivisionError) as err:
        raise CatalogError("Invalid FCPXML time denominator.") from err


def end_time(start, duration):
    a, d = seconds(start), seconds(duration)
    if d is not None and d < 0:
        raise CatalogError("Negative duration in FCPXML.")
    return str(a+d)+"s" if a is not None and d is not None else None


def parse_tree(raw):
    # Expat callbacks reject declarations before any custom entity expansion.
    # Final Cut's ordinary <!DOCTYPE fcpxml> is allowed without a DTD.
    parser = expat.ParserCreate()
    tree = ET.TreeBuilder()
    depth = count = 0

    def start(tag, attrs):
        nonlocal depth, count
        depth += 1
        count += 1
        if depth > MAX_DEPTH or count > MAX_NODES or len(attrs) > 160:
            raise CatalogError("FCPXML exceeds the import complexity limit.")
        if any(len(v)>16384 for v in attrs.values()):
            raise CatalogError("An XML attribute exceeds the import limit.")
        tree.start(tag, attrs)

    def end(tag):
        nonlocal depth
        tree.end(tag)
        depth -= 1

    def reject(*args):
        raise CatalogError("XML entities, external DTDs and internal subsets are not allowed.")

    def doctype(name, system, public, internal):
        if name != "fcpxml" or system or public or internal:
            reject()

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.StartDoctypeDeclHandler = doctype
    parser.EntityDeclHandler = parser.ExternalEntityRefHandler = reject
    try:
        parser.Parse(raw, True)
        return tree.close()
    except (expat.ExpatError, ValueError, LookupError) as err:
        raise CatalogError("Invalid XML. Choose an unmodified Final Cut XML export.") from err


def reference(src, folder):
    """Build a string for index comparison only. No stat, resolve or network I/O."""
    if not src:
        return None
    try:
        url = urlsplit(src)
        if url.scheme not in ("", "file") or url.netloc not in ("", "localhost"):
            return None
        path = unquote(url.path, errors="strict")
        if not path or "\x00" in path or path.startswith("//"):
            return None
        return os.path.normpath(os.path.join(str(folder), path))
    except (ValueError, UnicodeError):
        return None


def file_source(value):
    if not isinstance(value, str) or not value.strip() or len(value)>16384:
        raise CatalogError("Choose a local FCPXML file or bundle.")
    if "\x00" in value:
        raise CatalogError("Invalid XML path.")
    path = Path(value)
    if not path.is_absolute():
        raise CatalogError("Enter an absolute path to the XML export.")
    if any(p.suffix.lower()==".fcpbundle" for p in (path,*path.parents)):
        raise CatalogError("Export XML from a copy of the library in Final Cut Pro first.")
    if path.is_symlink():
        raise CatalogError("Choose the original XML export, not a symbolic link.")
    if path.suffix.lower()==".fcpxmld":
        path = path/"Info.fcpxml"
    if path.suffix.lower() not in {".fcpxml",".xml"} or path.is_symlink():
        raise CatalogError("Choose .fcpxml, .fcpxmld or an XML file with an fcpxml root.")
    try:
        path = path.resolve(strict=True)
        if any(p.suffix.lower()==".fcpbundle" for p in path.parents):
            raise CatalogError("Do not read inside a Final Cut library. Export XML first.")
        with open_regular(path) as source:
            stamp = fingerprint(os.fstat(source.fileno()))
            raw = source.read(MAX_BYTES+1)
            if fingerprint(os.fstat(source.fileno())) != stamp:
                raise CatalogError("The export changed during import. Try again.")
    except (OSError, RuntimeError, ValueError) as err:
        raise CatalogError("XML unavailable. Check the drive, permissions and bundle Info.fcpxml.") from err
    if len(raw)>MAX_BYTES:
        raise CatalogError("XML exceeds the 32 MiB import limit. Export a smaller project.")
    return path, raw


def attributes(node, keys):
    return {k:node.get(k) for k in keys if k in node.attrib}


def timeline(sequence, name, kind, video_format):
    rows = []
    def walk(parent, depth):
        for node in parent:
            if node.tag not in STORY:
                continue
            if node.tag!="spine":
                item = attributes(node, ("name","ref","lane","offset","start","duration",
                                         "role","audioRole","videoRole","enabled","format"))
                item.update(type=node.tag, depth=depth,
                            source_end=end_time(node.get("start"),node.get("duration")),
                            parent_end=end_time(node.get("offset"),node.get("duration")))
                item["channels"] = [attributes(child, ("srcCh", "outCh", "role", "enabled"))
                                    for child in node if child.tag in {"audio-channel-source","audio-source"}]
                item["retimed"] = node.find("timeMap") is not None
                if item["retimed"]:
                    item["source_end"] = None
                rows.append(item)
            walk(node,depth+(node.tag!="spine"))
    walk(sequence,0)
    return dict(name=name,kind=kind,format=video_format(sequence.get("format")),
                duration=sequence.get("duration"),tc_start=sequence.get("tcStart"),
                tc_end=end_time(sequence.get("tcStart"),sequence.get("duration")),clips=rows)


def read_export(value):
    path, raw = file_source(value)
    root = parse_tree(raw)
    if root.tag!="fcpxml":
        raise CatalogError("Expected an fcpxml export. Legacy xmeml and generic XML are unsupported.")
    version = root.get("version","")
    if not re.fullmatch(r"1\.\d{1,2}",version):
        raise CatalogError("Missing or unsupported FCPXML version. Expected 1.x.")
    minor = int(version.split(".")[1])
    warnings = []
    if minor<6 or minor>14:
        warnings.append("Version outside the targeted 1.6–1.14 range. Only recognized fields were read.")
    formats, assets, ids = {}, [], set()
    # A single shared resource may be referenced many thousands of times.
    # Limit the total cost of copying its metadata into snapshot rows.
    format_budget=MAX_BYTES
    def video_format(key):
        nonlocal format_budget
        fmt=formats.get(key,{})
        format_budget-=sum(len(value) for value in fmt.values())
        if format_budget<0:
            raise CatalogError("Too much repeated format data. Export a smaller project.")
        return fmt
    for node in root.findall("./resources/*"):
        key=node.get("id")
        if key and key in ids:
            raise CatalogError("Duplicate FCPXML resource ID.")
        if key:
            ids.add(key)
        if node.tag=="format" and key:
            fmt=attributes(node,("name","width","height","frameDuration","colorSpace"))
            frame=seconds(fmt.get("frameDuration"))
            if frame and frame>0:
                fmt["fps"]=str(1/frame)
            formats[key]=fmt
    for node in root.findall("./resources/asset"):
        if not node.get("id"):
            raise CatalogError("An asset is missing its resource ID.")
        item=attributes(node,("id","name","uid","start","duration","hasAudio","hasVideo",
                              "audioChannels","audioRate","format"))
        item["source_end"]=end_time(item.get("start"),item.get("duration"))
        item["video_format"]=video_format(item.get("format"))
        reps=[attributes(rep,("kind","src","suggestedFilename","sig")) for rep in node.findall("media-rep")]
        if node.get("src"):
            reps.insert(0,{"kind":"original-media","src":node.get("src")})
        original=next((rep for rep in reps if rep.get("kind")=="original-media"),{})
        item["representations"]=reps
        item["path"]=reference(original.get("src"),path.parent)
        item["filename"]=Path(item["path"] or original.get("suggestedFilename") or item.get("name") or "").name
        item["proxy_only"]=bool(reps and not original and all(r.get("kind")=="proxy-media" for r in reps))
        assets.append(item)
    timelines=[]
    for project in root.iter("project"):
        for seq in project.findall("sequence"):
            timelines.append(timeline(seq,project.get("name") or "Untitled project","project",video_format))
    for media in root.findall("./resources/media"):
        for seq in media.findall("sequence"):
            timelines.append(timeline(seq,media.get("name") or media.get("id"),"compound",video_format))
    if not assets and not timelines:
        raise CatalogError("No media assets or supported project sequences were found.")
    if root.find(".//timeMap") is not None or root.find(".//mc-clip") is not None:
        warnings.append("Retiming and multicam choices are not reconstructed. Clip times are local to their parent.")
    if any(item.get("ref") and item["ref"] not in ids for t in timelines for item in t["clips"]):
        warnings.append("Some timeline references are absent from resources.")
    if any(a["proxy_only"] for a in assets):
        warnings.append("Proxy-only references are marked for manual review.")
    if len(assets)>20000 or len(timelines)>2000:
        raise CatalogError("Export exceeds the project or asset limit. Export a smaller selection.")
    label=next((t["name"] for t in timelines if t["kind"]=="project"),
               path.parent.stem if path.name=="Info.fcpxml" else path.stem)
    return {"path":str(path),"name":label,"version":version,"warnings":warnings,
            "digest":hashlib.sha256(raw).hexdigest(),"assets":assets,"timelines":timelines}
