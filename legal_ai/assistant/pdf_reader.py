"""Process-isolated PDF parsing and page previews. Read PDF bytes only from stdin."""

import asyncio
import io
import json
import sys
import re

import pypdfium2 as pdf


async def ocr(page):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
    from winrt.windows.storage.streams import DataWriter

    engine = OcrEngine.try_create_from_language(Language("en-US"))
    if engine is None:
        raise ValueError()
    bitmap = page.render(scale=min(2.8, 2200 / max(page.get_size())), grayscale=True)
    writer = DataWriter()
    writer.write_bytes(bytes(bitmap.buffer))
    image = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.GRAY8, bitmap.width, bitmap.height
    )
    try:
        result = await engine.recognize_async(image)
        return "\n".join(line.text for line in result.lines)
    finally:
        image.close()
        bitmap.close()


def extract(document):
    if not 1 <= len(document) <= 1000:
        raise ValueError()
    results = []
    size = scans = 0
    for page in document:
        try:
            text = page.get_textpage().get_text_bounded().replace("\r", "").strip()
            method = "text"
            if len(re.sub(r"\W", "", text)) < 10:
                scans += 1
                if scans > 60:
                    raise ValueError()
                try:
                    candidate = asyncio.run(ocr(page))
                    if len(candidate) > len(text):
                        text = candidate
                        method = "ocr"
                except (ImportError, ValueError, RuntimeError, OSError):
                    pass
                if len(text) < 10:
                    method = "unreadable"
            text = text.replace("\0", "").strip()
            size += len(text)
            if size > 8_000_000 or len(text) > 90000:
                raise ValueError()
            results.append([text, method])
        finally:
            page.close()
    return results


def main():
    data = sys.stdin.buffer.read(32 * 1024 * 1024 + 1)
    if len(data) > 32 * 1024 * 1024 or not data.startswith(b"%PDF-"):
        raise ValueError()
    with pdf.PdfDocument(data) as document:
        if len(sys.argv) > 1:
            page = document[int(sys.argv[1]) - 1]
            bitmap = page.render(scale=min(2.0, 1800 / max(page.get_size())))
            output = io.BytesIO()
            bitmap.to_pil().save(output, format="PNG")
            payload = output.getvalue()
        else:
            payload = json.dumps(extract(document), ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(payload)


if __name__ == "__main__":
    main()
