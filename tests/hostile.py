"""Builds malicious and broken files for the tests. Harmless outside a parser: nothing here runs code or contacts anyone."""
import io
import random
import struct
import zipfile
import zlib


def zipped(files: dict[str, bytes], method=zipfile.ZIP_DEFLATED) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", method) as z:
        for n, d in files.items():
            z.writestr(n, d)
    return b.getvalue()


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def docx(body: str, head: str = "", extra: dict | None = None) -> bytes:
    return zipped({"[Content_Types].xml": b"<Types/>", "word/document.xml": f'<?xml version="1.0"?>{head}<w:document {W} {R}><w:body>{body}</w:body></w:document>'.encode(), **(extra or {})})


def p(text: str) -> str:
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def png(w: int, h: int, rows: int = 1) -> bytes:
    """A PNG that claims to be w x h but holds almost no data."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes((w * 3 + 1) * rows))) + chunk(b"IEND", b"")


def pdf(objs: list[bytes], trailer: bytes = b"") -> bytes:
    out, at = b"%PDF-1.7\n", []
    for i, o in enumerate(objs, 1):
        at.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at)
    return out + b"trailer\n<</Size %d/Root 1 0 R%s>>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, trailer, x)


def stream(d: bytes, extra: bytes = b"") -> bytes:
    return b"<</Length %d%s>>stream\n" % (len(d), extra) + d + b"\nendstream"


FONT = b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"


def pdf_text(content: bytes, root: bytes = b"", more: list[bytes] = ()) -> bytes:
    return pdf([b"<</Type/Catalog/Pages 2 0 R%s>>" % root, b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
                b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>", stream(content), FONT, *more])


JANE = b"BT /F1 18 Tf 72 760 Td (Jane Doe) Tj 0 -30 Td /F1 11 Tf (jane.doe@example.com) Tj 0 -20 Td (Experienced teacher of mathematics in Leeds) Tj ET"


def cases() -> dict[str, tuple[str, bytes, set[str]]]:
    """name -> (kind, bytes, acceptable outcomes). "ok" means it was read safely."""
    rng = random.Random(5)
    good = pdf_text(JANE)
    bomb = zlib.compress(zlib.compress(bytes(300 << 20), 9), 9)
    laughs = '<!DOCTYPE l [<!ENTITY a "ha">' + "".join(f'<!ENTITY {chr(98 + i)} "{("&" + chr(97 + i) + ";") * 10}">' for i in range(9)) + "]>"
    lying = bytearray(zipped({"a.pdf": bytes(4 << 20)}))
    at = lying.find(b"PK\x01\x02")
    lying[at + 24:at + 28] = struct.pack("<I", 100)  # claims to be 100 bytes
    noise = {f"pdf_noise_{i}": ("pdf", bytes(b if rng.random() > 0.01 else rng.randrange(256) for b in good), {"ok", "corrupt", "no_pages", "locked", "not_a_pdf"}) for i in range(12)}
    cut = {f"pdf_cut_{i}": ("pdf", good[: len(good) * i // 8], {"ok", "corrupt", "no_pages", "not_a_pdf"}) for i in range(1, 8)}
    return {
        "pdf_ok": ("pdf", good, {"ok"}), "pdf_empty": ("pdf", b"", {"not_a_pdf"}), "pdf_not": ("pdf", b"MZ\x90\0 this is a program", {"not_a_pdf"}),
        "pdf_javascript": ("pdf", pdf_text(JANE, b"/OpenAction 6 0 R", [b"<</S/JavaScript/JS(app.launchURL\\('http://127.0.0.1/x'\\))>>"]), {"ok"}),
        "pdf_launch": ("pdf", pdf_text(JANE, b"/OpenAction<</S/Launch/F(cmd.exe)>>"), {"ok"}),
        "pdf_remote_link": ("pdf", pdf_text(JANE, b"/OpenAction<</S/URI/URI(http://127.0.0.1/x)>>"), {"ok"}),
        "pdf_stream_bomb": ("pdf", pdf([b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R>>",
                                        stream(bomb, b"/Filter[/FlateDecode/FlateDecode]")]), {"ok", "corrupt", "timeout", "crashed", "too_big"}),
        "pdf_page_loop": ("pdf", pdf([b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[2 0 R 2 0 R]/Count 2>>"]), {"corrupt", "no_pages", "ok"}),
        "pdf_huge_page": ("pdf", good.replace(b"[0 0 595 842]", b"[0 0 9e9 9e9]"), {"ok", "corrupt"}),
        "pdf_million_pages": ("pdf", good.replace(b"/Count 1", b"/Count 1000000"), {"too_many_pages", "corrupt", "ok"}),
        "pdf_deep": ("pdf", pdf_text(b"[" * 100000 + b"]" * 100000), {"ok", "corrupt", "crashed"}),
        **noise, **cut,
        "docx_ok": ("docx", docx(p("Jane Doe") + p("jane.doe@example.com")), {"ok"}),
        "docx_file_entity": ("docx", docx(p("Jane &x;"), '<!DOCTYPE d [<!ENTITY x SYSTEM "file:///C:/Windows/win.ini">]>'), {"unsafe_xml"}),
        "docx_web_entity": ("docx", docx(p("&x;"), '<!DOCTYPE d [<!ENTITY x SYSTEM "http://127.0.0.1/x">]>'), {"unsafe_xml"}),
        "docx_billion_laughs": ("docx", docx(p("&j;"), laughs), {"unsafe_xml"}),
        "docx_macros": ("docx", docx(p("Jane"), extra={"word/vbaProject.bin": b"x"}), {"macros"}),
        "docx_remote_template": ("docx", docx(p("Jane Doe jane.doe@example.com"), extra={"word/_rels/settings.xml.rels": b'<Relationships><Relationship Id="a" Type="x/attachedTemplate" Target="http://127.0.0.1/t.dotm" TargetMode="External"/></Relationships>'}), {"ok"}),
        "docx_xml_bomb": ("docx", docx(p(" " * (80 << 20))), {"zip_bomb"}),
        "docx_deep": ("docx", docx("<w:sdt><w:sdtContent>" * 3000 + p("x") + "</w:sdtContent></w:sdt>" * 3000), {"ok", "corrupt"}),
        "docx_deep_table": ("docx", docx("<w:tbl><w:tr><w:tc>" * 400 + p("x") + "</w:tc></w:tr></w:tbl>" * 400), {"ok", "corrupt"}),
        "docx_old_doc": ("docx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(2000), {"locked"}), "docx_not_zip": ("docx", b"hello", {"corrupt"}), "docx_empty_zip": ("docx", zipped({}), {"corrupt"}),
        "png_bomb": ("png", png(60000, 60000), {"image_too_large"}), "png_lying": ("png", png(6000, 6000), {"corrupt", "ok"}), "png_tiny": ("png", png(10, 10, 10), {"image_too_small"}),
        "png_is_gif": ("png", b"GIF89a" + bytes(100), {"corrupt"}), "jpg_noise": ("jpg", b"\xff\xd8\xff\xe0" + rng.randbytes(5000), {"corrupt"}), "jpg_empty": ("jpg", b"", {"corrupt"}),
        "zip_ok": ("zip", zipped({"a/b/c.pdf": good, "notes.txt": b"x", "in.zip": b"x"}), {"ok"}),
        "zip_traversal": ("zip", zipped({"../../../evil.pdf": good, "C:\\Windows\\evil2.pdf": good, "/etc/evil3.pdf": good}), {"ok"}),
        "zip_bomb": ("zip", zipped({"big.pdf": bytes(45 << 20)}), {"ok"}), "zip_lying": ("zip", bytes(lying), {"ok", "corrupt"}),
        "zip_too_many": ("zip", zipped({f"{i}.pdf": b"" for i in range(5100)}), {"zip_too_many"}), "zip_not": ("zip", b"PK\x03\x04 nope", {"corrupt"}),
        "unknown_kind": ("exe", b"MZ", {"unsupported"}),
    }
